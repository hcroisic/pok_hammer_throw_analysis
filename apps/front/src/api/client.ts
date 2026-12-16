/**
 * Appels à l'API (cadrage §7.2). L'URL de base vient de `VITE_API_URL` (défaut : l'API locale de
 * `make dev`, dont le CORS accepte http://localhost:5173).
 */
import type {
  Analysis,
  CreatedAnalysis,
  Handedness,
  Landmarks,
  Series,
} from './types'

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

export function apiUrl(path: string): string {
  return `${API_URL.replace(/\/$/, '')}${path}`
}

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

interface FieldError {
  field: string | null
  message: string
}

/** Message lisible depuis le corps d'erreur de l'API (`detail` : texte ou liste de champs). */
export function errorMessage(status: number, body: unknown): string {
  const detail = (body as { detail?: unknown } | null)?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length > 0) {
    const text = (detail as FieldError[])
      .map((e) => (e.field ? `champ « ${e.field} » : ${e.message}` : e.message))
      .join(' ; ')
    return text.charAt(0).toUpperCase() + text.slice(1)
  }
  return `Erreur du serveur (${status})`
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(apiUrl(path), init)
  } catch {
    // Réseau coupé, API arrêtée, ou connexion fermée par l'API après un 413 précoce.
    throw new ApiError(
      0,
      'API injoignable : vérifiez qu’elle est lancée (make dev).',
    )
  }
  const body: unknown = await response.json().catch(() => null)
  if (!response.ok)
    throw new ApiError(response.status, errorMessage(response.status, body))
  return body as T
}

export function createAnalysis(
  video: File,
  captureFps: number,
  handedness: Handedness,
): Promise<CreatedAnalysis> {
  const form = new FormData()
  form.append('video', video)
  form.append('captureFps', String(captureFps))
  form.append('handedness', handedness)
  return request<CreatedAnalysis>('/analyses', { method: 'POST', body: form })
}

export function getAnalysis(id: string): Promise<Analysis> {
  return request<Analysis>(`/analyses/${encodeURIComponent(id)}`)
}

export function getSeries(id: string): Promise<Series> {
  return request<Series>(`/analyses/${encodeURIComponent(id)}/series`)
}

/** Points image par image, pour le squelette (T12). */
export function getLandmarks(id: string): Promise<Landmarks> {
  return request<Landmarks>(`/analyses/${encodeURIComponent(id)}/landmarks`)
}

/** Adresse de la vidéo pour `<video src>` : le lecteur fait ses requêtes `Range` lui-même. */
export function videoUrl(id: string): string {
  return apiUrl(`/analyses/${encodeURIComponent(id)}/video`)
}
