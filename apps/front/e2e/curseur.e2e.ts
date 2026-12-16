/** Curseur partagé au clavier : les trois courbes et le lecteur suivent ensemble. */
import { expect, test } from '@playwright/test'
import { ANALYSIS_ID, mockDone } from './mockApi'

test('flèches et Échap pilotent le curseur des trois courbes', async ({
  page,
}) => {
  await mockDone(page)
  await page.goto(`/analyses/${ANALYSIS_ID}`)

  const sliders = page.getByRole('slider')
  await expect(sliders).toHaveCount(3)
  const speed = page.getByRole('slider', { name: /^Vitesse des mains/ })
  const before = Number(await speed.getAttribute('aria-valuenow'))
  await speed.focus()
  for (let step = 1; step <= 3; step += 1) {
    await page.keyboard.press('ArrowRight')
    await expect(speed).toHaveAttribute('aria-valuenow', String(before + step))
  }

  const now = await speed.getAttribute('aria-valuenow')
  expect(Number(now)).toBe(before + 3)
  for (const slider of await sliders.all())
    await expect(slider).toHaveAttribute('aria-valuenow', now ?? '')
  await expect(speed).toHaveAttribute('aria-valuetext', /^\d+,\d{3} s : /)
  // Le lecteur affiche le même instant que la courbe annonce (« 3,608 s »).
  const time = (await speed.getAttribute('aria-valuetext'))?.split(' : ')[0]
  await expect(page.getByText(time ?? '?', { exact: true })).toBeVisible()

  await page.keyboard.press('Escape')
  await expect(page.getByText(/pour choisir un instant/)).toBeVisible()
})
