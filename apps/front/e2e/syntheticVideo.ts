/**
 * Vidéo synthétique des tests (T12) : fabriquée au lancement de Playwright, jamais commitée.
 * - points : `fixtures/syntheticLandmarks.ts` ;
 * - vidéo : WebM VP8 écrite par OpenCV (`apps/api/tests/synthetic_video.py`), à la cadence du
 *   fichier de la fixture (29,947 i/s), avec le numéro de chaque image en code-barres ;
 * - les deux dans `e2e/.cache/` (ignoré par git, Docker et Prettier), refaits seulement si les
 *   points ou le générateur changent.
 */
import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { doneAnalysis } from './fixtures/reference-01'
import { syntheticLandmarks } from './fixtures/syntheticLandmarks'

const here = (path: string) => fileURLToPath(new URL(path, import.meta.url))

export const CACHE_DIR = here('./.cache/')
export const VIDEO_PATH = here('./.cache/synthetic.webm')
const POINTS_PATH = here('./.cache/synthetic-landmarks.json')
const STAMP_PATH = here('./.cache/synthetic.sha256')
const API_DIR = here('../../api/')
const GENERATOR = here('../../api/tests/synthetic_video.py')

/** Géométrie du code-barres, recopiée de `synthetic_video.py` (image de 480 × 270). */
export const BARCODE = {
  width: 480,
  height: 270,
  bits: 11,
  cell: 16,
  x: 8,
  y: 8,
} as const

export const landmarks = syntheticLandmarks()

/** Écrit la vidéo si elle manque ou si ses entrées ont changé. */
export function ensureSyntheticVideo(): void {
  const fps = doneAnalysis.video.fileFps
  if (!fps) throw new Error('fileFps absent de la fixture')
  const json = JSON.stringify(landmarks)
  const stamp = createHash('sha256')
    .update(json)
    .update(readFileSync(GENERATOR))
    .update(String(fps))
    .digest('hex')
  if (
    existsSync(VIDEO_PATH) &&
    existsSync(STAMP_PATH) &&
    readFileSync(STAMP_PATH, 'utf8') === stamp
  )
    return
  mkdirSync(CACHE_DIR, { recursive: true })
  writeFileSync(POINTS_PATH, json)
  // OpenCV vient de l'environnement Python de l'API (`make setup`).
  execFileSync(
    'uv',
    [
      'run',
      '--project',
      API_DIR,
      'python',
      '-I',
      GENERATOR,
      POINTS_PATH,
      VIDEO_PATH,
      '--fps',
      String(fps),
    ],
    { stdio: ['ignore', 'inherit', 'inherit'] },
  )
  writeFileSync(STAMP_PATH, stamp)
}

let video: Buffer | null = null

/** Octets de la vidéo synthétique (lus une fois). */
export function syntheticVideoBytes(): Buffer {
  video ??= readFileSync(VIDEO_PATH)
  return video
}
