/** Analyse inconnue : message clair, et le suivi s'arrête (pas de 404 en boucle). */
import { expect, test } from '@playwright/test'
import { apiError, mockApi } from './mockApi'

test('un 404 affiche « Analyse introuvable » et arrête le suivi', async ({
  page,
}) => {
  let calls = 0
  await mockApi(page, {
    analysis: () => {
      calls += 1
      return apiError(404, 'Analyse introuvable')
    },
  })

  await page.goto('/analyses/inconnue')

  await expect(
    page.getByRole('heading', { name: 'Analyse introuvable' }),
  ).toBeVisible()
  const seen = calls
  await page.waitForTimeout(2500) // plus de deux intervalles de suivi
  expect(calls).toBe(seen)
})
