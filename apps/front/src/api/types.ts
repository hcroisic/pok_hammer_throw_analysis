/**
 * Types du contrat d'API (cadrage §7.2), tels que `summary.json` et `series.json` les produisent.
 * Unités SI ; une valeur non mesurable vaut `null`, jamais 0.
 */

export type AnalysisStatus = 'queued' | 'processing' | 'done' | 'failed'
export type Handedness = 'right' | 'left'

export interface VideoMeta {
  captureFps: number
  fileFps: number | null
  frames: number | null
  durationS: number | null
}

export interface Kpis {
  turns: number
  turnDurationsS: (number | null)[]
  rightFootLeadMs: (number | null)[]
  singleSupportS: (number | null)[]
  doubleSupportS: (number | null)[]
  /** m/s (renommé de `handsSpeedMaxMs` en T11). */
  handsSpeedMaxMps: (number | null)[]
  radiusMeanM: (number | null)[]
  radiusLossMaxCm: (number | null)[]
}

export type LowConfidenceReason =
  'duration' | 'support' | 'lead' | 'speed' | 'radius' | 'anchoring'

export interface TurnDetail {
  index: number
  startLowPointS: number | null
  endLowPointS: number | null
  liftoffS: number | null
  touchdownS: number | null
  missedSupport: boolean
  durationS: number | null
  rightFootLeadMs: number | null
  singleSupportS: number | null
  doubleSupportS: number | null
  /** Absent des analyses antérieures à T11 (ancienne clé `handsSpeedMaxMs`). */
  handsSpeedMaxMps?: number | null
  handsSpeedMaxAtS: number | null
  handsSpeedSource: 'both' | 'left' | 'right' | 'none' | null
  radiusMeanM: number | null
  radiusLossMaxCm: number | null
  radiusLossAtS: number | null
  lowConfidence: boolean
  lowConfidenceReasons: LowConfidenceReason[]
}

export interface Quality {
  reliableRatio: number | null
  interpolatedRatio: number | null
  longestGapMs: number | null
  timingPrecisionMs: number | null
  imprecise: boolean
  confidence: 'high' | 'low'
  /** Contrôle H1 (T07h) : pied levé contre latéralité déclarée. */
  anchoring: {
    expectedLiftedFoot: 'left' | 'right'
    mismatchedTurns: number[]
    globalInversion: boolean
    rotationSenseChecked: boolean
  }
}

export interface Analysis {
  id: string
  status: AnalysisStatus
  progress: number
  video: VideoMeta
  handedness: Handedness
  kpis: Kpis | null
  turns: TurnDetail[]
  quality: Quality | null
  error: string | null
}

export interface SeriesEvent {
  type: 'lowPoint' | 'liftoff' | 'touchdown'
  t: number
  frame: number
  turn?: number
}

export type SeriesKey = 'handsSpeed' | 'radius' | 'rightFootHeight'

export interface Series {
  t: number[]
  handsSpeed: (number | null)[]
  radius: (number | null)[]
  rightFootHeight: (number | null)[]
  events: SeriesEvent[]
  interpolated: Record<SeriesKey, boolean[]>
  reliable: boolean[]
  units: Record<'t' | SeriesKey, string>
}

export interface CreatedAnalysis {
  id: string
  status: AnalysisStatus
}

/** Point image normalisé `[x, y]` (0 à 1), comme dans `landmarks.json`. */
export type ImagePoint = [number, number]

/** `GET /analyses/{id}/landmarks` (T10, squelette de T12) : 33 points MediaPipe par image. */
export interface Landmarks {
  captureFps: number
  imageSize: [number, number]
  /** `null` : point non fiable (R2), jamais dessiné. */
  points: (ImagePoint | null)[][]
  /** R1, CA6 : point interpolé, image par image. */
  interpolated: boolean[][]
}
