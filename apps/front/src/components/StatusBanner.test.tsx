import { describe, expect, it } from 'vitest'
import { renderHtml, textOf } from '../test/render'
import { StatusBanner } from './StatusBanner'

describe('StatusBanner (R4, CA1, CA3)', () => {
  it('nomme chaque statut en clair', () => {
    expect(
      textOf(
        renderHtml(<StatusBanner status="queued" progress={0} error={null} />),
      ),
    ).toContain('En file')
    expect(
      textOf(
        renderHtml(
          <StatusBanner status="processing" progress={0.05} error={null} />,
        ),
      ),
    ).toContain('En cours (5 %)')
    expect(
      textOf(
        renderHtml(<StatusBanner status="done" progress={1} error={null} />),
      ),
    ).toContain('Terminée')
  })

  it('montre le message d’erreur d’une analyse échouée', () => {
    const text = textOf(
      renderHtml(
        <StatusBanner
          status="failed"
          progress={0.05}
          error="analyse interrompue"
        />,
      ),
    )

    expect(text).toContain('Échec')
    expect(text).toContain('analyse interrompue')
  })
})
