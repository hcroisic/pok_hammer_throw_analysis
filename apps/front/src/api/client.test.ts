import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  ApiError,
  apiUrl,
  createAnalysis,
  errorMessage,
  getAnalysis,
  getLandmarks,
  getSeries,
  videoUrl,
} from './client'

function jsonResponse(
  status: number,
  body: unknown,
  headers: Record<string, string> = {},
) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json', ...headers },
  })
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('createAnalysis', () => {
  it('envoie le formulaire du contrat (video, captureFps, handedness)', async () => {
    const fetchMock = vi.fn(async () =>
      jsonResponse(202, { id: 'abc', status: 'queued' }),
    )
    vi.stubGlobal('fetch', fetchMock)
    const file = new File(['mp4'], 'Marie.mp4', { type: 'video/mp4' })

    const created = await createAnalysis(file, 240, 'right')

    expect(created).toEqual({ id: 'abc', status: 'queued' })
    const [url, init] = fetchMock.mock.calls[0] as unknown as [
      string,
      RequestInit,
    ]
    expect(url).toBe(apiUrl('/analyses'))
    expect(init.method).toBe('POST')
    const body = init.body as FormData
    expect((body.get('video') as File).name).toBe('Marie.mp4')
    expect(body.get('captureFps')).toBe('240')
    expect(body.get('handedness')).toBe('right')
  })

  it('415 : le message de l’API est rendu tel quel (CA2)', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        jsonResponse(415, { detail: 'Format non supporté (MP4 ou MOV)' }),
      ),
    )

    const error = await createAnalysis(
      new File(['x'], 'a.txt'),
      240,
      'right',
    ).catch((e) => e)

    expect(error).toBeInstanceOf(ApiError)
    expect(error.status).toBe(415)
    expect(error.message).toBe('Format non supporté (MP4 ou MOV)')
  })
})

describe('getAnalysis et getSeries', () => {
  it('404 donne une ApiError lisible', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => jsonResponse(404, { detail: 'Analyse introuvable' })),
    )

    const error = await getAnalysis('inconnue').catch((e) => e)

    expect(error).toBeInstanceOf(ApiError)
    expect(error.status).toBe(404)
    expect(error.message).toBe('Analyse introuvable')
  })

  it('encode l’identifiant dans l’URL', async () => {
    const fetchMock = vi.fn(async (_url: string) =>
      jsonResponse(200, { t: [] }),
    )
    vi.stubGlobal('fetch', fetchMock)

    await getSeries('a/../b')

    expect(fetchMock.mock.calls[0][0]).toBe(
      apiUrl('/analyses/a%2F..%2Fb/series'),
    )
  })
})

describe('errorMessage', () => {
  it('400 : liste des champs refusés, en clair', () => {
    expect(
      errorMessage(400, {
        detail: [
          { field: 'captureFps', message: 'Input should be greater than 0' },
          { field: 'video', message: 'Field required' },
        ],
      }),
    ).toBe(
      'Champ « captureFps » : Input should be greater than 0 ; champ « video » : Field required',
    )
  })

  it('corps illisible : message générique avec le code', () => {
    expect(errorMessage(502, null)).toBe('Erreur du serveur (502)')
  })
})

describe('API injoignable (relecture T11, M1)', () => {
  it('une erreur réseau devient un message clair en français', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        throw new TypeError('Failed to fetch')
      }),
    )

    const error = await getAnalysis('x').catch((e) => e)

    expect(error).toBeInstanceOf(ApiError)
    expect(error.status).toBe(0)
    expect(error.message).toContain('API injoignable')
  })
})

describe('squelette et vidéo (T12)', () => {
  it('getLandmarks lit /analyses/{id}/landmarks', async () => {
    const body = {
      captureFps: 240,
      imageSize: [1920, 1080],
      points: [],
      interpolated: [],
    }
    const fetchMock = vi.fn(async () => jsonResponse(200, body))
    vi.stubGlobal('fetch', fetchMock)

    await expect(getLandmarks('a b')).resolves.toEqual(body)
    expect(fetchMock).toHaveBeenCalledWith(
      apiUrl('/analyses/a%20b/landmarks'),
      undefined,
    )
  })

  it('videoUrl donne l’adresse lue par le lecteur (Range géré par l’API)', () => {
    expect(videoUrl('a b')).toBe(apiUrl('/analyses/a%20b/video'))
  })
})
