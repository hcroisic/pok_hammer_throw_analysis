/**
 * Statut de l'analyse (R4) : libellé et icône, jamais la couleur seule ; avancement pendant le
 * traitement. En cas d'échec : une consigne fixe, puis le message de l'API en détail, en petit
 * (relecture T11, M3).
 */
import { Alert, Progress, Text } from '@chakra-ui/react'
import type { AnalysisStatus } from '../api/types'
import { statusLabel } from '../lib/format'

export interface StatusBannerProps {
  status: AnalysisStatus
  progress: number
  error: string | null
}

const ALERT_STATUS = {
  queued: 'info',
  processing: 'info',
  done: 'success',
  failed: 'error',
} as const

const HINTS: Record<AnalysisStatus, string> = {
  queued: 'L’analyse démarrera dès que la précédente sera finie.',
  processing:
    'L’estimation de la pose prend environ 1 min 30 pour 8 s à 240 i/s.',
  done: '',
  failed:
    'L’analyse n’a pas abouti. Déposez de nouveau la vidéo ; si l’échec se répète, vérifiez qu’elle s’ouvre (MP4 ou MOV) ou essayez-en une autre.',
}

export function StatusBanner({ status, progress, error }: StatusBannerProps) {
  const description = HINTS[status]
  return (
    <Alert.Root status={ALERT_STATUS[status]} role="status" aria-live="polite">
      <Alert.Indicator />
      <Alert.Content>
        <Alert.Title>{statusLabel(status, progress)}</Alert.Title>
        {description && <Alert.Description>{description}</Alert.Description>}
        {status === 'failed' && error && (
          <Text textStyle="xs" color="fg.muted" mt="1">
            Détail : {error}
          </Text>
        )}
        {status === 'processing' && (
          <Progress.Root
            value={Math.round(progress * 100)}
            size="xs"
            mt="2"
            maxW="sm"
          >
            <Progress.Track>
              <Progress.Range />
            </Progress.Track>
          </Progress.Root>
        )}
      </Alert.Content>
    </Alert.Root>
  )
}
