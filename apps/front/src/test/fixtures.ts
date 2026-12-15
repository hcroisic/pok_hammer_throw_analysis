/** Données d'exemple au format réel de `summary.json` et `series.json` (essai T10, `reference-01`). */
import type { Analysis, Series, TurnDetail } from '../api/types'

export function turn(
  index: number,
  overrides: Partial<TurnDetail> = {},
): TurnDetail {
  return {
    index,
    startLowPointS: 4.0917,
    endLowPointS: 5.0625,
    liftoffS: 4.4875,
    touchdownS: 4.8417,
    missedSupport: false,
    durationS: 0.971,
    rightFootLeadMs: 220.8,
    singleSupportS: 0.354,
    doubleSupportS: 0.492,
    handsSpeedMaxMps: 6.21,
    handsSpeedMaxAtS: 4.5458,
    handsSpeedSource: 'right',
    radiusMeanM: 0.445,
    radiusLossMaxCm: 0.6,
    radiusLossAtS: 4.2417,
    lowConfidence: true,
    lowConfidenceReasons: ['speed', 'radius'],
    ...overrides,
  }
}

export function analysis(overrides: Partial<Analysis> = {}): Analysis {
  return {
    id: '01a27bc2-1dd4-7222-a60e-2a5db98fef4c',
    status: 'done',
    progress: 1,
    video: { captureFps: 240, fileFps: 30, frames: 1661, durationS: 6.921 },
    handedness: 'right',
    kpis: null,
    turns: [turn(1), turn(2, { startLowPointS: 5.0625, endLowPointS: 5.8875 })],
    quality: {
      reliableRatio: 0.159,
      interpolatedRatio: 0.108,
      longestGapMs: 737.5,
      timingPrecisionMs: 4.17,
      imprecise: false,
      confidence: 'low',
      anchoring: {
        expectedLiftedFoot: 'right',
        mismatchedTurns: [],
        globalInversion: false,
        rotationSenseChecked: false,
      },
    },
    error: null,
    ...overrides,
  }
}

export function series(): Series {
  const t = [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6]
  return {
    t,
    handsSpeed: [1, 2, null, null, 4, 5, 6],
    radius: [0.4, 0.41, 0.42, 0.43, 0.44, 0.45, 0.46],
    rightFootHeight: [0, 0, 0.3, 0.5, 0.2, 0, 0],
    events: [
      { type: 'lowPoint', t: 0.1, frame: 1 },
      { type: 'liftoff', t: 0.2, frame: 2, turn: 1 },
      { type: 'touchdown', t: 0.4, frame: 4, turn: 1 },
      { type: 'lowPoint', t: 0.5, frame: 5 },
    ],
    interpolated: {
      handsSpeed: [false, false, true, true, false, false, false],
      radius: [false, false, false, false, false, false, false],
      rightFootHeight: [false, false, false, false, false, false, false],
    },
    reliable: [true, true, false, false, true, true, true],
    units: { t: 's', handsSpeed: 'm/s', radius: 'm', rightFootHeight: 'tibia' },
  }
}
