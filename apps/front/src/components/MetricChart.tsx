/**
 * Une mesure en fonction du temps (SVG écrit à la main, cadrage §7.4). Les trois courbes de la
 * page partagent l'axe des temps et le curseur (`cursorIndex`, état de la page).
 *
 * - une valeur absente coupe la courbe (R2, CA5) ; les images interpolées sont hachurées (R1) ;
 * - bandes de tour, points bas en pointillés, levers et poses du pied droit en marqueurs ;
 * - une seule série par courbe : pas de légende de série, le titre porte l'unité (R5).
 *
 * Relecture T11 : la viewBox suit la largeur affichée (1 unité = 1 px), pour que le texte garde
 * 12 px sur téléphone (H2) ; une zone interpolée fait au moins 6 px de large, pour ne pas être
 * prise pour un point bas (M1).
 */
import { Box, HStack, Text } from '@chakra-ui/react'
import {
  useId,
  useLayoutEffect,
  useState,
  type KeyboardEvent,
  type PointerEvent,
} from 'react'
import {
  extentWithin,
  linearScale,
  maskRuns,
  nearestIndex,
  niceTicks,
  pathSegments,
  windowRange,
  xTickCount,
  type TurnBand,
} from '../lib/chart'

export interface ChartMarker {
  t: number
  kind: 'liftoff' | 'touchdown'
}

export interface MetricChartProps {
  title: string
  unit: string
  t: number[]
  values: (number | null)[]
  interpolated: boolean[]
  domainT: [number, number]
  bands: TurnBand[]
  lowPoints: number[]
  markers: ChartMarker[]
  cursorIndex: number | null
  onCursor: (index: number | null) => void
  selectedTurn: number | null
  format: (value: number) => string
}

/** Largeur avant la première mesure (rendu serveur des tests Vitest). */
const FALLBACK_WIDTH = 800
/**
 * Hauteur : celle de T11 (150 pour 800 de large) tant qu'elle dépasse 150 px. Sur bureau, la
 * courbe garde sa hauteur d'avant T11c ; sur téléphone, elle ne descend pas sous 150 px.
 */
const MIN_HEIGHT = 150
const HEIGHT_PER_WIDTH = 150 / 800
const MARGIN = { top: 10, right: 12, bottom: 22, left: 52 }
/** Largeur minimale d'une zone hachurée : une image isolée à 240 i/s ne fait que 1 à 3 px. */
const HATCH_MIN_WIDTH = 6

/**
 * Largeur affichée d'un élément, suivie par `ResizeObserver` (sans dépendance). Mesurée avant que
 * le navigateur peigne (`useLayoutEffect`) ; `FALLBACK_WIDTH` tant qu'elle ne l'est pas. La ref de
 * rappel suit le nœud, même s'il n'apparaît qu'après coup (courbe d'abord sans données).
 */
