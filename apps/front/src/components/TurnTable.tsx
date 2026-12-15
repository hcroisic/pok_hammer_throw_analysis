/**
 * Tableau par tour (M5) : une ligne par tour, unités dans les en-têtes (R5), précision et
 * « imprécis » sur l'avance du pied droit (R9), faible confiance expliquée en clair (R3).
 * Sélectionner un tour le met en évidence sur les courbes. Sert aussi de vue tabulaire des
 * courbes.
 */
import { Badge, Button, Table, Text } from '@chakra-ui/react'
import type { Quality, TurnDetail } from '../api/types'
import {
  formatCm,
  formatLead,
  formatMeters,
  formatSeconds,
  formatSpeed,
  lowConfidenceText,
} from '../lib/format'

export interface TurnTableProps {
  turns: TurnDetail[]
  quality: Quality | null
  selectedTurn: number | null
  onSelect: (index: number | null) => void
}

const HEADERS = [
  'Tour',
  'Durée (s)',
  'Avance du pied droit (ms)',
  'Appui simple (s)',
  'Double appui (s)',
  'Vitesse max des mains (m/s)',
  'Rayon moyen (m)',
  'Perte de rayon max (cm)',
  'Confiance',
]

export function TurnTable({
  turns,
  quality,
  selectedTurn,
  onSelect,
}: TurnTableProps) {
  if (turns.length === 0) {
    return <Text color="fg.muted">Aucun tour détecté sur cette vidéo.</Text>
  }
  return (
    <Table.ScrollArea borderWidth="1px" rounded="md">
      <Table.Root size="sm" interactive>
        <Table.Header>
          <Table.Row>
            {HEADERS.map((header) => (
              <Table.ColumnHeader key={header}>{header}</Table.ColumnHeader>
            ))}
          </Table.Row>
        </Table.Header>
        <Table.Body>
          {turns.map((turn) => {
            const selected = turn.index === selectedTurn
            return (
              <Table.Row
                key={turn.index}
                bg={selected ? 'bg.emphasized' : undefined}
              >
                <Table.Cell>
                  <Button
                    size="xs"
                    variant={selected ? 'solid' : 'outline'}
                    aria-pressed={selected}
                    onClick={() => onSelect(selected ? null : turn.index)}
                  >
                    Tour {turn.index}
                  </Button>
                </Table.Cell>
                <Table.Cell>{formatSeconds(turn.durationS)}</Table.Cell>
                <Table.Cell>
                  {formatLead(
                    turn.rightFootLeadMs,
                    quality?.timingPrecisionMs,
                    quality?.imprecise ?? false,
                  )}
                </Table.Cell>
                <Table.Cell>{formatSeconds(turn.singleSupportS)}</Table.Cell>
                <Table.Cell>{formatSeconds(turn.doubleSupportS)}</Table.Cell>
                <Table.Cell>{formatSpeed(turn.handsSpeedMaxMps)}</Table.Cell>
                <Table.Cell>{formatMeters(turn.radiusMeanM)}</Table.Cell>
                <Table.Cell>{formatCm(turn.radiusLossMaxCm)}</Table.Cell>
                <Table.Cell>
                  {turn.lowConfidence ? (
                    <>
                      <Badge colorPalette="orange">⚠ Faible confiance</Badge>
                      <Text fontSize="xs" color="fg.muted">
                        {lowConfidenceText(turn.lowConfidenceReasons)}
                      </Text>
                    </>
                  ) : (
                    <Badge colorPalette="green">✓ Fiable</Badge>
                  )}
                </Table.Cell>
              </Table.Row>
            )
          })}
        </Table.Body>
      </Table.Root>
    </Table.ScrollArea>
  )
}
