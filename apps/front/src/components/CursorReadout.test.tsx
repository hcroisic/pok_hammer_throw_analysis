import { describe, expect, it } from 'vitest'
import { series } from '../test/fixtures'
import { renderHtml, textOf } from '../test/render'
import { CursorReadout } from './CursorReadout'

describe('CursorReadout : une lecture pour les trois courbes', () => {
  it('donne l’instant et les trois valeurs avec leur unité', () => {
    const text = textOf(
      renderHtml(<CursorReadout series={series()} index={4} />),
    )

    expect(text).toContain('0,400 s')
    expect(text).toContain('4,00 m/s')
    expect(text).toContain('0,440 m')
    expect(text).toContain('0,20 tibia')
  })

  it('une valeur absente reste un tiret et une valeur interpolée est signalée (R1, R2)', () => {
    const s = series()
    s.radius[2] = null
    s.interpolated.rightFootHeight[2] = true

    const text = textOf(renderHtml(<CursorReadout series={s} index={2} />))

    expect(text).toContain('Vitesse des mains — ')
    expect(text).toContain('Rayon —')
    expect(text).toContain('0,30 tibia (interpolé)')
  })

  it('sans curseur : une consigne, au doigt comme à la souris (M6)', () => {
    expect(
      textOf(renderHtml(<CursorReadout series={series()} index={null} />)),
    ).toBe(
      'Touchez ou survolez une courbe pour choisir un instant ; flèches du clavier : image par image.',
    )
  })

  it('avec la vidéo, la consigne commence par elle (T12)', () => {
    expect(
      textOf(
        renderHtml(<CursorReadout series={series()} index={null} withVideo />),
      ),
    ).toBe(
      'Lisez la vidéo, touchez ou survolez une courbe pour choisir un instant ; flèches du clavier : image par image.',
    )
  })
})
