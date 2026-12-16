import { describe, expect, it } from 'vitest'
import { system } from './theme'

/** Valeur claire d'un jeton sémantique (`{colors.red.700}` → `#991919`). */
function lightHex(name: string): string {
  const conditions = system.tokens.getByName(name)?.extensions.conditions
  const reference = String(conditions?._light ?? '')
  return String(system.token(reference.replace(/^\{|\}$/g, '')))
}

/** Luminance relative WCAG 2 d'une couleur `#rrggbb`. */
function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (hi + 0.05) / (lo + 0.05)
}

describe('thème de l’application (relecture T11, M2)', () => {
  it('le texte d’erreur des champs (fg.error) atteint 4,5:1 sur le fond clair', () => {
    const fg = lightHex('colors.fg.error')
    const bg = lightHex('colors.bg')

    expect(fg).toMatch(/^#[0-9a-f]{6}$/i)
    expect(bg).toMatch(/^#[0-9a-f]{6}$/i)
    expect(contrast(fg, bg)).toBeGreaterThanOrEqual(4.5)
  })
})
