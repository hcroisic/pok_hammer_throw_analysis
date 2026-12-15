/**
 * Affichage des valeurs : unités toujours écrites (R5), virgule décimale, et un tiret pour une
 * valeur absente (`null`, `undefined` ou NaN), jamais 0. Le code garde les unités SI ; les ms et
 * les cm n'apparaissent qu'ici.
 */
import type { AnalysisStatus, LowConfidenceReason } from '../api/types'

export const MISSING = '—'

type MaybeNumber = number | null | undefined

function isMissing(value: MaybeNumber): value is null | undefined {
  return value === null || value === undefined || Number.isNaN(value)
}

function decimal(value: number, digits: number): string {
  return value.toFixed(digits).replace('.', ',')
}

function withUnit(digits: number, unit: string) {
  return (value: MaybeNumber): string =>
    isMissing(value) ? MISSING : `${decimal(value, digits)} ${unit}`
}

/** Affiche une durée en millisecondes ; une valeur manquante devient un tiret. */
export function formatMs(ms: MaybeNumber): string {
  return isMissing(ms) ? MISSING : `${Math.round(ms)} ms`
}

export const formatSeconds = withUnit(3, 's')
export const formatSpeed = withUnit(2, 'm/s')
export const formatMeters = withUnit(3, 'm')
export const formatCm = withUnit(1, 'cm')

export function formatPercent(ratio: MaybeNumber): string {
  return isMissing(ratio) ? MISSING : `${Math.round(ratio * 100)} %`
}

/** Avance du pied droit avec sa précision d'une image ; « imprécis » sous 120 images/s (R9). */
export function formatLead(
  leadMs: MaybeNumber,
  precisionMs: MaybeNumber,
  imprecise: boolean,
): string {
  if (isMissing(leadMs)) return MISSING
  const precision = isMissing(precisionMs)
    ? ''
    : ` ± ${Math.round(precisionMs)} ms`
  return `${Math.round(leadMs)} ms${precision}${imprecise ? ' (imprécis)' : ''}`
}

const STATUS_LABELS: Record<AnalysisStatus, string> = {
  queued: 'En file',
  processing: 'En cours',
  done: 'Terminée',
  failed: 'Échec',
}

export function statusLabel(status: AnalysisStatus, progress: number): string {
  if (status === 'processing')
    return `En cours (${Math.round(progress * 100)} %)`
  return STATUS_LABELS[status]
}

const REASON_TEXT: Record<LowConfidenceReason, string> = {
  duration: 'durée : point bas peu fiable',
  support: 'appui : lever ou pose peu fiable',
  lead: 'avance du pied : instant peu fiable',
  speed: 'vitesse : moins de 80 % d’images fiables',
  radius: 'rayon : moins de 80 % d’images fiables',
  anchoring: 'le pied levé ne correspond pas à la latéralité déclarée',
}

/** Motifs de « faible confiance » (R3) en clair. */
export function lowConfidenceText(reasons: LowConfidenceReason[]): string {
  return reasons.map((reason) => REASON_TEXT[reason]).join(' ; ')
}
