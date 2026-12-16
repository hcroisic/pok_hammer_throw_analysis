/**
 * Captures des pages (T11b, `make screenshots`) : 13 états × 2 largeurs, dans `screenshots/`
 * (dont 3 avec la vidéo synthétique de T12).
 * Lues par l'agent et par `ui-reviewer`. `animations: 'disabled'` fige barres de progression et
 * indicateurs de chargement : les PNG de `queued` et `processing` restent identiques d'une fois
 * sur l'autre.
 */
import { expect, test, type Page } from '@playwright/test'
import { fileURLToPath } from 'node:url'
import {
  focusDomain,
  nearestIndex,
  turnBands,
  windowRange,
} from '../src/lib/chart'
import {
  ANALYSIS_ID,
  FAKE_VIDEO,
  apiError,
  done,
  legacy,
  mockApi,
  mockDone,
  ok,
  landmarks,
  pending,
  series,
} from './mockApi'

const OUT = fileURLToPath(new URL('../screenshots/', import.meta.url))
const ANALYSIS = `/analyses/${ANALYSIS_ID}`

const VIEWPORTS = [
  { label: '1280', size: { width: 1280, height: 800 } },
  { label: '390', size: { width: 390, height: 844 } },
] as const

async function shoot(
  page: Page,
  state: string,
  label: string,
  fullPage = true,
): Promise<void> {
  await page.screenshot({
    path: `${OUT}${state}-${label}.png`,
    fullPage,
    animations: 'disabled',
    caret: 'hide',
  })
}

/**
 * Pose le curseur partagé au milieu du tour `turn`, au clavier (Maj + → avance de 10 images).
 * Le clavier ne dépend pas de la souris, que la capture pleine page peut déplacer (curseur
 * effacé en 390 px avec un simple survol).
 */
async function cursorOnTurn(page: Page, turn: number): Promise<void> {
  const bands = turnBands(done.turns)
  const band = bands.find((b) => b.index === turn)
  if (!band) throw new Error(`tour ${turn} absent de la fixture`)
  const [first] = windowRange(series.t, focusDomain(series.t, bands, 0.5))
  const target = nearestIndex(series.t, (band.start + band.end) / 2)
  const chart = page.getByRole('slider', { name: /^Vitesse des mains/ })
  // Souris dans la marge gauche, où aucune courbe ne passe : sinon une courbe qui glisse sous la
  // souris (défilement, lecteur collant qui change de hauteur) déplace ou efface le curseur.
  await page.mouse.move(0, 0)
  await chart.focus()
  // Un appui à la fois : chaque appui part du curseur affiché, qu'on attend avant le suivant.
  for (let i = 1; i <= Math.round((target - first) / 10); i += 1) {
    await page.keyboard.press('Shift+ArrowRight')
    await expect(chart).toHaveAttribute('aria-valuenow', String(first + 10 * i))
  }
}

