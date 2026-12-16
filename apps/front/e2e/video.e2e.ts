/**
 * Vidéo avec squelette (T12, CA6, R8, M6) sur la vidéo synthétique : chaque image porte son
 * numéro en code-barres, relu sur une capture du lecteur (ce que l'entraîneuse voit). Aucune
 * vraie vidéo : voir `syntheticVideo.ts`.
 */
import { expect, test, type Page } from '@playwright/test'
import {
  focusDomain,
  nearestIndex,
  turnBands,
  windowRange,
} from '../src/lib/chart'
import { ANALYSIS_ID, done, mockDone, series } from './mockApi'
import { BARCODE } from './syntheticVideo'

const FILE_FPS = done.video.fileFps ?? 0 // 29,947 : cadence du fichier
const CAPTURE_FPS = done.video.captureFps // 240 : cadence de capture (R8)
const bands = turnBands(done.turns)
const focus = focusDomain(series.t, bands, 0.5)
const START_FRAME = nearestIndex(series.t, focus[0])
const [FIRST] = windowRange(series.t, focus)

const overlay = (page: Page) => page.locator('svg.overlay-svg')
const speedChart = (page: Page) =>
  page.getByRole('slider', { name: /^Vitesse des mains/ })

/** Numéro de l'image affichée, lu dans le code-barres d'une capture du lecteur. */
async function shownNumber(page: Page): Promise<number> {
  const png = await page.locator('video').screenshot({ animations: 'disabled' })
  return page.evaluate(
    async ({ b64, B }) => {
      const img = new Image()
      img.src = `data:image/png;base64,${b64}`
      await img.decode()
      const canvas = document.createElement('canvas')
      canvas.width = img.width
      canvas.height = img.height
      const ctx = canvas.getContext('2d')
      if (!ctx) throw new Error('canvas 2d indisponible')
      ctx.drawImage(img, 0, 0)
      let n = 0
      for (let k = 0; k < B.bits; k += 1) {
        const x = Math.round(
          ((B.x + k * B.cell + B.cell / 2) / B.width) * img.width,
        )
        const y = Math.round(((B.y + B.cell / 2) / B.height) * img.height)
        const d = ctx.getImageData(x - 1, y - 1, 3, 3).data
        let sum = 0
        for (let i = 0; i < d.length; i += 4) sum += d[i] + d[i + 1] + d[i + 2]
        n = (n << 1) | (sum / 27 > 128 ? 1 : 0)
      }
      return n
    },
    { b64: png.toString('base64'), B: BARCODE },
  )
}

async function openWithVideo(page: Page): Promise<void> {
  await mockDone(page)
  await page.goto(`/analyses/${ANALYSIS_ID}`)
  // Prêt : la vidéo s'est placée au début de la fenêtre des tours et le squelette l'a suivie.
  await expect(overlay(page)).toHaveAttribute('data-frame', String(START_FRAME))
}

const currentTime = (page: Page) =>
  page.locator('video').evaluate((v: HTMLVideoElement) => v.currentTime)

test('ouverture : vidéo au début des tours, sans instant imposé aux courbes', async ({
  page,
}) => {
  await openWithVideo(page)

  expect(await shownNumber(page)).toBe(START_FRAME)
  await expect(page.getByText(/^Lisez la vidéo, touchez/)).toBeVisible()
})

test('R8 : une flèche sur une courbe cale la vidéo sur l’image, à la cadence du fichier', async ({
  page,
}) => {
  await openWithVideo(page)
  await speedChart(page).focus()
  await page.keyboard.press('ArrowRight')
  const frame = FIRST + 1
  await expect(speedChart(page)).toHaveAttribute('aria-valuenow', String(frame))

  await expect(overlay(page)).toHaveAttribute('data-frame', String(frame))
  const time = await currentTime(page)
  expect(time).toBeCloseTo((frame + 0.5) / FILE_FPS, 3) // milieu de l'image
  expect(Math.abs(time - frame / CAPTURE_FPS)).toBeGreaterThan(1) // jamais i / 240
  expect(await shownNumber(page)).toBe(frame)
  expect(
    await page.locator('video').evaluate((v: HTMLVideoElement) => v.paused),
  ).toBe(true)
})

