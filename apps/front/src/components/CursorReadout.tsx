/**
 * Lecture du curseur partagé : l'instant et les trois valeurs à cette image, avec leur unité
 * (R5). Une valeur absente reste un tiret (R2) ; une valeur interpolée est signalée (R1).
 */
import { HStack, Text } from '@chakra-ui/react'
import type { Series, SeriesKey } from '../api/types'
import {
  MISSING,
  formatMeters,
  formatSeconds,
  formatSpeed,
} from '../lib/format'

const ROWS: { key: SeriesKey; label: string; format: (v: number) => string }[] =
  [
    { key: 'handsSpeed', label: 'Vitesse des mains', format: formatSpeed },
    { key: 'radius', label: 'Rayon', format: formatMeters },
    {
      key: 'rightFootHeight',
      label: 'Hauteur du pied droit',
      format: (v) => `${v.toFixed(2).replace('.', ',')} tibia`,
    },
  ]

export function CursorReadout({
  series,
  index,
  withVideo = false,
}: {
  series: Series
  index: number | null
  /** La vidéo est là : elle aussi fixe l'instant (T12). */
  withVideo?: boolean
}) {
  if (index === null || index < 0 || index >= series.t.length) {
    return (
      <Text fontSize="sm" color="fg.muted">
        {withVideo
          ? 'Lisez la vidéo, touchez ou survolez une courbe'
          : 'Touchez ou survolez une courbe'}{' '}
        pour choisir un instant ; flèches du clavier : image par image.
      </Text>
    )
  }
  return (
    <HStack gap="5" fontSize="sm" wrap="wrap">
      <Text fontWeight="semibold">{formatSeconds(series.t[index])}</Text>
      {ROWS.map(({ key, label, format }) => {
        const value = series[key][index]
        const interpolated = series.interpolated[key][index]
        return (
          <Text key={key}>
            {label} <strong>{value === null ? MISSING : format(value)}</strong>
            {value !== null && interpolated ? ' (interpolé)' : ''}
          </Text>
        )
      })}
    </HStack>
  )
}
