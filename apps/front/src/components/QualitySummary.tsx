/**
 * Qualité de l'analyse (§7.2) : confiance globale (R3), part d'images fiables et interpolées,
 * plus long trou, précision des instants (R9). Icône et libellé, jamais la couleur seule.
 */
import { Badge, DataList, HStack } from '@chakra-ui/react'
import type { Quality, VideoMeta } from '../api/types'
import { MISSING, formatMs, formatPercent, formatSeconds } from '../lib/format'

/** Pourquoi la confiance globale est faible (R3, cadrage §7.2). */
function lowConfidenceCause(quality: Quality, turnCount: number): string {
  if (turnCount === 0) return 'aucun tour détecté'
  if (quality.anchoring?.globalInversion)
    return 'pied levé inversé sur toute la vidéo (latéralité à vérifier)'
  return 'voir les motifs par tour'
}

export function QualitySummary({
  quality,
  video,
  turnCount,
}: {
  quality: Quality
  video: VideoMeta
  turnCount: number
}) {
  const precision = quality.timingPrecisionMs
  return (
    <HStack align="start" gap="6" wrap="wrap">
      {quality.confidence === 'high' ? (
        <Badge colorPalette="green" size="lg">
          ✓ Confiance bonne
        </Badge>
      ) : (
        <Badge colorPalette="orange" size="lg">
          ⚠ Faible confiance : {lowConfidenceCause(quality, turnCount)}
        </Badge>
      )}
      <DataList.Root orientation="horizontal" size="sm">
        <DataList.Item>
          <DataList.ItemLabel>Cadence de capture</DataList.ItemLabel>
          <DataList.ItemValue>
            {String(video.captureFps).replace('.', ',')} images/s
          </DataList.ItemValue>
        </DataList.Item>
        <DataList.Item>
          <DataList.ItemLabel>Durée réelle</DataList.ItemLabel>
          <DataList.ItemValue>
            {formatSeconds(video.durationS)}
          </DataList.ItemValue>
        </DataList.Item>
        <DataList.Item>
          <DataList.ItemLabel>Précision des instants</DataList.ItemLabel>
          <DataList.ItemValue>
            {precision === null
              ? MISSING
              : `± ${formatMs(precision)} (1 image)`}
            {quality.imprecise ? ' — imprécis' : ''}
          </DataList.ItemValue>
        </DataList.Item>
        <DataList.Item>
          <DataList.ItemLabel>Images fiables</DataList.ItemLabel>
          <DataList.ItemValue>
            {formatPercent(quality.reliableRatio)}
          </DataList.ItemValue>
        </DataList.Item>
        <DataList.Item>
          <DataList.ItemLabel>Images interpolées</DataList.ItemLabel>
          <DataList.ItemValue>
            {formatPercent(quality.interpolatedRatio)}
          </DataList.ItemValue>
        </DataList.Item>
        <DataList.Item>
          <DataList.ItemLabel>Plus long trou (poignets)</DataList.ItemLabel>
          <DataList.ItemValue>
            {formatMs(quality.longestGapMs)}
          </DataList.ItemValue>
        </DataList.Item>
      </DataList.Root>
    </HStack>
  )
}
