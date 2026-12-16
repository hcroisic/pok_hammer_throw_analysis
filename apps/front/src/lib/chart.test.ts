import { describe, expect, it } from 'vitest'
import {
  extent,
  linearScale,
  maskRuns,
  extentWithin,
  focusDomain,
  nearestIndex,
  niceTicks,
  pathSegments,
  turnBands,
  windowRange,
  xTickCount,
} from './chart'

describe('xTickCount (relecture T11, H2)', () => {
  it('environ une graduation du temps pour 80 px de tracé, entre 2 et 8', () => {
    expect(xTickCount(294)).toBe(3) // téléphone (390 px)
    expect(xTickCount(1024)).toBe(8) // bureau (1280 px) : comme avant T11c
    expect(xTickCount(100)).toBe(2)
    expect(xTickCount(0)).toBe(2)
  })
})

describe('linearScale', () => {
  it('projette le domaine sur la plage, y compris inversée (axe y vers le bas)', () => {
    const y = linearScale([0, 10], [100, 0])
    expect(y(0)).toBe(100)
    expect(y(5)).toBe(50)
    expect(y(10)).toBe(0)
  })

  it('un domaine plat ne divise pas par zéro', () => {
    const x = linearScale([3, 3], [0, 50])
    expect(Number.isFinite(x(3))).toBe(true)
  })
})

describe('extent', () => {
  it('ignore les valeurs absentes', () => {
    expect(extent([null, 2, 5, null, -1])).toEqual([-1, 5])
  })

  it('renvoie null sans aucune valeur', () => {
    expect(extent([null, null])).toBeNull()
  })
})

describe('pathSegments (R2, CA5)', () => {
  const x = (v: number) => v * 10
  const y = (v: number) => 100 - v

  it('coupe la courbe sur chaque valeur absente, sans rien inventer', () => {
    const t = [0, 1, 2, 3, 4, 5]
    const values = [1, 2, null, 4, 5, null]
    expect(pathSegments(t, values, x, y)).toEqual([
      'M0,99L10,98',
      'M30,96L40,95',
    ])
  })

  it('un point isolé reste visible (segment de longueur nulle)', () => {
    expect(pathSegments([0, 1, 2], [null, 7, null], x, y)).toEqual([
      'M10,93L10,93',
    ])
  })

  it('aucune valeur : aucun tracé', () => {
    expect(pathSegments([0, 1], [null, null], x, y)).toEqual([])
  })
})

describe('maskRuns (R1)', () => {
  it('regroupe les images interpolées consécutives en zones [début, fin] (temps)', () => {
    const t = [0, 0.1, 0.2, 0.3, 0.4, 0.5]
    expect(maskRuns(t, [false, true, true, false, true, true])).toEqual([
      [0.1, 0.2],
      [0.4, 0.5],
    ])
  })

  it('aucune image interpolée : aucune zone', () => {
    expect(maskRuns([0, 1], [false, false])).toEqual([])
  })
})

describe('turnBands', () => {
  it('une bande par tour fermé, de point bas à point bas', () => {
    const bands = turnBands([
      { index: 1, startLowPointS: 4.09, endLowPointS: 5.06 },
      { index: 2, startLowPointS: 5.06, endLowPointS: 5.89 },
      { index: 3, startLowPointS: null, endLowPointS: null },
    ])
    expect(bands).toEqual([
      { index: 1, start: 4.09, end: 5.06 },
      { index: 2, start: 5.06, end: 5.89 },
    ])
  })
})

describe('nearestIndex', () => {
  const t = [0, 0.5, 1, 1.5, 2]

  it('trouve l’image la plus proche', () => {
    expect(nearestIndex(t, 0.74)).toBe(1)
    expect(nearestIndex(t, 0.76)).toBe(2)
  })

  it('reste dans les bornes', () => {
    expect(nearestIndex(t, -3)).toBe(0)
    expect(nearestIndex(t, 99)).toBe(4)
  })

  it('série vide : -1', () => {
    expect(nearestIndex([], 1)).toBe(-1)
  })
})

describe('niceTicks', () => {
  it('graduations rondes dans le domaine', () => {
    expect(niceTicks([0, 6.9], 6)).toEqual([0, 1, 2, 3, 4, 5, 6])
    expect(niceTicks([0.38, 0.47], 3)).toEqual([0.4, 0.45])
  })

  it('domaine plat : une seule graduation', () => {
    expect(niceTicks([2, 2], 4)).toEqual([2])
  })
})

describe('focusDomain', () => {
  const t = [0, 1, 2, 3, 4, 5, 6, 6.9]
  const bands = [
    { index: 1, start: 4.09, end: 5.06 },
    { index: 2, start: 5.06, end: 5.89 },
  ]

  it('cadre les tours avec une marge, sans sortir de la vidéo', () => {
    expect(focusDomain(t, bands, 0.5)).toEqual([3.59, 6.39])
    expect(focusDomain([4, 5, 5.9], bands, 0.5)).toEqual([4, 5.9])
  })

  it('sans tour fermé : toute la vidéo', () => {
    expect(focusDomain(t, [], 0.5)).toEqual([0, 6.9])
  })
})

describe('fenêtre affichée (relecture T11, M3 et B3)', () => {
  const t = [0, 1, 2, 3, 4, 5]

  it('indices des images visibles dans la fenêtre', () => {
    expect(windowRange(t, [1.5, 4.2])).toEqual([2, 4])
    expect(windowRange(t, [-1, 99])).toEqual([0, 5])
  })

  it('l’échelle y ne regarde que les images visibles', () => {
    expect(extentWithin(t, [100, 1, 2, 3, 4, 50], [1, 4])).toEqual([1, 4])
    expect(
      extentWithin(t, [100, null, null, null, null, 50], [1, 4]),
    ).toBeNull()
  })
})
