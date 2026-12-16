import { describe, expect, it } from 'vitest'
import { series } from '../test/fixtures'
import { renderHtml, textOf } from '../test/render'
import { MetricChart } from './MetricChart'

const noop = () => {}

function render(overrides: Partial<Parameters<typeof MetricChart>[0]> = {}) {
  const s = series()
  return renderHtml(
    <MetricChart
      title="Vitesse des mains"
      unit="m/s"
      t={s.t}
      values={s.handsSpeed}
      interpolated={s.interpolated.handsSpeed}
      domainT={[0, 0.6]}
      bands={[{ index: 1, start: 0.1, end: 0.5 }]}
      lowPoints={[0.1, 0.5]}
      markers={[]}
      cursorIndex={null}
      onCursor={noop}
      selectedTurn={null}
      format={(v) => `${v}`}
      {...overrides}
    />,
  )
}

describe('MetricChart (R1, R2, R5)', () => {
  it('titre avec unité et une courbe coupée sur les valeurs absentes', () => {
    const html = render()

    expect(textOf(html)).toContain('Vitesse des mains (m/s)')
    expect(html.match(/data-role="series"/g)).toHaveLength(2)
  })

  it('hachure les images interpolées et le dit dans la légende', () => {
    const html = render()

    expect(html.match(/data-role="interpolated"/g)).toHaveLength(1)
    expect(textOf(html)).toContain('interpolé')
  })

  it('une image interpolée isolée reste une zone hachurée d’au moins 6 px (relecture T11, M1)', () => {
    // 1 s à 240 i/s : une image ne fait que 3 unités de large.
    const t = Array.from({ length: 241 }, (_, i) => i / 240)
    const html = render({
      t,
      values: t.map(() => 1),
      interpolated: t.map((_, i) => i === 120),
      domainT: [0, 1],
      bands: [],
      lowPoints: [],
    })
    const zone = html.match(/<rect data-role="interpolated"[^>]*>/)?.[0] ?? ''

    const x = Number(zone.match(/ x="([\d.]+)"/)?.[1])
    const width = Number(zone.match(/ width="([\d.]+)"/)?.[1])

    expect(width).toBeGreaterThanOrEqual(6)
    // Centrée sur l'image : x(0,5 s) = 52 + 0,5 × 736 = 420 à la largeur de repli (800).
    expect(x + width / 2).toBeCloseTo(420, 1)
  })

  it('les libellés de tour passent au-dessus des hachures (relecture ui-reviewer T11c)', () => {
    const html = render()

    expect(html.indexOf('class="viz-band-label"')).toBeGreaterThan(
      html.lastIndexOf('data-role="interpolated"'),
    )
    // … mais sous la courbe : leur liseré ne doit pas y faire un faux trou (R2).
    expect(html.lastIndexOf('class="viz-band-label"')).toBeLessThan(
      html.indexOf('data-role="series"'),
    )
  })

  it('la case de légende « interpolé » porte les mêmes hachures que la zone (M1)', () => {
    const legends =
      render().match(/<svg[^>]*aria-hidden="true"[^>]*>[\s\S]*?<\/svg>/g) ?? []

    expect(legends.some((svg) => /fill="url\(#[^)]+\)"/.test(svg))).toBe(true)
  })

  it('pas de légende « interpolé » sans image interpolée', () => {
    expect(
      textOf(
        render({
          interpolated: [false, false, false, false, false, false, false],
        }),
      ),
    ).not.toContain('interpolé')
  })

  it('trace les points bas et les bandes de tour', () => {
    const html = render()

    expect(html.match(/data-role="low-point"/g)).toHaveLength(2)
    expect(html.match(/data-role="turn-band"/g)).toHaveLength(1)
  })

  it('montre les levers et poses du pied droit quand on les lui donne', () => {
    const html = render({
      markers: [
        { t: 0.2, kind: 'liftoff' },
        { t: 0.4, kind: 'touchdown' },
      ],
    })

    expect(html.match(/data-role="marker-liftoff"/g)).toHaveLength(1)
    expect(html.match(/data-role="marker-touchdown"/g)).toHaveLength(1)
    expect(textOf(html)).toContain('lever')
    expect(textOf(html)).toContain('pose')
  })

  it('le curseur partagé est dessiné à l’image courante', () => {
    expect(render({ cursorIndex: 4 })).toContain('data-role="cursor"')
    expect(render({ cursorIndex: null })).not.toContain('data-role="cursor"')
  })

  it('aucune donnée : un message, pas de courbe vide', () => {
    const html = render({ values: [null, null, null, null, null, null, null] })

    expect(textOf(html)).toContain('Aucune valeur mesurable')
    expect(html).not.toContain('data-role="series"')
  })

  it('curseur pilotable au clavier, annoncé comme un curseur de temps (B1)', () => {
    const s = series()
    const html = render({ cursorIndex: 4 })

    expect(html).toContain('role="slider"')
    expect(html).not.toContain('role="img"')
    expect(html).toContain('aria-valuemin="0"')
    expect(html).toContain(`aria-valuemax="${s.t.length - 1}"`)
    expect(html).toContain('aria-valuenow="4"')
    expect(html).toMatch(/aria-valuetext="[\d,]+ s : [^"]+ m\/s"/)
  })

  it('l’échelle y ignore les valeurs hors de la fenêtre (B3)', () => {
    const s = series()
    const values = s.handsSpeed.map((v, i) => (i === 0 ? 1000 : v))
    const html = render({ values, domainT: [s.t[2], s.t[s.t.length - 1]] })

    expect(html).not.toContain('>1000<')
  })
})