for (const { label, size } of VIEWPORTS) {
  test.describe(`largeur ${label}`, () => {
    test.use({ viewport: size })

    test('upload-vide', async ({ page }) => {
      await page.goto('/')
      await expect(
        page.getByRole('heading', { name: 'Analyser un lancer' }),
      ).toBeVisible()
      await shoot(page, 'upload-vide', label)
    })

    test('upload-erreur', async ({ page }) => {
      await mockApi(page, {
        create: () => apiError(415, 'Format non supporté (MP4 ou MOV)'),
      })
      await page.goto('/')
      await page.getByLabel('Vidéo du lancer').setInputFiles(FAKE_VIDEO)
      await page.getByLabel('Cadence de capture').fill('240')
      await page.getByRole('button', { name: 'Analyser' }).click()
      await expect(
        page.getByText('Format non supporté (MP4 ou MOV)'),
      ).toBeVisible()
      await page.getByLabel('Cadence de capture').fill('0x10')
      await expect(
        page.getByText('Un nombre positif, 1000 au plus.'),
      ).toBeVisible()
      await shoot(page, 'upload-erreur', label)
    })

    test('queued', async ({ page }) => {
      await mockApi(page, { analysis: () => ok(pending('queued', 0)) })
      await page.goto(ANALYSIS)
      await expect(page.getByText('En file')).toBeVisible()
      await shoot(page, 'queued', label)
    })

    test('processing', async ({ page }) => {
      await mockApi(page, { analysis: () => ok(pending('processing', 0.4)) })
      await page.goto(ANALYSIS)
      await expect(page.getByText('En cours (40 %)')).toBeVisible()
      await shoot(page, 'processing', label)
    })

    test('failed', async ({ page }) => {
      await mockApi(page, {
        analysis: () =>
          ok(
            pending(
              'failed',
              0.1,
              'aucune image lisible : data/demo/video.mp4',
            ),
          ),
      })
      await page.goto(ANALYSIS)
      await expect(page.getByText('Échec', { exact: true })).toBeVisible()
      await shoot(page, 'failed', label)
    })

    test('done', async ({ page }) => {
      await mockDone(page)
      await page.goto(ANALYSIS)
      await expect(page.getByRole('slider')).toHaveCount(3)
      await shoot(page, 'done', label)
    })

    test('done-curseur', async ({ page }) => {
      await mockDone(page)
      await page.goto(ANALYSIS)
      await expect(page.getByRole('slider')).toHaveCount(3)
      await page.getByRole('button', { name: 'Tour 2' }).click()
      await cursorOnTurn(page, 2)
      await expect(
        page.getByRole('slider', { name: /^Vitesse des mains/ }),
      ).toHaveAttribute('aria-valuetext', /^\d+,\d{3} s : /)
      // Vue d'écran : en pleine page, le bloc collant laisserait un vide au-dessus de la vidéo.
      await shoot(page, 'done-curseur', label, false)
    })

    test('done-video-entiere', async ({ page }) => {
      await mockDone(page)
      await page.goto(ANALYSIS)
      await page.getByRole('button', { name: 'Toute la vidéo' }).click()
      await expect(
        page.getByRole('button', { name: 'Centrer sur les tours' }),
      ).toBeVisible()
      await shoot(page, 'done-video-entiere', label)
    })

    test('ancienne-analyse', async ({ page }) => {
      await mockApi(page, {
        analysis: () => ok(legacy()),
        series: () => ok(series),
        landmarks: () => ok(landmarks),
        video: 'synthetic',
      })
      await page.goto(ANALYSIS)
      await expect(page.getByRole('slider')).toHaveCount(3)
      // À 390 px, la colonne de la vitesse (« — » ici) est dans le défilement du tableau.
      await page
        .getByRole('columnheader', { name: /Vitesse max/ })
        .scrollIntoViewIfNeeded()
      await shoot(page, 'ancienne-analyse', label)
    })

    // T12 : en pause sur le lever du pied droit du tour 1 (2e événement après l'ouverture), où
    // le bras gauche passe derrière le corps : points interpolés et étiquette visibles.
    test('video', async ({ page }) => {
      await mockDone(page)
      await page.goto(ANALYSIS)
      const overlay = page.locator('svg.overlay-svg')
      await expect(overlay).toHaveAttribute('data-frame', /\d+/)
      const next = page.getByRole('button', { name: 'Événement suivant' })
      await next.click()
      await expect(page.getByText(/^Point bas · à cette image$/)).toBeVisible()
      await next.click()
      await expect(
        page.getByText('Lever du pied droit (T1) · à cette image'),
      ).toBeVisible()
      await page.mouse.move(0, 0)
      await shoot(page, 'video', label)
    })

    // Ce que l'écran montre en descendant vers les courbes : le bloc collant (vidéo, valeurs).
    test('video-defilee', async ({ page }) => {
      await mockDone(page)
      await page.goto(ANALYSIS)
      await expect(page.locator('svg.overlay-svg')).toHaveAttribute(
        'data-frame',
        /\d+/,
      )
      await page.getByRole('button', { name: 'Événement suivant' }).click()
      await page
        .getByRole('slider', { name: /^Hauteur du pied droit/ })
        .scrollIntoViewIfNeeded()
      await page.mouse.move(0, 0)
      await shoot(page, 'video-defilee', label, false)
    })

    test('video-illisible', async ({ page }) => {
      await mockDone(page, 'unreadable')
      await page.goto(ANALYSIS)
      await expect(
        page.getByText(/Ce navigateur ne lit pas cette vidéo/),
      ).toBeVisible()
      await shoot(page, 'video-illisible', label)
    })

    test('introuvable', async ({ page }) => {
      await mockApi(page, {
        analysis: () => apiError(404, 'Analyse introuvable'),
      })
      await page.goto('/analyses/inconnue')
      await expect(
        page.getByRole('heading', { name: 'Analyse introuvable' }),
      ).toBeVisible()
      await shoot(page, 'introuvable', label)
    })
  })
}
