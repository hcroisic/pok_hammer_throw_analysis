/**
 * Lisibilité de la page de résultats (T11c) : constats de la première relecture `ui-reviewer` de
 * T11 qui ne se voient que dans un navigateur (mise en page, défilement, styles calculés).
 */
import { expect, test, type Locator, type Page } from '@playwright/test'
import {
  ANALYSIS_ID,
  apiError,
  done,
  mockApi,
  mockDone,
  ok,
  pending,
  series,
} from './mockApi'

const ANALYSIS = `/analyses/${ANALYSIS_ID}`
const DESKTOP = { width: 1280, height: 800 }
const PHONE = { width: 390, height: 844 }

async function openDone(page: Page): Promise<void> {
  await mockDone(page)
  await page.goto(ANALYSIS)
  await expect(page.getByRole('slider')).toHaveCount(3)
}

async function openFailed(page: Page): Promise<void> {
  await mockApi(page, {
    analysis: () =>
      ok(pending('failed', 0.1, 'aucune image lisible : data/demo/video.mp4')),
  })
  await page.goto(ANALYSIS)
  await expect(page.getByText('Échec', { exact: true })).toBeVisible()
}

async function openMissingAnalysis(page: Page): Promise<void> {
  await mockApi(page, { analysis: () => apiError(404, 'Analyse introuvable') })
  await page.goto('/analyses/inconnue')
  await expect(
    page.getByRole('heading', { name: 'Analyse introuvable' }),
  ).toBeVisible()
}

async function openUnknownPage(page: Page): Promise<void> {
  await page.goto('/nulle-part')
  await expect(
    page.getByRole('heading', { name: 'Page introuvable' }),
  ).toBeVisible()
}

/** Zone qui défile horizontalement autour du tableau par tour (`Table.ScrollArea`). */
function tableScroller(page: Page): Locator {
  return page.getByRole('table').locator('xpath=..')
}

/** Vrai si `inner` tient dans la largeur visible du tableau, sans défiler. */
async function fitsInTable(page: Page, inner: Locator): Promise<boolean> {
  await expect(inner).toBeVisible()
  const box = await inner.boundingBox()
  const area = await tableScroller(page).boundingBox()
  if (!box || !area) throw new Error('élément ou tableau sans boîte')
  return box.x + box.width <= area.x + area.width
}

for (const viewport of [DESKTOP, PHONE]) {
  test(`H1 : motifs de faible confiance visibles sans défiler (${viewport.width} px)`, async ({
    page,
  }) => {
    await page.setViewportSize(viewport)
    await openDone(page)

    const reasons = page
      .getByRole('row')
      .nth(1)
      .getByText(/^vitesse et rayon : moins de 80 %/)
    expect(await fitsInTable(page, reasons)).toBe(true)
  })
}

test('H1 : l’avance du pied droit, indicateur principal, reste visible sans défiler (390 px)', async ({
  page,
}) => {
  await page.setViewportSize(PHONE)
  await openDone(page)

  const lead = page
    .getByRole('row')
    .nth(1)
    .getByRole('cell', { name: '221 ms ± 4 ms', exact: true })
  expect(await fitsInTable(page, lead)).toBe(true)
})

test('H1 : sous 120 i/s, « (imprécis) » reste visible avec l’avance (390 px, R9)', async ({
  page,
}) => {
  await page.setViewportSize(PHONE)
  await mockApi(page, {
    analysis: () =>
      ok({
        ...done,
        video: { ...done.video, captureFps: 60 },
        quality: {
          ...done.quality!,
          imprecise: true,
          timingPrecisionMs: 16.67,
        },
      }),
    series: () => ok(series),
  })
  await page.goto(ANALYSIS)
  await expect(page.getByRole('slider')).toHaveCount(3)

  const lead = page
    .getByRole('row')
    .nth(1)
    .getByRole('cell', { name: /^221 ms ± 17 ms/ })
  await expect(lead).toContainText('(imprécis)')
  expect(await fitsInTable(page, lead)).toBe(true)
})

test('H3 : l’en-tête du tableau reste bas sur téléphone (390 px)', async ({
  page,
}) => {
  await page.setViewportSize(PHONE)
  await openDone(page)

  // Sans largeur minimale, « Perte / de / rayon / max / (cm) » passait sur 5 lignes (117 px).
  const header = page.getByRole('table').locator('thead')
  const box = await header.boundingBox()
  if (!box) throw new Error('en-tête sans boîte')
  expect(box.height).toBeLessThanOrEqual(90)
})

test('H2 : courbes à l’échelle 1 sur téléphone, texte d’au moins 12 px', async ({
  page,
}) => {
  await page.setViewportSize(PHONE)
  await openDone(page)

  for (const chart of await page.getByRole('slider').all()) {
    const { viewBoxWidth, width } = await chart.evaluate((svg) => ({
      viewBoxWidth: (svg as SVGSVGElement).viewBox.baseVal.width,
      width: svg.getBoundingClientRect().width,
    }))
    expect(Math.abs(viewBoxWidth - width)).toBeLessThanOrEqual(1)

    // Taille à l'écran = taille CSS × échelle de la viewBox.
    const labels = await chart.locator('.viz-axis-label').evaluateAll((nodes) =>
      nodes.map((node) => {
        const box = node.getBoundingClientRect()
        const scale = (node as SVGGraphicsElement).getScreenCTM()?.a ?? 0
        const fontSize = parseFloat(getComputedStyle(node).fontSize)
        return {
          left: box.left,
          right: box.right,
          top: box.top,
          px: fontSize * scale,
        }
      }),
    )
    for (const label of labels) expect(label.px).toBeGreaterThanOrEqual(12)

    // Graduations du temps (rangée du bas) : au moins 2, et 4 px d'écart au moins.
    const bottom = Math.max(...labels.map((label) => label.top))
    const ticks = labels
      .filter((label) => Math.abs(label.top - bottom) < 1)
      .sort((a, b) => a.left - b.left)
    expect(ticks.length).toBeGreaterThanOrEqual(2)
    for (let i = 1; i < ticks.length; i += 1)
      expect(ticks[i].left).toBeGreaterThanOrEqual(ticks[i - 1].right + 4)
  }
})

