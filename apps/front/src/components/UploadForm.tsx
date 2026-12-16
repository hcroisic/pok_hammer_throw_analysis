/**
 * Dépôt d'une vidéo (M1, côté front ; R7, R8) : fichier MP4 ou MOV, cadence de capture déclarée
 * (obligatoire), latéralité. Les erreurs de l'API sont affichées telles quelles (CA2).
 */
import {
  Alert,
  Button,
  Field,
  Input,
  NativeSelect,
  Stack,
} from '@chakra-ui/react'
import { useState, type FormEvent } from 'react'
import type { Handedness } from '../api/types'
import { parseCaptureFps, uploadProblem } from '../lib/upload'

export interface UploadInput {
  video: File
  captureFps: number
  handedness: Handedness
}

export interface UploadFormProps {
  onSubmit: (input: UploadInput) => void
  pending: boolean
  error: string | null
}

export function UploadForm({ onSubmit, pending, error }: UploadFormProps) {
  const [video, setVideo] = useState<File | null>(null)
  const [captureFps, setCaptureFps] = useState('')
  const fps = parseCaptureFps(captureFps)
  const fpsValid = fps !== null
  // Refus avant l'envoi (R7) : message clair au lieu d'une connexion coupée par l'API.
  const fileProblem = video ? uploadProblem(video) : null

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (video && fps !== null && fileProblem === null)
      onSubmit({ video, captureFps: fps, handedness: 'right' })
  }

  return (
    <form onSubmit={submit}>
      <Stack gap="5" maxW="md">
        <Field.Root required invalid={fileProblem !== null}>
          <Field.Label>
            Vidéo du lancer <Field.RequiredIndicator />
          </Field.Label>
          <Input
            type="file"
            accept=".mp4,.mov,video/mp4,video/quicktime"
            p="1"
            onChange={(event) => setVideo(event.target.files?.[0] ?? null)}
          />
          <Field.HelperText>
            MP4 ou MOV, 300 Mo et 30 s réelles au plus.
          </Field.HelperText>
          {fileProblem && <Field.ErrorText>{fileProblem}</Field.ErrorText>}
        </Field.Root>

        <Field.Root required invalid={captureFps !== '' && !fpsValid}>
          <Field.Label>
            Cadence de capture (images/s) <Field.RequiredIndicator />
          </Field.Label>
          <Input
            inputMode="decimal"
            placeholder="240"
            value={captureFps}
            onChange={(event) => setCaptureFps(event.target.value)}
          />
          <Field.HelperText>
            Celle du tournage, pas celle du fichier : un ralenti filmé à 240 i/s
            et exporté à 30 i/s se déclare 240.
          </Field.HelperText>
          <Field.ErrorText>Un nombre positif, 1000 au plus.</Field.ErrorText>
        </Field.Root>

        <Field.Root>
          <Field.Label>Lanceur</Field.Label>
          <NativeSelect.Root>
            <NativeSelect.Field defaultValue="right">
              <option value="right">Droitier</option>
              <option value="left" disabled>
                Gaucher (bientôt)
              </option>
            </NativeSelect.Field>
            <NativeSelect.Indicator />
          </NativeSelect.Root>
        </Field.Root>

        {error && (
          <Alert.Root status="error">
            <Alert.Indicator />
            <Alert.Title>{error}</Alert.Title>
          </Alert.Root>
        )}

        <Button
          type="submit"
          loading={pending}
          disabled={!video || !fpsValid || fileProblem !== null}
          alignSelf="start"
        >
          Analyser
        </Button>
      </Stack>
    </form>
  )
}
