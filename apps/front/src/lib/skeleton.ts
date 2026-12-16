/**
 * Squelette d'une image (T12, CA6) et événements proches, en fonctions pures.
 * Indices MediaPipe : 0 nez, 11-16 épaules, coudes, poignets, 23-32 hanches, genoux, chevilles,
 * talons, pointes. Un point `null` (R2) n'a ni point ni segment ; un segment est interpolé dès
 * qu'un de ses bouts l'est (R1).
 */
import type { Landmarks, SeriesEvent } from '../api/types'

export const SKELETON_EDGES: readonly (readonly [number, number])[] = [
  [11, 12], [11, 23], [12, 24], [23, 24],
  [11, 13], [13, 15], [12, 14], [14, 16],
  [23, 25], [25, 27], [24, 26], [26, 28],
  [27, 29], [29, 31], [27, 31], [28, 30], [30, 32], [28, 32],
] // prettier-ignore

/** Points dessinés : nez, bras, jambes, pieds (ni visage ni doigts). */
export const SKELETON_JOINTS: readonly number[] = [
  0, 11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32,
]

/** Cheville, talon et pointe droits : le pied des mesures, dessiné en carrés. */
export const RIGHT_FOOT: ReadonlySet<number> = new Set([28, 30, 32])

export interface SkeletonSegment {
  key: string
  x1: number
  y1: number
  x2: number
  y2: number
  interpolated: boolean
}

export interface SkeletonJoint {
  index: number
  x: number
  y: number
  interpolated: boolean
  rightFoot: boolean
}

/** Segments et points de l'image `frame`, en pixels de l'image (`imageSize`). */
export function skeletonAt(
  landmarks: Landmarks,
  frame: number,
): { segments: SkeletonSegment[]; joints: SkeletonJoint[] } {
  const points = landmarks.points[frame]
  const interp = landmarks.interpolated[frame] ?? []
  if (!points) return { segments: [], joints: [] }
  const [w, h] = landmarks.imageSize
  const px = (k: number) => {
    const p = points[k]
    return p ? { x: p[0] * w, y: p[1] * h } : null
  }
  const segments: SkeletonSegment[] = []
  for (const [a, b] of SKELETON_EDGES) {
    const pa = px(a)
    const pb = px(b)
    if (!pa || !pb) continue
    segments.push({
      key: `${a}-${b}`,
      x1: pa.x,
      y1: pa.y,
      x2: pb.x,
      y2: pb.y,
      interpolated: Boolean(interp[a] || interp[b]),
    })
  }
  const joints: SkeletonJoint[] = []
  for (const index of SKELETON_JOINTS) {
    const p = px(index)
    if (!p) continue
    joints.push({
      index,
      ...p,
      interpolated: Boolean(interp[index]),
      rightFoot: RIGHT_FOOT.has(index),
    })
  }
  return { segments, joints }
}

/** Un événement s'affiche sur la vidéo à moins de 50 ms réelles (12 images à 240 i/s). */
export const EVENT_WINDOW_S = 0.05

/** Événement le plus proche de `frame`, dans la fenêtre ; sinon `null`. */
export function nearestEvent(
  events: SeriesEvent[],
  frame: number,
  captureFps: number,
): SeriesEvent | null {
  const window = Math.round(EVENT_WINDOW_S * captureFps)
  let best: SeriesEvent | null = null
  for (const event of events) {
    const gap = Math.abs(event.frame - frame)
    if (gap > window) continue
    if (best === null || gap < Math.abs(best.frame - frame)) best = event
  }
  return best
}

const EVENT_NAMES: Record<SeriesEvent['type'], string> = {
  lowPoint: 'Point bas',
  liftoff: 'Lever du pied droit',
  touchdown: 'Pose du pied droit',
}

const images = (n: number) => `${n} image${n > 1 ? 's' : ''}`

/** Sous cette cadence de capture, un instant est dit « imprécis » (R9). */
export const IMPRECISE_BELOW_FPS = 120

/** « Pose du pied droit (T2) · dans 3 images » : le décompte donne la précision (R9). */
export function eventLabel(
  event: SeriesEvent,
  frame: number,
  captureFps: number,
): string {
  const name =
    event.turn === undefined
      ? EVENT_NAMES[event.type]
      : `${EVENT_NAMES[event.type]} (T${event.turn})`
  const offset = event.frame - frame
  const when =
    offset === 0
      ? 'à cette image'
      : offset > 0
        ? `dans ${images(offset)}`
        : `il y a ${images(-offset)}`
  const imprecise =
    captureFps < IMPRECISE_BELOW_FPS
      ? ` · imprécis (moins de ${IMPRECISE_BELOW_FPS} images/s)`
      : ''
  return `${name} · ${when}${imprecise}`
}

/** Image de l'événement suivant (`+1`) ou précédent (`-1`), strictement ; sinon `null`. */
export function adjacentEventFrame(
  events: SeriesEvent[],
  frame: number,
  direction: 1 | -1,
): number | null {
  const frames = events.map((e) => e.frame)
  const candidates =
    direction > 0
      ? frames.filter((f) => f > frame)
      : frames.filter((f) => f < frame)
  if (candidates.length === 0) return null
  return direction > 0 ? Math.min(...candidates) : Math.max(...candidates)
}
