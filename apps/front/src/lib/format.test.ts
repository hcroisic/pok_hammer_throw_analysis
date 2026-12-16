import { describe, expect, it } from 'vitest'
import type { LowConfidenceReason } from '../api/types'
import {
  formatCm,
  formatLead,
  formatMeters,
  formatMs,
  formatPercent,
  formatSeconds,
  formatSpeed,
  lowConfidenceText,
  statusLabel,
} from './format'

describe('formatMs', () => {
  it('arrondit à la milliseconde', () => {
    expect(formatMs(12.4)).toBe('12 ms')
  })

  it('affiche un tiret quand la valeur manque', () => {
    expect(formatMs(Number.NaN)).toBe('—')
    expect(formatMs(null)).toBe('—')
  })
})

describe('formats avec unité (R5)', () => {
  it('écrit les décimales à la française avec l’unité', () => {
    expect(formatSeconds(0.971)).toBe('0,971 s')
    expect(formatSpeed(6.214)).toBe('6,21 m/s')
    expect(formatMeters(0.4449)).toBe('0,445 m')
    expect(formatCm(5.83)).toBe('5,8 cm')
    expect(formatPercent(0.159)).toBe('16 %')
  })

  it('une valeur absente est un tiret, jamais 0', () => {
    for (const format of [
      formatSeconds,
      formatSpeed,
      formatMeters,
      formatCm,
      formatPercent,
    ]) {
      expect(format(null)).toBe('—')
      expect(format(undefined)).toBe('—')
    }
    expect(formatSpeed(0)).toBe('0,00 m/s')
  })
})

describe('formatLead (R9)', () => {
  it('donne l’avance avec sa précision d’une image', () => {
    expect(formatLead(220.8, 4.17, false)).toBe('221 ms ± 4 ms')
  })

  it('porte « imprécis » sous 120 images/s', () => {
    expect(formatLead(96, 33.33, true)).toBe('96 ms ± 33 ms (imprécis)')
  })

  it('un pied non vu donne un tiret', () => {
    expect(formatLead(null, 4.17, false)).toBe('—')
  })
})

describe('statusLabel (R4)', () => {
  it('nomme chaque statut en clair', () => {
    expect(statusLabel('queued', 0)).toBe('En file')
    expect(statusLabel('processing', 0.05)).toBe('En cours (5 %)')
    expect(statusLabel('done', 1)).toBe('Terminée')
    expect(statusLabel('failed', 0.05)).toBe('Échec')
  })
})

describe('lowConfidenceText (R3)', () => {
  it('traduit les motifs en clair', () => {
    expect(lowConfidenceText(['duration', 'lead'])).toBe(
      'durée : point bas peu fiable ; avance du pied : instant peu fiable',
    )
    expect(lowConfidenceText(['anchoring'])).toBe(
      'le pied levé ne correspond pas à la latéralité déclarée',
    )
    expect(lowConfidenceText([])).toBe('')
  })

  it('regroupe les indicateurs qui ont le même motif (relecture T11c : motifs moins longs)', () => {
    expect(lowConfidenceText(['speed', 'radius'])).toBe(
      'vitesse et rayon : moins de 80 % d’images fiables',
    )
    expect(lowConfidenceText(['duration', 'speed', 'radius'])).toBe(
      'durée : point bas peu fiable ; vitesse et rayon : moins de 80 % d’images fiables',
    )
  })

  it('un motif inconnu (pipeline plus récent que le front) ne fait pas tomber la page', () => {
    const unknown = 'nouveau' as LowConfidenceReason

    expect(lowConfidenceText(['speed', unknown])).toBe(
      'vitesse : moins de 80 % d’images fiables ; nouveau : peu fiable',
    )
  })
})