test('CA6 : en lecture, le squelette suit l’image affichée à 1 image près', async ({
  page,
}) => {
  await openWithVideo(page)

  const samples = await page.evaluate(async (fps) => {
    const video = document.querySelector('video')
    const svg = document.querySelector<SVGElement>('svg.overlay-svg')
    if (!video || !svg) throw new Error('lecteur absent')
    const pairs: [number, number][] = []
    await new Promise<void>((resolve) => {
      const onFrame = (_now: number, meta: VideoFrameCallbackMetadata) => {
        const expected = Math.round(meta.mediaTime * fps)
        // Lu juste avant la peinture suivante : ce que l'écran montre avec cette image.
        requestAnimationFrame(() => {
          pairs.push([expected, Number(svg.dataset.frame)])
          if (pairs.length >= 40) resolve()
        })
        if (pairs.length < 40) video.requestVideoFrameCallback(onFrame)
      }
      video.requestVideoFrameCallback(onFrame)
      void video.play()
    })
    video.pause()
    return pairs
  }, FILE_FPS)

  expect(samples.length).toBeGreaterThanOrEqual(40)
  const gaps = samples.map(([expected, drawn]) => Math.abs(drawn - expected))
  expect(Math.max(...gaps)).toBeLessThanOrEqual(1)
  // Après la pause, les courbes montrent l'image du squelette.
  const drawn = await overlay(page).getAttribute('data-frame')
  await expect(speedChart(page)).toHaveAttribute('aria-valuenow', drawn ?? '')
  expect(await shownNumber(page)).toBe(Number(drawn))
})

test('un saut avec les contrôles du lecteur déplace le curseur des courbes', async ({
  page,
}) => {
  await openWithVideo(page)
  const target = START_FRAME + 250

  await page
    .locator('video')
    .evaluate(
      (v: HTMLVideoElement, t) => (v.currentTime = t),
      (target + 0.3) / FILE_FPS,
    )

  await expect(overlay(page)).toHaveAttribute('data-frame', String(target))
  await expect(speedChart(page)).toHaveAttribute(
    'aria-valuenow',
    String(target),
  )
})

test('« Événement suivant » : image exacte de l’événement suivant, et son étiquette', async ({
  page,
}) => {
  await openWithVideo(page)
  const next = series.events.find((e) => e.frame > START_FRAME)
  if (!next) throw new Error('aucun événement après l’ouverture')

  await page.getByRole('button', { name: 'Événement suivant' }).click()

  await expect(overlay(page)).toHaveAttribute('data-frame', String(next.frame))
  await expect(speedChart(page)).toHaveAttribute(
    'aria-valuenow',
    String(next.frame),
  )
  await expect(page.getByText(/· à cette image$/)).toBeVisible()
  expect(await shownNumber(page)).toBe(next.frame)

  await page.getByRole('button', { name: 'Image suivante' }).click()
  await expect(overlay(page)).toHaveAttribute(
    'data-frame',
    String(next.frame + 1),
  )
  await expect(page.getByText(/· il y a 1 image$/)).toBeVisible()
})

test('vidéo illisible : message clair, courbes intactes', async ({ page }) => {
  await mockDone(page, 'unreadable')
  await page.goto(`/analyses/${ANALYSIS_ID}`)

  await expect(
    page.getByText(/Ce navigateur ne lit pas cette vidéo/),
  ).toBeVisible()
  await expect(overlay(page)).toHaveCount(0)
  await speedChart(page).focus()
  await page.keyboard.press('ArrowRight')
  await expect(speedChart(page)).toHaveAttribute(
    'aria-valuenow',
    String(FIRST + 1),
  )
})

test.describe('au doigt (M6)', () => {
  test.use({ hasTouch: true, viewport: { width: 390, height: 844 } })

  test('un doigt posé fixe l’instant et cale la vidéo ; le lever le garde', async ({
    page,
  }) => {
    await openWithVideo(page)
    const chart = speedChart(page)
    await chart.scrollIntoViewIfNeeded()
    const box = await chart.boundingBox()
    if (!box) throw new Error('courbe invisible')

    await chart.tap({ position: { x: box.width * 0.6, y: box.height / 2 } })

    const now = await chart.getAttribute('aria-valuenow')
    expect(Number(now)).toBeGreaterThan(FIRST)
    await expect(overlay(page)).toHaveAttribute('data-frame', now ?? '')
    await page.waitForTimeout(300) // doigt levé depuis un moment
    await expect(chart).toHaveAttribute('aria-valuenow', now ?? '')
    await expect(page.getByText(/pour choisir un instant/)).toHaveCount(0)
  })
})
