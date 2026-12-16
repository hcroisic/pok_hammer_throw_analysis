/**
 * Géométrie des courbes (SVG écrit à la main, sans bibliothèque) : fonctions pures, testées.
 * Une valeur absente (`null`) coupe la courbe, rien n'est inventé (R2, CA5) ; les images
 * interpolées deviennent des zones hachurées (R1).
 */

export type Scale = (value: number) => number

export function linearScale(
  domain: [number, number],
  range: [number, number],
): Scale {
  const [d0, d1] = domain
  const [r0, r1] = range
  const span = d1 - d0 || 1
  return (value) => r0 + ((value - d0) / span) * (r1 - r0)
}

export function extent(values: (number | null)[]): [number, number] | null {
  let lo = Infinity
  let hi = -Infinity
  for (const value of values) {
    if (value === null || Number.isNaN(value)) continue
    if (value < lo) lo = value
    if (value > hi) hi = value
  }
  return lo <= hi ? [lo, hi] : null
}

function round(value: number): number {
  return Math.round(value * 10) / 10
}

/** Un chemin SVG par suite de valeurs présentes ; un point isolé reste visible. */
export function pathSegments(
  t: number[],
  values: (number | null)[],
  x: Scale,
  y: Scale,
): string[] {
  const paths: string[] = []
  let current: string[] = []
  const flush = () => {
    if (current.length === 1) current.push(current[0].replace('M', 'L'))
    if (current.length > 0) paths.push(current.join(''))
    current = []
  }
  values.forEach((value, i) => {
    if (value === null || Number.isNaN(value)) {
      flush()
      return
    }
    current.push(
      `${current.length === 0 ? 'M' : 'L'}${round(x(t[i]))},${round(y(value))}`,
    )
  })
  flush()
  return paths
}

/** Zones [début, fin] (en s) des images consécutives marquées. */
export function maskRuns(t: number[], mask: boolean[]): [number, number][] {
  const runs: [number, number][] = []
  let start = -1
  mask.forEach((flag, i) => {
    if (flag && start < 0) start = i
    if (!flag && start >= 0) {
      runs.push([t[start], t[i - 1]])
      start = -1
    }
  })
  if (start >= 0) runs.push([t[start], t[mask.length - 1]])
  return runs
}

export interface TurnBand {
  index: number
  start: number
  end: number
}

/** Une bande par tour fermé (de point bas à point bas) ; un tour ouvert n'en a pas. */
export function turnBands(
  turns: {
    index: number
    startLowPointS: number | null
    endLowPointS: number | null
  }[],
): TurnBand[] {
  return turns.flatMap((turn) =>
    turn.startLowPointS === null || turn.endLowPointS === null
      ? []
      : [
          {
            index: turn.index,
            start: turn.startLowPointS,
            end: turn.endLowPointS,
          },
        ],
  )
}

/** Indice de l'image la plus proche de `time` (`t` croissant) ; -1 si `t` est vide. */
export function nearestIndex(t: number[], time: number): number {
  if (t.length === 0) return -1
  let lo = 0
  let hi = t.length - 1
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1
    if (t[mid] <= time) lo = mid
    else hi = mid
  }
  return Math.abs(t[hi] - time) < Math.abs(t[lo] - time) ? hi : lo
}

/**
 * Nombre d'intervalles à demander à `niceTicks` pour l'axe des temps : environ un pour 80 px de
 * tracé, entre 2 et 8. Sur téléphone, 8 graduations se chevauchaient (relecture T11, H2).
 */
export function xTickCount(plotWidth: number): number {
  return Math.min(8, Math.max(2, Math.floor(plotWidth / 80)))
}

/** Graduations rondes (pas de 1, 2, 5 × 10^k) d'environ `count` intervalles dans `domain`. */
export function niceTicks(domain: [number, number], count: number): number[] {
  const [lo, hi] = domain
  const span = hi - lo
  if (!(span > 0) || count < 1) return [lo]
  const raw = span / count
  const magnitude = 10 ** Math.floor(Math.log10(raw))
  // Tolérance : 0,03 / 0,01 vaut 2,999… en virgule flottante.
  const residual = raw / magnitude + 1e-9
  const step =
    magnitude * (residual < 1.5 ? 1 : residual < 3 ? 2 : residual < 7 ? 5 : 10)
  const ticks: number[] = []
  for (let k = Math.ceil(lo / step); k * step <= hi + step * 1e-9; k += 1) {
    ticks.push(Number((k * step).toFixed(10)))
  }
  return ticks
}

/** Fenêtre de temps centrée sur les tours fermés (± `marginS`), bornée à la vidéo ; toute la
 * vidéo s'il n'y a aucun tour. */
export function focusDomain(
  t: number[],
  bands: TurnBand[],
  marginS: number,
): [number, number] {
  const whole: [number, number] = [t[0] ?? 0, t[t.length - 1] ?? 1]
  if (bands.length === 0) return whole
  const start = Math.min(...bands.map((b) => b.start)) - marginS
  const end = Math.max(...bands.map((b) => b.end)) + marginS
  const clean = (v: number) => Number(v.toFixed(6))
  return [clean(Math.max(whole[0], start)), clean(Math.min(whole[1], end))]
}

/** Indices [premier, dernier] des images dont le temps est dans `domain` (fenêtre affichée). */
export function windowRange(
  t: number[],
  domain: [number, number],
): [number, number] {
  let lo = 0
  while (lo < t.length - 1 && t[lo] < domain[0]) lo += 1
  let hi = t.length - 1
  while (hi > lo && t[hi] > domain[1]) hi -= 1
  return [lo, hi]
}

/** `extent` limité aux images de la fenêtre : un pic hors fenêtre n'écrase pas l'échelle. */
export function extentWithin(
  t: number[],
  values: (number | null)[],
  domain: [number, number],
): [number, number] | null {
  const [lo, hi] = windowRange(t, domain)
  return extent(values.slice(lo, hi + 1))
}
