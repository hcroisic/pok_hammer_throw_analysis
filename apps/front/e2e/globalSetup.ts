/** Avant tout test Playwright : la vidéo synthétique existe (T12, `syntheticVideo.ts`). */
import { ensureSyntheticVideo } from './syntheticVideo'

export default function globalSetup(): void {
  ensureSyntheticVideo()
}
