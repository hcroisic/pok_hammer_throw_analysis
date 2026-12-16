/**
 * API simulée (T11b) : `page.route` répond à la place de FastAPI, à partir des sorties réelles
 * de `reference-01` (`fixtures/reference-01.ts`). Les corps suivent le contrat (cadrage §7.2) et
 * ceux de `apps/api/src/hammer/api/main.py` (`_pending_body`, messages d'erreur).
 */
import type { Page, Route } from '@playwright/test'
import type {
  Analysis,
  AnalysisStatus,
  Landmarks,
  Series,
} from '../src/api/types'
import { MOCK_API_URL } from './env'
import { doneAnalysis, doneSeries } from './fixtures/reference-01'
import {
  landmarks as syntheticLandmarks,
  syntheticVideoBytes,
} from './syntheticVideo'

export const ANALYSIS_ID = doneAnalysis.id

/** Une réponse de l'API simulée, ou une coupure réseau. */
export type MockReply = { status: number; body: unknown } | 'network-error'

export const ok = (body: unknown): MockReply => ({ status: 200, body })
export const apiError = (status: number, detail: string): MockReply => ({
  status,
  body: { detail },
})

/** Corps de `GET /analyses/{id}` avant `done` (comme `_pending_body` côté API). */
export function pending(
  status: Exclude<AnalysisStatus, 'done'>,
  progress: number,
  error: string | null = null,
): Analysis {
  return {
    ...doneAnalysis,
    status,
    progress,
    kpis: null,
    turns: [],
    quality: null,
    error,
  }
}

export const done: Analysis = doneAnalysis
export const series: Series = doneSeries
/** Squelette synthétique (T12) : aucun athlète réel. */
export const landmarks: Landmarks = syntheticLandmarks

/** Analyse faite avant T11 : la vitesse max porte encore l'ancienne clé `handsSpeedMaxMs`. */
export function legacy(): unknown {
  const rename = <T extends object>(value: T) => {
    const { handsSpeedMaxMps, ...rest } = value as T & {
      handsSpeedMaxMps?: unknown
    }
    return { ...rest, handsSpeedMaxMs: handsSpeedMaxMps }
  }
  return {
    ...doneAnalysis,
    kpis: doneAnalysis.kpis && rename(doneAnalysis.kpis),
    turns: doneAnalysis.turns.map(rename),
  }
}

/** Réponses successives ; la dernière est répétée (le suivi interroge chaque seconde). */
export function sequence(...replies: MockReply[]): () => MockReply {
  let next = 0
  return () => replies[Math.min(next++, replies.length - 1)]
}

/** Vidéo servie par l'API simulée : la vidéo synthétique, ou des octets illisibles. */
export type MockVideo = 'synthetic' | 'unreadable'

export interface MockHandlers {
  create?: () => MockReply
  analysis?: () => MockReply
  series?: () => MockReply
  landmarks?: () => MockReply
  video?: MockVideo
}

/**
 * Vidéo avec `Range`, comme `FileResponse` côté API : le lecteur de Chromium demande
 * `bytes=0-`, puis d'autres plages pour sauter dans la vidéo (T12).
 */
async function fulfilVideo(route: Route, kind: MockVideo): Promise<void> {
  const bytes =
    kind === 'synthetic'
      ? syntheticVideoBytes()
      : Buffer.from('pas une vraie vidéo, illisible')
  const headers = {
    'access-control-allow-origin': '*',
    'accept-ranges': 'bytes',
  }
  const range = /^bytes=(\d+)-(\d*)$/.exec(
    route.request().headers()['range'] ?? '',
  )
  if (!range)
    return route.fulfill({
      status: 200,
      contentType: 'video/webm',
      headers,
      body: bytes,
    })
  const start = Number(range[1])
  const end = range[2]
    ? Math.min(Number(range[2]), bytes.length - 1)
    : bytes.length - 1
  return route.fulfill({
    status: 206,
    contentType: 'video/webm',
    headers: {
      ...headers,
      'content-range': `bytes ${start}-${end}/${bytes.length}`,
    },
    body: bytes.subarray(start, end + 1),
  })
}

async function fulfil(route: Route, reply: MockReply): Promise<void> {
  if (reply === 'network-error') return route.abort('connectionreset')
  return route.fulfill({
    status: reply.status,
    contentType: 'application/json',
    headers: { 'access-control-allow-origin': '*' },
    body: JSON.stringify(reply.body),
  })
}

/**
 * Branche l'API simulée sur la page. Toute autre requête vers l'API échoue (port fermé) : un
 * appel oublié se voit au lieu de passer en silence.
 */
export async function mockApi(
  page: Page,
  handlers: MockHandlers,
): Promise<void> {
  await page.route(`${MOCK_API_URL}/analyses**`, async (route) => {
    const request = route.request()
    const path = new URL(request.url()).pathname
    const missing = apiError(501, `Non simulé : ${request.method()} ${path}`)
    if (request.method() === 'POST' && path === '/analyses')
      return fulfil(route, handlers.create?.() ?? missing)
    if (/^\/analyses\/[^/]+\/series$/.test(path))
      return fulfil(route, handlers.series?.() ?? missing)
    if (/^\/analyses\/[^/]+\/landmarks$/.test(path))
      return fulfil(route, handlers.landmarks?.() ?? missing)
    if (/^\/analyses\/[^/]+\/video$/.test(path) && handlers.video)
      return fulfilVideo(route, handlers.video)
    if (/^\/analyses\/[^/]+$/.test(path))
      return fulfil(route, handlers.analysis?.() ?? missing)
    return fulfil(route, missing) // liste, suppression (T13)… : non simulées
  })
}

/** Une analyse terminée : séries réelles de `reference-01`, squelette et vidéo synthétiques. */
export async function mockDone(
  page: Page,
  video: MockVideo = 'synthetic',
): Promise<void> {
  await mockApi(page, {
    analysis: () => ok(done),
    series: () => ok(series),
    landmarks: () => ok(landmarks),
    video,
  })
}

/** Faux fichier MP4 pour le formulaire : quelques octets, aucune vidéo réelle. */
export const FAKE_VIDEO = {
  name: 'lancer.mp4',
  mimeType: 'video/mp4',
  buffer: Buffer.from('pas une vraie vidéo'),
}
