import { describe, expect, it } from 'vitest'
import type { Landmarks } from '../api/types'
import { series } from '../test/fixtures'
import { renderHtml, textOf } from '../test/render'
import { SkeletonSvg, VideoOverlay } from './VideoOverlay'

function landmarks(): Landmarks {
  const frame = Array.from({ length: 33 }, (_, k): [number, number] => [
    k / 100,
    0.5,
  ])
  const interp = Array.from({ length: 33 }, (_, k) => k === 15)
  const withGap = frame.map((p, k) => (k === 16 ? null : p))
  return {
    captureFps: 240,
    imageSize: [1920, 1080],
    points: [frame, withGap],
    interpolated: [interp, interp],
  }
}

describe('SkeletonSvg : squelette superposé à la vidéo (CA6)', () => {
  it('même cadre que la vidéo : viewBox de la taille de l’image, « meet » comme `contain`', () => {
    const html = renderHtml(<SkeletonSvg landmarks={landmarks()} frame={0} />)

    expect(html).toContain('viewBox="0 0 1920 1080"')
    expect(html).toContain('preserveAspectRatio="xMidYMid meet"')
    expect(html).toContain('data-frame="0"')
  })

  it('interpolé : segment en tirets et point creux, classes à part (R1)', () => {
    const html = renderHtml(<SkeletonSvg landmarks={landmarks()} frame={0} />)

    expect(html).toMatch(
      /data-key="13-15"[^>]*class="overlay-segment overlay-interpolated"/,
    )
    expect(html).toMatch(/data-key="11-13"[^>]*class="overlay-segment"/)
    expect(html).toMatch(
      /data-index="15"[^>]*class="overlay-joint overlay-interpolated"/,
    )
  })

  it('pied droit en carrés, point absent ni dessiné ni relié (R2)', () => {
    const html = renderHtml(<SkeletonSvg landmarks={landmarks()} frame={1} />)

    expect(html).toMatch(/<rect[^>]*data-index="28"/)
    expect(html).not.toContain('data-index="16"')
    expect(html).not.toContain('data-key="14-16"')
  })

  it('aucune image affichée : un cadre vide', () => {
    const html = renderHtml(
      <SkeletonSvg landmarks={landmarks()} frame={null} />,
    )

    expect(html).not.toContain('overlay-segment')
  })
})

describe('VideoOverlay : lecteur, légende et commandes', () => {
  const props = {
    src: 'http://api/analyses/x/video',
    landmarks: landmarks(),
    fileFps: 30,
    events: series().events,
    startFrame: 0,
    seekRequest: null,
    onFrame: () => {},
    onPlayingChange: () => {},
  }

  it('lecteur en ligne (iPhone : pas de plein écran forcé), avec les contrôles', () => {
    const html = renderHtml(<VideoOverlay {...props} />)

    expect(html).toContain('src="http://api/analyses/x/video"')
    expect(html).toMatch(/playsinline=/i)
    expect(html).toContain('controls')
  })

  it('légende : mesuré, interpolé (estimé), pied droit, point non fiable', () => {
    const text = textOf(renderHtml(<VideoOverlay {...props} />))

    expect(text).toContain('mesuré')
    expect(text).toContain('interpolé (estimé)')
    expect(text).toContain('pied droit')
    expect(text).toContain('segment absent : point non fiable')
  })

  it('pas à pas au doigt : image et événement, dans les deux sens', () => {
    const text = textOf(renderHtml(<VideoOverlay {...props} />))

    const html = renderHtml(<VideoOverlay {...props} />)
    for (const name of [
      'Image précédente',
      'Image suivante',
      'Événement précédent',
      'Événement suivant',
    ])
      expect(html).toContain(`aria-label="${name}"`)
    expect(text).toContain('Image')
    expect(text).toContain('Événement')
  })

  it('sans cadence du fichier : vidéo sans squelette, et on le dit', () => {
    const text = textOf(renderHtml(<VideoOverlay {...props} fileFps={null} />))

    expect(text).toContain('Squelette indisponible')
  })
})
