/**
 * Tableau par tour (M5) : une ligne par tour, unités dans les en-têtes (R5), précision et
 * « imprécis » sur l'avance du pied droit (R9), faible confiance expliquée en clair (R3).
 * Sélectionner un tour le met en évidence sur les courbes. Sert aussi de vue tabulaire des
 * courbes.
 *
 * Relecture T11 : « Confiance » vient juste après « Tour » et ses motifs passent à la ligne (H1),
 * puis l'avance du pied droit, indicateur principal (ordre du cadrage §6), visible sans défiler
 * sur téléphone ; la colonne « Tour » reste collée à gauche quand le tableau défile (H3).
 */
import {
  Badge,
  Button,
  Table,
  Text,
  type TableCellProps,
} from '@chakra-ui/react'
import type { Quality, TurnDetail } from '../api/types'
import {
  MISSING,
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
  'Confiance',
  'Avance du pied droit (ms)',
  'Durée (s)',
  'Appui simple (s)',
  'Double appui (s)',
  'Vitesse max des mains (m/s)',
  'Rayon moyen (m)',
  'Perte de rayon max (cm)',
]

/**
 * 1re colonne collée à gauche. Son fond est opaque, sinon les colonnes défileraient dessous ;
 * dans le corps, il suit celui de la ligne (sélection, survol). Filet en `box-shadow` : avec
 * `border-collapse`, une bordure ne suit pas une cellule collante.
 */
const STICKY: TableCellProps = {
  position: 'sticky',
  left: '0',
  zIndex: '1',
  boxShadow: 'inset -1px 0 0 {colors.border}',
}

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
            {HEADERS.map((header, i) => (
              <Table.ColumnHeader
                key={header}
                whiteSpace="normal"
                // Hors champ sur téléphone : assez larges pour ne pas couper mot par mot (en-tête bas).
                minW={i >= 3 ? '28' : undefined}
                {...(i === 0 ? { ...STICKY, bg: 'bg' } : {})}
              >
                {header}
              </Table.ColumnHeader>
            ))}
          </Table.Row>
        </Table.Header>
        <Table.Body>
          {turns.map((turn) => {
            const selected = turn.index === selectedTurn
            const lead = formatLead(
              turn.rightFootLeadMs,
              quality?.timingPrecisionMs,
              false,
            )
            return (
              <Table.Row
                key={turn.index}
                bg={selected ? 'bg.emphasized' : 'bg'}
                _hover={selected ? undefined : { bg: 'colorPalette.subtle' }}
              >
                <Table.Cell {...STICKY} bg="inherit">
                  <Button
                    size="xs"
                    variant={selected ? 'solid' : 'outline'}
                    aria-pressed={selected}
                    onClick={() => onSelect(selected ? null : turn.index)}
                  >
                    Tour {turn.index}
                  </Button>
                </Table.Cell>
                <Table.Cell minW="36" whiteSpace="normal">
                  {turn.lowConfidence ? (
                    <>
                      <Badge colorPalette="orange">⚠ Faible confiance</Badge>
                      <Text fontSize="xs" color="fg.muted" mt="1">
                        {lowConfidenceText(turn.lowConfidenceReasons)}
                      </Text>
                    </>
                  ) : (
                    <Badge colorPalette="green">✓ Fiable</Badge>
                  )}
                </Table.Cell>
                <Table.Cell>
                  {lead}
                  {/* R9 sur une 2e ligne : la cellule reste visible sans défiler sur téléphone. */}
                  {quality?.imprecise && lead !== MISSING && (
                    <Text fontSize="xs">(imprécis)</Text>
                  )}
                </Table.Cell>
                <Table.Cell>{formatSeconds(turn.durationS)}</Table.Cell>
                <Table.Cell>{formatSeconds(turn.singleSupportS)}</Table.Cell>
                <Table.Cell>{formatSeconds(turn.doubleSupportS)}</Table.Cell>
                <Table.Cell>{formatSpeed(turn.handsSpeedMaxMps)}</Table.Cell>
                <Table.Cell>{formatMeters(turn.radiusMeanM)}</Table.Cell>
                <Table.Cell>{formatCm(turn.radiusLossMaxCm)}</Table.Cell>
              </Table.Row>
            )
          })}
        </Table.Body>
      </Table.Root>
    </Table.ScrollArea>
  )
}
