/** Page « Déposer » (`/`) : envoi de la vidéo, puis suivi sur la page de l'analyse (CA1). */
import { Heading, Stack, Text } from '@chakra-ui/react'
import { useNavigate } from 'react-router'
import { useCreateAnalysis } from '../api/hooks'
import { UploadForm } from '../components/UploadForm'

export function UploadPage() {
  const navigate = useNavigate()
  const create = useCreateAnalysis()
  return (
    <Stack gap="6">
      <Stack gap="1">
        <Heading size="xl">Analyser un lancer</Heading>
        <Text color="fg.muted">
          Une vidéo d’un lancer de marteau donne, tour par tour, l’avance du
          pied droit sur le point bas, les durées d’appui, la vitesse des mains
          et le rayon. La vidéo reste sur cet ordinateur*.
        </Text>
        <Text textStyle="xs" color="fg.muted">
          * L’ordinateur où tourne l’analyse (l’API) : depuis un téléphone, la
          vidéo lui est envoyée.
        </Text>
      </Stack>
      <UploadForm
        pending={create.isPending}
        error={create.error?.message ?? null}
        onSubmit={(input) =>
          create.mutate(input, {
            onSuccess: (created) => navigate(`/analyses/${created.id}`),
          })
        }
      />
    </Stack>
  )
}
