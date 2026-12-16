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

  it('en échec, dit quoi faire et garde le message de l’API en détail (relecture T11, M3)', () => {
    const text = textOf(
      renderHtml(
        <StatusBanner
          status="failed"
          progress={0.1}
          error="aucune image lisible : data/demo/video.mp4"
        />,
      ),
    )

    expect(text).toContain(
      'L’analyse n’a pas abouti. Déposez de nouveau la vidéo ; si l’échec se répète, vérifiez qu’elle s’ouvre (MP4 ou MOV) ou essayez-en une autre.',
    )
    expect(text).toContain(
      'Détail : aucune image lisible : data/demo/video.mp4',
    )
  })

  it('en échec sans message de l’API, la consigne suffit (M3)', () => {
    const text = textOf(
      renderHtml(<StatusBanner status="failed" progress={0} error={null} />),
    )

    expect(text).toContain('Déposez de nouveau la vidéo')
    expect(text).not.toContain('Détail')
  })
})
