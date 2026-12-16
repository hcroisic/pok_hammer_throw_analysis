/**
 * Contrôles avant l'envoi (R7, R8) : les mêmes que l'API, pour un message clair sans attendre
 * l'envoi d'un gros fichier (que le navigateur peut sinon signaler comme une erreur réseau).
 */
export const MAX_UPLOAD_BYTES = 300 * 1024 * 1024 // R7
export const MAX_CAPTURE_FPS = 1000

/** Cadence de capture saisie (« 240 », « 29,97 ») ; `null` si invalide. */
export function parseCaptureFps(text: string): number | null {
  const trimmed = text.trim()
  if (!/^\d+([.,]\d+)?$/.test(trimmed)) return null
  const fps = Number(trimmed.replace(',', '.'))
  return fps > 0 && fps <= MAX_CAPTURE_FPS ? fps : null
}

/** Raison de refuser le fichier avant l'envoi, ou `null` (messages identiques à ceux de l'API). */
export function uploadProblem(file: {
  name: string
  size: number
}): string | null {
  if (!/\.(mp4|mov)$/i.test(file.name))
    return 'Format non supporté (MP4 ou MOV)'
  if (file.size > MAX_UPLOAD_BYTES) return 'Fichier trop lourd (au plus 300 Mo)'
  return null
}
