/**
 * État serveur avec TanStack Query (cadrage §7.4). Le statut est interrogé chaque seconde,
 * jusqu'à `done` ou `failed` (CA3) ; les séries ne sont demandées qu'une fois l'analyse finie.
 */
import { useMutation, useQuery } from '@tanstack/react-query'
import {
  ApiError,
  createAnalysis,
  getAnalysis,
  getLandmarks,
  getSeries,
} from './client'
import type { AnalysisStatus, Handedness } from './types'

export const POLL_INTERVAL_MS = 1000

export function isFinal(status: AnalysisStatus | undefined): boolean {
  return status === 'done' || status === 'failed'
}

export function pollInterval(
  status: AnalysisStatus | undefined,
): number | false {
  return isFinal(status) ? false : POLL_INTERVAL_MS
}

const MAX_RETRIES = 3

/** Une erreur du client (4xx, par exemple 404) est définitive ; le reste est passager. */
function isClientError(error: unknown): boolean {
  return error instanceof ApiError && error.status >= 400 && error.status < 500
}

/**
 * Intervalle de suivi : chaque seconde jusqu'à `done` ou `failed` (CA3). Une erreur passagère
 * (réseau, redémarrage de l'API, 5xx) ne l'arrête pas ; un 4xx, si (relecture T11, H1).
 */
export function analysisRefetchInterval(
  data: { status: AnalysisStatus } | undefined,
  error: unknown,
): number | false {
  if (isClientError(error)) return false
  return pollInterval(data?.status)
}

export function shouldRetry(failureCount: number, error: unknown): boolean {
  return !isClientError(error) && failureCount < MAX_RETRIES
}

export function useCreateAnalysis() {
  return useMutation({
    mutationFn: (input: {
      video: File
      captureFps: number
      handedness: Handedness
    }) => createAnalysis(input.video, input.captureFps, input.handedness),
  })
}

export function useAnalysis(id: string) {
  return useQuery({
    queryKey: ['analysis', id],
    queryFn: () => getAnalysis(id),
    refetchInterval: (query) =>
      analysisRefetchInterval(query.state.data, query.state.error),
    retry: shouldRetry,
  })
}

export function useSeries(id: string, enabled: boolean) {
  return useQuery({
    queryKey: ['series', id],
    queryFn: () => getSeries(id),
    enabled,
    staleTime: Infinity, // une analyse terminée ne change plus
  })
}

/** Squelette (T12) : demandé une fois l'analyse finie, comme les séries. */
export function useLandmarks(id: string, enabled: boolean) {
  return useQuery({
    queryKey: ['landmarks', id],
    queryFn: () => getLandmarks(id),
    enabled,
    staleTime: Infinity,
  })
}
