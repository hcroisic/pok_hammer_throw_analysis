/**
 * Statut de l'analyse (R4) : libellé et icône, jamais la couleur seule ; avancement pendant le
 * traitement ; message d'erreur en cas d'échec.
 */
import { Alert, Progress } from '@chakra-ui/react'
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
  failed: '',
}

export function StatusBanner({ status, progress, error }: StatusBannerProps) {
  const description =
    status === 'failed' ? (error ?? 'Erreur inconnue') : HINTS[status]
  return (
    <Alert.Root status={ALERT_STATUS[status]} role="status" aria-live="polite">
      <Alert.Indicator />
      <Alert.Content>
        <Alert.Title>{statusLabel(status, progress)}</Alert.Title>
        {description && <Alert.Description>{description}</Alert.Description>}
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
