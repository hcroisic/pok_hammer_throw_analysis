import { describe, expect, it } from 'vitest'
import { analysis, turn } from '../test/fixtures'
import { renderHtml, textOf } from '../test/render'
import { TurnTable } from './TurnTable'

const noop = () => {}

describe('TurnTable (M5, R5, R3, R9)', () => {
  it('donne les unités dans les en-têtes et une ligne par tour', () => {
    const a = analysis()
    const text = textOf(
      renderHtml(
        <TurnTable
          turns={a.turns}
          quality={a.quality}
          selectedTurn={null}
          onSelect={noop}
        />,
      ),
    )

    for (const header of [
      'Durée (s)',
      'Avance du pied droit (ms)',
      'Vitesse max des mains (m/s)',
      'Perte de rayon max (cm)',
    ]) {
      expect(text).toContain(header)
    }
    expect(text).toContain('Tour 1')
    expect(text).toContain('Tour 2')
    expect(text).toContain('221 ms ± 4 ms')
    expect(text).toContain('6,21 m/s')
  })

  it('affiche « — » pour une valeur absente, jamais 0, et l’ancienne clé manquante', () => {
    const turns = [
      turn(1, {
        rightFootLeadMs: null,
        radiusLossMaxCm: null,
        handsSpeedMaxMps: undefined,
      }),
    ]
    const text = textOf(
      renderHtml(
        <TurnTable
          turns={turns}
          quality={null}
          selectedTurn={null}
          onSelect={noop}
        />,
      ),
    )

    expect(text).toContain('—')
    expect(text).not.toContain('0 ms')
    expect(text).not.toContain('NaN')
  })

  it('explique la faible confiance en clair (R3) et marque « imprécis » sous 120 i/s (R9)', () => {
    const a = analysis()
    const quality = { ...a.quality!, imprecise: true, timingPrecisionMs: 33.33 }
    const text = textOf(
      renderHtml(
        <TurnTable
          turns={a.turns}
          quality={quality}
          selectedTurn={null}
          onSelect={noop}
        />,
      ),
    )

    expect(text).toContain('Faible confiance')
    expect(text).toContain('vitesse : moins de 80 % d’images fiables')
    expect(text).toContain('(imprécis)')
  })

  it('marque le tour sélectionné', () => {
    const a = analysis()
    const html = renderHtml(
      <TurnTable
        turns={a.turns}
        quality={a.quality}
        selectedTurn={2}
        onSelect={noop}
      />,
    )

    expect(html).toMatch(/aria-pressed="true"[^>]*>[^<]*Tour 2/)
  })
})