test('H2 : sur bureau, les courbes gardent leur hauteur de T11 (1280 px)', async ({
  page,
}) => {
  await page.setViewportSize(DESKTOP)
  await openDone(page)

  // En T11, 1088 px de large × 150 / 800 = 204 px de haut.
  for (const chart of await page.getByRole('slider').all()) {
    const height = await chart.evaluate(
      (svg) => svg.getBoundingClientRect().height,
    )
    expect(height).toBeGreaterThanOrEqual(200)
  }
})

test('H3 : la colonne « Tour » reste visible et opaque quand le tableau défile (390 px)', async ({
  page,
}) => {
  await page.setViewportSize(PHONE)
  await openDone(page)

  const scroller = tableScroller(page)
  await scroller.evaluate((element) =>
    element.scrollIntoView({ block: 'center' }),
  )
  await scroller.evaluate((element) => {
    element.scrollLeft = element.scrollWidth
  })
  expect(
    await scroller.evaluate((element) => element.scrollLeft),
  ).toBeGreaterThan(0)

  const button = page.getByRole('button', { name: 'Tour 1', exact: true })
  const box = await button.boundingBox()
  const area = await scroller.boundingBox()
  if (!box || !area) throw new Error('bouton ou tableau sans boîte')
  expect(box.x).toBeGreaterThanOrEqual(area.x)
  // Rien ne le recouvre : le point au centre du bouton appartient au bouton.
  const onTop = await button.evaluate((element) => {
    const r = element.getBoundingClientRect()
    const hit = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)
    return hit !== null && element.contains(hit)
  })
  expect(onTop).toBe(true)

  // Fond opaque, sinon les colonnes défilent visiblement dessous : cellule, en-tête, survol.
  const opaque = (element: Element) => {
    const parts = (
      getComputedStyle(element).backgroundColor.match(/[\d.]+/g) ?? []
    ).map(Number)
    return parts.length === 3 || (parts.length === 4 && parts[3] === 1)
  }
  const cell = button.locator('xpath=ancestor::td')
  expect(await cell.evaluate(opaque)).toBe(true)
  expect(
    await page
      .getByRole('columnheader', { name: 'Tour', exact: true })
      .evaluate(opaque),
  ).toBe(true)
  await cell.hover()
  expect(await cell.evaluate(opaque)).toBe(true)
})

const ACTIONS = [
  { state: 'done', link: 'Analyser un autre lancer', open: openDone },
  { state: 'failed', link: 'Déposer de nouveau la vidéo', open: openFailed },
  {
    state: 'analyse introuvable',
    link: 'Analyser un autre lancer',
    open: openMissingAnalysis,
  },
  { state: 'page inconnue', link: 'Analyser un lancer', open: openUnknownPage },
]

for (const { state, link: name, open } of ACTIONS) {
  test(`M4 : « ${name} » se voit comme une action (${state})`, async ({
    page,
  }) => {
    await open(page)

    const link = page.getByRole('link', { name, exact: true })
    await expect(link).toHaveAttribute('href', '/')
    // Distinct du texte : soulignement, ou bordure ou fond à 3:1 au moins sur la page (WCAG 1.4.11).
    const look = await link.evaluate((element) => {
      const rgba = (color: string) => (color.match(/[\d.]+/g) ?? []).map(Number)
      const opaque = (color: string) => {
        const parts = rgba(color)
        return parts.length === 3 || (parts.length === 4 && parts[3] === 1)
      }
      const luminance = (color: string) => {
        const [r, g, b] = rgba(color).map((value) => {
          const c = value / 255
          return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
        })
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
      }
      const ratio = (a: string, b: string) => {
        const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
        return (hi + 0.05) / (lo + 0.05)
      }
      const body = getComputedStyle(document.body).backgroundColor
      const pageBg = opaque(body) ? body : 'rgb(255, 255, 255)'
      const style = getComputedStyle(element)
      return {
        underline: style.textDecorationLine.includes('underline'),
        border:
          parseFloat(style.borderTopWidth) > 0 &&
          style.borderTopStyle !== 'none' &&
          opaque(style.borderTopColor) &&
          ratio(style.borderTopColor, pageBg) >= 3,
        background:
          opaque(style.backgroundColor) &&
          ratio(style.backgroundColor, pageBg) >= 3,
      }
    })
    expect(look.underline || look.border || look.background).toBe(true)
  })
}

test('M2 : l’erreur de champ s’affiche en rouge 700, celui du thème de l’application', async ({
  page,
}) => {
  await page.goto('/')
  await page.getByLabel('Cadence de capture').fill('0x10')
  const error = page.getByText('Un nombre positif, 1000 au plus.')
  await expect(error).toBeVisible()
  await expect(error).toHaveCSS('color', 'rgb(153, 25, 25)')
})
