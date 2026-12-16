/**
 * Conversion entre le temps du fichier vidéo et le numéro d'image (T12, fiche §1).
 * - temps du fichier (`currentTime`, `mediaTime`) = image / `fileFps` ;
 * - temps d'analyse (`series.t`) = image / `captureFps` (R8), jamais `currentTime`.
 */

/**
 * Image affichée d'après `mediaTime` (début de l'image, `requestVideoFrameCallback`).
 * `null` hors de [0, images − 1] : le fichier peut compter plus d'images que les points mesurés,
 * et l'on ne dessine alors rien plutôt qu'un squelette figé sur une autre image.
 */
export function frameAtMediaTime(
  mediaTime: number,
  fileFps: number,
  frames: number,
): number | null {
  const frame = Math.round(mediaTime * fileFps)
  return frame >= 0 && frame < frames ? frame : null
}

/** Temps du fichier où aller pour montrer `frame` : le milieu de l'image (arrondis du conteneur). */
export function seekTime(frame: number, fileFps: number): number {
  return (frame + 0.5) / fileFps
}
