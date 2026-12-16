/** Parcours complet (CA1, CA3) : dépôt, redirection, suivi jusqu'à `done`, résultats. */
import { expect, test } from '@playwright/test'
import {
  ANALYSIS_ID,
  FAKE_VIDEO,
  done,
  mockApi,
  ok,
  pending,
  sequence,
  series,
} from './mockApi'

test('dépôt, suivi queued → processing → done, puis tableau par tour', async ({
  page,
}) => {
  await mockApi(page, {
    create: () => ({
      status: 202,
      body: { id: ANALYSIS_ID, status: 'queued' },
    }),
    analysis: sequence(
      ok(pending('queued', 0)),
      ok(pending('processing', 0.4)),
      ok(done),
    ),
    series: () => ok(series),
  })

  await page.goto('/')
  await page.getByLabel('Vidéo du lancer').setInputFiles(FAKE_VIDEO)
  await page.getByLabel('Cadence de capture').fill('240')
  await page.getByRole('button', { name: 'Analyser' }).click()

  await expect(page).toHaveURL(`/analyses/${ANALYSIS_ID}`)
  await expect(page.getByText('En file')).toBeVisible()
  await expect(page.getByText('En cours (40 %)')).toBeVisible()
  await expect(page.getByText('Terminée')).toBeVisible()
  const rows = page.getByRole('button', { name: /^Tour \d$/ })
  await expect(rows).toHaveCount(3)
  await expect(page.getByRole('cell', { name: '6,21 m/s' })).toBeVisible()
  await expect(page.getByRole('slider')).toHaveCount(3)
})
