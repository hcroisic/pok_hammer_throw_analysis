import { describe, expect, it } from 'vitest'
import type { Landmarks, SeriesEvent } from '../api/types'
import {
  EVENT_WINDOW_S,
  adjacentEventFrame,
  eventLabel,
  nearestEvent,
  skeletonAt,
} from './skeleton'

/** 33 points sur une ligne, image 1000 × 500 ; une seule image. */
function landmarks(
  edit: (
    points: ([number, number] | null)[],
    interpolated: boolean[],
  ) => void = () => {},
): Landmarks {
  const points: ([number, number] | null)[] = Array.from(
    { length: 33 },
    (_, k) => [k / 100, 0.5],
  )
  const interpolated = Array.from({ length: 33 }, () => false)
  edit(points, interpolated)
  return {
    captureFps: 240,
    imageSize: [1000, 500],
    points: [points],
    interpolated: [interpolated],
  }
}

describe('skeletonAt : segments et points d’une image', () => {
  it('passe en pixels de l’image (coordonnées normalisées × taille)', () => {
    const { segments } = skeletonAt(landmarks(), 0)
    const shoulders = segments.find((s) => s.key === '11-12')

    expect(shoulders).toMatchObject({ x1: 110, y1: 250, x2: 120, y2: 250 })
  })

  it('un segment est interpolé dès qu’un de ses bouts l’est (R1)', () => {
    const { segments, joints } = skeletonAt(
      landmarks((_, interp) => (interp[15] = true)),
      0,
    )

    expect(segments.find((s) => s.key === '13-15')?.interpolated).toBe(true)
    expect(segments.find((s) => s.key === '11-13')?.interpolated).toBe(false)
    expect(joints.find((j) => j.index === 15)?.interpolated).toBe(true)
  })

  it('un point non fiable (null) n’a ni point ni segment (R2)', () => {
    const { segments, joints } = skeletonAt(
      landmarks((points) => (points[15] = null)),
      0,
    )

    expect(segments.some((s) => s.key === '13-15')).toBe(false)
    expect(joints.some((j) => j.index === 15)).toBe(false)
    expect(segments.some((s) => s.key === '11-13')).toBe(true)
  })

  it('pied droit (cheville, talon, pointe) marqué, pas le gauche', () => {
    const { joints } = skeletonAt(landmarks(), 0)
    const rightFoot = joints.filter((j) => j.rightFoot).map((j) => j.index)

    expect(rightFoot).toEqual([28, 30, 32])
  })

  it('ni visage (hors nez) ni doigts', () => {
    const { joints } = skeletonAt(landmarks(), 0)
    const shown = joints.map((j) => j.index)

    expect(shown).toContain(0)
    for (const hidden of [1, 5, 10, 17, 22]) expect(shown).not.toContain(hidden)
  })

  it('image hors des données : rien', () => {
    expect(skeletonAt(landmarks(), 3)).toEqual({ segments: [], joints: [] })
  })
})

const EVENTS: SeriesEvent[] = [
  { type: 'lowPoint', t: 4.0917, frame: 982 },
  { type: 'liftoff', t: 4.4875, frame: 1077, turn: 1 },
  { type: 'touchdown', t: 4.8417, frame: 1162, turn: 1 },
  { type: 'lowPoint', t: 5.0625, frame: 1215 },
]

describe('événements proches de l’image affichée', () => {
  it('fenêtre de 50 ms réelles : 12 images à 240 i/s', () => {
    expect(EVENT_WINDOW_S).toBe(0.05)
    expect(nearestEvent(EVENTS, 1150, 240)?.frame).toBe(1162)
    expect(nearestEvent(EVENTS, 1149, 240)).toBeNull()
  })

  it('garde le plus proche', () => {
    expect(nearestEvent(EVENTS, 1210, 240)?.type).toBe('lowPoint')
  })

  it('libellé avec le tour et le décompte en images (R9)', () => {
    const touchdown = EVENTS[2]

    expect(eventLabel(touchdown, 1159, 240)).toBe(
      'Pose du pied droit (T1) · dans 3 images',
    )
    expect(eventLabel(touchdown, 1162, 240)).toBe(
      'Pose du pied droit (T1) · à cette image',
    )
    expect(eventLabel(touchdown, 1163, 240)).toBe(
      'Pose du pied droit (T1) · il y a 1 image',
    )
    expect(eventLabel(EVENTS[1], 1077, 240)).toBe(
      'Lever du pied droit (T1) · à cette image',
    )
    expect(eventLabel(EVENTS[0], 980, 240)).toBe('Point bas · dans 2 images')
  })

  it('sous 120 images/s, l’instant est dit imprécis (R9)', () => {
    expect(eventLabel(EVENTS[1], 1077, 60)).toBe(
      'Lever du pied droit (T1) · à cette image · imprécis (moins de 120 images/s)',
    )
    expect(eventLabel(EVENTS[1], 1077, 120)).toBe(
      'Lever du pied droit (T1) · à cette image',
    )
  })

  it('événement précédent et suivant, strictement', () => {
    expect(adjacentEventFrame(EVENTS, 1162, 1)).toBe(1215)
    expect(adjacentEventFrame(EVENTS, 1162, -1)).toBe(1077)
    expect(adjacentEventFrame(EVENTS, 1000, -1)).toBe(982)
    expect(adjacentEventFrame(EVENTS, 1215, 1)).toBeNull()
    expect(adjacentEventFrame(EVENTS, 982, -1)).toBeNull()
  })
})
