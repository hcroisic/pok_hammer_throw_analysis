import { describe, expect, it } from 'vitest'
import { ApiError } from './client'
import {
  POLL_INTERVAL_MS,
  analysisRefetchInterval,
  isFinal,
  pollInterval,
  shouldRetry,
} from './hooks'

describe('suivi du statut (CA3, R4)', () => {
  it('interroge chaque seconde tant que l’analyse n’est pas finie', () => {
    expect(POLL_INTERVAL_MS).toBe(1000)
    expect(pollInterval(undefined)).toBe(1000)
    expect(pollInterval('queued')).toBe(1000)
    expect(pollInterval('processing')).toBe(1000)
  })

  it('s’arrête à done et à failed', () => {
    expect(pollInterval('done')).toBe(false)
    expect(pollInterval('failed')).toBe(false)
    expect(isFinal('done')).toBe(true)
    expect(isFinal('processing')).toBe(false)
  })
})

describe('suivi robuste aux erreurs passagères (relecture T11, H1)', () => {
  const processing = { status: 'processing' as const }

  it('continue après une erreur réseau ou serveur (5xx), avec les dernières données', () => {
    expect(
      analysisRefetchInterval(processing, new TypeError('Failed to fetch')),
    ).toBe(1000)
    expect(
      analysisRefetchInterval(processing, new ApiError(502, 'Bad gateway')),
    ).toBe(1000)
    expect(
      analysisRefetchInterval(undefined, new ApiError(0, 'API injoignable')),
    ).toBe(1000)
  })

  it('s’arrête sur une erreur du client (404 : analyse introuvable)', () => {
    expect(
      analysisRefetchInterval(
        undefined,
        new ApiError(404, 'Analyse introuvable'),
      ),
    ).toBe(false)
  })

  it('s’arrête à la fin même si une erreur a précédé', () => {
    expect(analysisRefetchInterval({ status: 'done' }, null)).toBe(false)
  })

  it('réessaie les erreurs passagères, jamais un 4xx', () => {
    expect(shouldRetry(0, new TypeError('Failed to fetch'))).toBe(true)
    expect(shouldRetry(3, new TypeError('Failed to fetch'))).toBe(false)
    expect(shouldRetry(0, new ApiError(404, 'Analyse introuvable'))).toBe(false)
  })
})
