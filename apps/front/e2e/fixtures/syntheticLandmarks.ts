/**
 * Points synthétiques pour `GET /analyses/{id}/landmarks` (T12) : un bonhomme qui tourne, calculé,
 * sans aucun athlète réel (même en nombres). Mêmes images que `reference-01` (1661 à 240 i/s),
 * pour que les séries, les tours et les événements de la fixture restent valables :
 * - les mains passent au plus bas aux points bas de `doneSeries` ;
 * - le pied droit se lève entre chaque lever et chaque pose ;
 * - poignet et coude gauches interpolés quand le bras passe derrière (R1) ;
 * - poignet gauche absent sur 30 images (125 ms, au-delà des 100 ms de R2).
 * La vidéo synthétique (`apps/api/tests/synthetic_video.py`) dessine ce même bonhomme.
 */
import type {
  ImagePoint,
  Landmarks,
  Series,
  SeriesEvent,
} from '../../src/api/types'
import { doneSeries } from './reference-01'

/** Images où le poignet gauche manque : 30 images à 240 i/s = 125 ms (trou non comblé, R2). */
export const GAP_FRAMES: [number, number] = [1300, 1330]

const L_SHOULDER = 11
const R_SHOULDER = 12
const L_ELBOW = 13
const R_ELBOW = 14
const L_WRIST = 15
const R_WRIST = 16
const RIGHT_LEG = [26, 28, 30, 32] // genou, cheville, talon, pointe

/** Angle du marteau : 2πk au k-ième point bas, linéaire entre deux, prolongé aux bords. */
function hammerAngle(frame: number, lows: number[]): number {
  if (lows.length < 2) return (2 * Math.PI * frame) / 240
  let k = 0
  while (k < lows.length - 2 && frame > lows[k + 1]) k += 1
  const span = lows[k + 1] - lows[k]
  return 2 * Math.PI * (k + (frame - lows[k]) / span)
}

/** Hauteur du pied droit levé (0 à 1) entre un lever et la pose qui suit. */
function rightFootLift(frame: number, events: SeriesEvent[]): number {
  for (const lift of events.filter((e) => e.type === 'liftoff')) {
    const land = events.find(
      (e) => e.type === 'touchdown' && e.turn === lift.turn,
    )
    if (land && frame >= lift.frame && frame <= land.frame)
      return Math.sin(
        (Math.PI * (frame - lift.frame)) / (land.frame - lift.frame),
      )
  }
  return 0
}

const round = (v: number) => Math.round(v * 10_000) / 10_000

export function syntheticLandmarks(series: Series = doneSeries): Landmarks {
  const frames = series.t.length
  const lows = series.events
    .filter((e) => e.type === 'lowPoint')
    .map((e) => e.frame)
  const points: (ImagePoint | null)[][] = []
  const interpolated: boolean[][] = []
  for (let i = 0; i < frames; i += 1) {
    const theta = hammerAngle(i, lows)
    const cx = 0.45 + (0.06 * i) / frames // le lanceur avance dans le cercle
    const turn = Math.cos(theta) // largeur apparente des épaules et des hanches
    const hand: ImagePoint = [
      cx + 0.16 * Math.sin(theta),
      0.6 + 0.1 * Math.cos(theta), // y vers le bas : point bas à θ = 2πk
    ]
    const lift = 0.06 * rightFootLift(i, series.events)
    const p: ImagePoint[] = Array.from({ length: 33 }, () => [cx, 0.3])
    p[L_SHOULDER] = [cx + 0.06 * turn, 0.4]
    p[R_SHOULDER] = [cx - 0.06 * turn, 0.4]
    p[L_WRIST] = [hand[0] + 0.012, hand[1]]
    p[R_WRIST] = [hand[0] - 0.012, hand[1]]
    p[L_ELBOW] = [(p[L_SHOULDER][0] + hand[0]) / 2, (0.4 + hand[1]) / 2]
    p[R_ELBOW] = [(p[R_SHOULDER][0] + hand[0]) / 2, (0.4 + hand[1]) / 2]
    for (const k of [17, 19, 21]) p[k] = p[L_WRIST]
    for (const k of [18, 20, 22]) p[k] = p[R_WRIST]
    for (const [k, side] of [
      [23, 1],
      [24, -1],
    ] as const) {
      const x = cx + side * 0.045 * turn
      p[k] = [x, 0.6] // hanche
      p[k + 2] = [x, 0.74] // genou
      p[k + 4] = [x, 0.88] // cheville
      p[k + 6] = [x - 0.012, 0.9] // talon
      p[k + 8] = [x + 0.025, 0.9] // pointe
    }
    for (const k of RIGHT_LEG) p[k] = [p[k][0], p[k][1] - lift]
    p[26] = [p[26][0] + lift * 0.5, p[26][1]]

    const behind = Math.cos(theta) < -0.75 // bras gauche masqué par le corps
    const interp = Array.from(
      { length: 33 },
      (_, k) => behind && (k === L_WRIST || k === L_ELBOW),
    )
    const frame: (ImagePoint | null)[] = p.map(([x, y]): ImagePoint => [
      round(x),
      round(y),
    ])
    if (i >= GAP_FRAMES[0] && i < GAP_FRAMES[1]) {
      frame[L_WRIST] = null
      interp[L_WRIST] = false
    }
    points.push(frame)
    interpolated.push(interp)
  }
  return { captureFps: 240, imageSize: [1920, 1080], points, interpolated }
}
