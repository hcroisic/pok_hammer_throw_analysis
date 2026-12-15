import { describe, expect, it } from 'vitest'
import type { Quality } from '../api/types'
import { analysis } from '../test/fixtures'
import { renderHtml, textOf } from '../test/render'
import { QualitySummary } from './QualitySummary'

function render(quality: Partial<Quality>, turns = 2, captureFps = 240) {
  const a = analysis()
  return textOf(
    renderHtml(
      <QualitySummary
        quality={{ ...a.quality!, ...quality }}
        video={{ ...a.video, captureFps }}
        turnCount={turns}
      />,
    ),
  )
}

describe('QualitySummary : faible confiance globale expliquée (R3, relecture T11, M2)', () => {
  it('renvoie aux motifs par tour quand un tour est faible', () => {
    expect(render({})).toContain('voir les motifs par tour')
  })

  it('aucun tour détecté', () => {
    expect(render({}, 0)).toContain('aucun tour détecté')
  })

  it('inversion gauche/droite sur toute la vidéo (H1)', () => {
    const text = render({
      anchoring: {
        expectedLiftedFoot: 'right',
        mismatchedTurns: [1, 2],
        globalInversion: true,
        rotationSenseChecked: false,
      },
    })
    expect(text).toContain('pied levé inversé sur toute la vidéo')
  })

  it('cadence à virgule et précision absente en tiret (B7)', () => {
    const text = render({ timingPrecisionMs: null }, 2, 29.97)
    expect(text).toContain('29,97 images/s')
    expect(text).toContain('Précision des instants —')
  })
})
