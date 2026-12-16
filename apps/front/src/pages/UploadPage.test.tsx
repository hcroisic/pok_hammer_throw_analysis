import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'
import { renderHtml, textOf } from '../test/render'
import { UploadPage } from './UploadPage'

function render() {
  return textOf(
    renderHtml(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <UploadPage />
        </MemoryRouter>
      </QueryClientProvider>,
    ),
  )
}

describe('UploadPage : où va la vidéo (relecture ui-reviewer T11, B9)', () => {
  it('précise par un astérisque que « cet ordinateur » est celui où tourne l’API', () => {
    const text = render()

    expect(text).toContain('La vidéo reste sur cet ordinateur*.')
    expect(text).toContain(
      '* L’ordinateur où tourne l’analyse (l’API) : depuis un téléphone, la vidéo lui est envoyée.',
    )
  })
})
