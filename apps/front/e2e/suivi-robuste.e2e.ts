/**
 * Non-régression de la relecture T11 (H1) : des coupures réseau et des 503 pendant le suivi ne
 * font jamais apparaître l'écran « Erreur », et l'analyse finit par s'afficher.
 *
 * Quatre échecs de suite dépassent les 3 relances (`shouldRetry`) : la requête passe à l'état
 * « erreur avec données ». Le test vérifie donc les deux protections de H1 : le suivi continue
 * après l'erreur (`analysisRefetchInterval`), et la page garde les données (`AnalysisPage`).
 */
import { expect, test } from '@playwright/test'
import {
  ANALYSIS_ID,
  apiError,
  done,
  mockApi,
  ok,
  pending,
  sequence,
  series,
} from './mockApi'

test('erreurs passagères pendant le suivi : pas d’écran « Erreur »', async ({
  page,
}) => {
  test.setTimeout(40_000) // relances à 1 s, 2 s et 4 s, puis suivi : « Terminée » vers 10 s
  // Note dans la page tout titre « Erreur » apparu, même brièvement.
  await page.addInitScript(() => {
    const seen = { error: false }
    Object.assign(window, { __seen: seen })
    new MutationObserver(() => {
      for (const heading of document.querySelectorAll('h1, h2, h3'))
        if (heading.textContent?.trim() === 'Erreur') seen.error = true
    }).observe(document, { childList: true, subtree: true })
  })
  await mockApi(page, {
    analysis: sequence(
      ok(pending('processing', 0.2)),
      'network-error',
      apiError(503, 'Service indisponible'),
      'network-error',
      apiError(503, 'Service indisponible'),
      ok(pending('processing', 0.6)),
      ok(done),
    ),
    series: () => ok(series),
  })

  await page.goto(`/analyses/${ANALYSIS_ID}`)

  await expect(page.getByText('Terminée')).toBeVisible({ timeout: 20_000 })
  await expect(page.getByRole('button', { name: /^Tour \d$/ })).toHaveCount(3)
  const seen = await page.evaluate(
    () => (window as unknown as { __seen: { error: boolean } }).__seen,
  )
  expect(seen.error).toBe(false)
})