function useWidth() {
  const [node, setNode] = useState<HTMLDivElement | null>(null)
  const [width, setWidth] = useState(FALLBACK_WIDTH)
  useLayoutEffect(() => {
    if (!node) return
    const measure = () => {
      const measured = node.getBoundingClientRect().width
      if (measured > 0) setWidth(measured)
    }
    measure()
    if (typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(measure)
    observer.observe(node)
    return () => observer.disconnect()
  }, [node])
  return [setNode, width] as const
}

/** Motif de hachures à 45° (R1), le même dans la courbe et dans la case de légende. */
function HatchPattern({ id }: { id: string }) {
  return (
    <pattern
      id={id}
      width="6"
      height="6"
      patternUnits="userSpaceOnUse"
      patternTransform="rotate(45)"
    >
      <line x1="0" y1="0" x2="0" y2="6" className="viz-hatch-line" />
    </pattern>
  )
}

function LegendSwatch({
  kind,
  hatchId = '',
}: {
  kind: 'line' | 'hatch' | 'dash' | 'liftoff' | 'touchdown'
  hatchId?: string
}) {
  return (
    <svg width="18" height="10" aria-hidden="true">
      {kind === 'line' && (
        <line x1="0" y1="5" x2="18" y2="5" className="viz-series-line" />
      )}
      {kind === 'hatch' && (
        <>
          <defs>
            <HatchPattern id={hatchId} />
          </defs>
          <rect width="18" height="10" fill={`url(#${hatchId})`} />
        </>
      )}
      {kind === 'dash' && (
        <line x1="0" y1="5" x2="18" y2="5" className="viz-low-point" />
      )}
      {kind === 'liftoff' && <path d="M9,1L14,9L4,9Z" className="viz-marker" />}
      {kind === 'touchdown' && (
        <circle cx="9" cy="5" r="4" className="viz-marker" />
      )}
    </svg>
  )
}

export function MetricChart({
  title,
  unit,
  t,
  values,
  interpolated,
  domainT,
  bands,
  lowPoints,
  markers,
  cursorIndex,
  onCursor,
  selectedTurn,
  format,
}: MetricChartProps) {
  const hatchId = `hatch-${useId().replace(/:/g, '')}`
  const [measureRef, width] = useWidth()
  // Échelle y sur les seules images affichées : un pic hors fenêtre n'écrase pas les tours.
  const range = extentWithin(t, values, domainT)
  const heading = `${title} (${unit})`

  if (range === null || t.length === 0) {
    return (
      <Box>
        <Text fontWeight="semibold">{heading}</Text>
        <Text color="fg.muted">Aucune valeur mesurable sur cette vidéo.</Text>
      </Box>
    )
  }

  const pad = (range[1] - range[0]) * 0.08 || Math.abs(range[0]) * 0.1 || 1
  const domainY: [number, number] = [range[0] - pad, range[1] + pad]
  const height = Math.max(MIN_HEIGHT, Math.round(width * HEIGHT_PER_WIDTH))
  const plotW = Math.max(1, width - MARGIN.left - MARGIN.right)
  const plotH = height - MARGIN.top - MARGIN.bottom
  const x = linearScale(domainT, [MARGIN.left, MARGIN.left + plotW])
  const y = linearScale(domainY, [MARGIN.top + plotH, MARGIN.top])
  const frame = t.length > 1 ? (t[t.length - 1] - t[0]) / (t.length - 1) : 0
  const runs = maskRuns(t, interpolated)
  const segments = pathSegments(t, values, x, y)
  const xTicks = niceTicks(domainT, xTickCount(plotW))
  const yTicks = niceTicks(domainY, 3)
  const cursor =
    cursorIndex !== null && cursorIndex >= 0 && cursorIndex < t.length
      ? cursorIndex
      : null
  const cursorValue = cursor === null ? null : values[cursor]
  // Le curseur reste dans la fenêtre affichée (souris et clavier).
  const [first, last] = windowRange(t, domainT)
  const clampIndex = (index: number) => Math.min(last, Math.max(first, index))
  const valueText =
    cursor === null
      ? 'Aucun instant choisi : flèches gauche et droite pour parcourir le temps'
      : `${t[cursor].toFixed(3).replace('.', ',')} s : ${
          cursorValue === null ? '—' : `${format(cursorValue)} ${unit}`
        }`

  const timeAt = (event: PointerEvent<SVGSVGElement>) => {
    const box = event.currentTarget.getBoundingClientRect()
    const viewX = ((event.clientX - box.left) / box.width) * width
    return (
      domainT[0] + ((viewX - MARGIN.left) / plotW) * (domainT[1] - domainT[0])
    )
  }

  const onKeyDown = (event: KeyboardEvent<SVGSVGElement>) => {
    const step = event.shiftKey ? 10 : 1
    const from = cursor === null ? first : clampIndex(cursor)
    if (event.key === 'ArrowRight') onCursor(clampIndex(from + step))
    else if (event.key === 'ArrowLeft') onCursor(clampIndex(from - step))
    else if (event.key === 'Escape') onCursor(null)
    else return
    event.preventDefault()
  }

  return (
    <Box className="viz-root" ref={measureRef}>
      <HStack justify="space-between" wrap="wrap" gap="3">
        <Text fontWeight="semibold">{heading}</Text>
        <HStack gap="3" fontSize="xs" color="fg.muted" wrap="wrap">
          <HStack gap="1">
            <LegendSwatch kind="dash" /> point bas
          </HStack>
          {runs.length > 0 && (
            <HStack gap="1">
              <LegendSwatch kind="hatch" hatchId={`${hatchId}-legend`} />{' '}
              interpolé
            </HStack>
          )}
          {markers.some((m) => m.kind === 'liftoff') && (
            <HStack gap="1">
              <LegendSwatch kind="liftoff" /> lever du pied droit
            </HStack>
          )}
          {markers.some((m) => m.kind === 'touchdown') && (
            <HStack gap="1">
              <LegendSwatch kind="touchdown" /> pose du pied droit
            </HStack>
          )}
        </HStack>
      </HStack>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        width="100%"
        role="slider"
        aria-label={`${heading} en fonction du temps. Valeurs par tour dans le tableau.`}
        aria-valuemin={0}
        aria-valuemax={t.length - 1}
        aria-valuenow={cursor ?? first}
        aria-valuetext={valueText}
        tabIndex={0}
        className="viz-chart"
        onPointerMove={(event) =>
          onCursor(clampIndex(nearestIndex(t, timeAt(event))))
        }
        onPointerLeave={() => onCursor(null)}
        onKeyDown={onKeyDown}
      >
        <defs>
          <HatchPattern id={hatchId} />
          <clipPath id={`${hatchId}-clip`}>
            <rect x={MARGIN.left} y={MARGIN.top} width={plotW} height={plotH} />
          </clipPath>
        </defs>
        {/* Tout ce qui suit le temps est découpé à la zone de tracé (fenêtre centrée sur les tours). */}
        <g clipPath={`url(#${hatchId}-clip)`}>
          {bands.map((band) => (
            <rect
              key={band.index}
              data-role="turn-band"
              x={x(band.start)}
              y={MARGIN.top}
              width={Math.max(0, x(band.end) - x(band.start))}
              height={plotH}
              className={
                band.index === selectedTurn
                  ? 'viz-band viz-band-selected'
                  : band.index % 2
                    ? 'viz-band'
                    : 'viz-band viz-band-alt'
              }
            />
          ))}
        </g>

        {yTicks.map((tick) => (
          <g key={`y${tick}`}>
            <line
              x1={MARGIN.left}
              x2={MARGIN.left + plotW}
              y1={y(tick)}
              y2={y(tick)}
              className="viz-grid"
            />
            <text
              x={MARGIN.left - 6}
              y={y(tick) + 4}
              textAnchor="end"
              className="viz-axis-label"
            >
              {format(tick)}
            </text>
          </g>
        ))}
        {xTicks.map((tick) => (
          <text
            key={`x${tick}`}
            x={x(tick)}
            y={height - 6}
            textAnchor="middle"
            className="viz-axis-label"
          >
            {`${tick.toString().replace('.', ',')} s`}
          </text>
        ))}

        <g clipPath={`url(#${hatchId}-clip)`}>
          {runs.map(([start, end]) => {
            const left = x(start - frame / 2)
            const right = x(end + frame / 2)
            // Élargie et centrée : des hachures, et non un trait pris pour un point bas (M1).
            const zoneWidth = Math.max(HATCH_MIN_WIDTH, right - left)
            return (
              <rect
                key={`i${start}`}
                data-role="interpolated"
                x={(left + right - zoneWidth) / 2}
                y={MARGIN.top}
                width={zoneWidth}
                height={plotH}
                fill={`url(#${hatchId})`}
              />
            )
          })}

          {/* Libellés de tour sur les hachures (jamais barrés), mais sous la courbe : leur liseré n'y
              fait pas de faux trou (R2). */}
          {bands.map((band) => (
            <text
              key={`label${band.index}`}
              x={x(band.start) + 4}
              y={MARGIN.top + 12}
              className="viz-band-label"
            >
              T{band.index}
            </text>
          ))}

          {lowPoints.map((time) => (
            <line
              key={`lp${time}`}
              data-role="low-point"
              x1={x(time)}
              x2={x(time)}
              y1={MARGIN.top}
              y2={MARGIN.top + plotH}
              className="viz-low-point"
            />
          ))}

          {segments.map((d) => (
            <path
              key={d}
              data-role="series"
              d={d}
              className="viz-series-line"
            />
          ))}

          {markers.map((marker) => {
            const value = values[nearestIndex(t, marker.t)]
            const cx = x(marker.t)
            const cy = value === null ? MARGIN.top + plotH - 6 : y(value)
            return marker.kind === 'liftoff' ? (
              <path
                key={`m${marker.kind}${marker.t}`}
                data-role="marker-liftoff"
                d={`M${cx},${cy - 6}L${cx + 5},${cy + 4}L${cx - 5},${cy + 4}Z`}
                className="viz-marker"
              />
            ) : (
              <circle
                key={`m${marker.kind}${marker.t}`}
                data-role="marker-touchdown"
                cx={cx}
                cy={cy}
                r="4.5"
                className="viz-marker"
              />
            )
          })}

          {cursor !== null && (
            <g data-role="cursor">
              <line
                x1={x(t[cursor])}
                x2={x(t[cursor])}
                y1={MARGIN.top}
                y2={MARGIN.top + plotH}
                className="viz-cursor"
              />
              {cursorValue !== null && (
                <circle
                  cx={x(t[cursor])}
                  cy={y(cursorValue)}
                  r="4"
                  className="viz-cursor-dot"
                />
              )}
            </g>
          )}
        </g>
      </svg>
    </Box>
  )
}
