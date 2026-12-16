import { describe, expect, it } from 'vitest'
import { frameAtMediaTime, seekTime } from './videoTime'

/** Ralenti à 240 i/s exporté à 30 i/s : la lecture dure 8 fois le geste (R8). */
const FILE_FPS = 30
const CAPTURE_FPS = 240

describe('frameAtMediaTime : temps du fichier → numéro d’image', () => {
  it('passe par la cadence du fichier, jamais par celle de capture (R8)', () => {
    const frame = frameAtMediaTime(1.0, FILE_FPS, 1661)

    expect(frame).toBe(30) // et non 240 (1,0 s × 240)
    expect((frame ?? Number.NaN) / CAPTURE_FPS).toBeCloseTo(0.125, 9) // temps réel du geste
  })

  it('arrondit à l’image la plus proche : `mediaTime` est le début de l’image', () => {
    // 7 / 30 = 0,2333… arrondi à la milliseconde par le conteneur WebM
    expect(frameAtMediaTime(0.233, FILE_FPS, 1661)).toBe(7)
    expect(frameAtMediaTime(0.234, FILE_FPS, 1661)).toBe(7)
  })

  it('hors des points mesurés : null, jamais la dernière image figée', () => {
    expect(frameAtMediaTime(-0.5, FILE_FPS, 100)).toBeNull()
    expect(frameAtMediaTime(60, FILE_FPS, 100)).toBeNull()
    expect(frameAtMediaTime(100 / FILE_FPS, FILE_FPS, 100)).toBeNull()
    expect(frameAtMediaTime(99 / FILE_FPS, FILE_FPS, 100)).toBe(99)
  })

  it('cadence du fichier non entière (reference-01 : 29,947 i/s)', () => {
    expect(frameAtMediaTime(982 / 29.947, 29.947, 1661)).toBe(982)
  })
})

describe('seekTime : numéro d’image → temps du fichier où aller', () => {
  it('vise le milieu de l’image, pour ne pas tomber sur la précédente', () => {
    expect(seekTime(30, FILE_FPS)).toBeCloseTo(30.5 / 30, 9)
    expect(seekTime(0, FILE_FPS)).toBeCloseTo(0.5 / 30, 9)
  })

  it('tour 1 de l’exemple de la fiche : image 982 → 32,75 s de lecture', () => {
    expect(seekTime(982, FILE_FPS)).toBeCloseTo(32.75, 9)
  })

  it('aller-retour : l’image visée est bien relue', () => {
    for (const frame of [0, 1, 7, 500, 1660]) {
      const middle = seekTime(frame, 29.947)
      const start = frame / 29.947 // `mediaTime` de l’image affichée
      expect(middle).toBeGreaterThan(start)
      expect(frameAtMediaTime(start, 29.947, 1661)).toBe(frame)
    }
  })
})
