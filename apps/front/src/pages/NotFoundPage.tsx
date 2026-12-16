import { Button, Heading, Stack, Text } from '@chakra-ui/react'
import { Link as RouterLink } from 'react-router'

export function NotFoundPage() {
  return (
    <Stack gap="3">
      <Heading size="lg">Page introuvable</Heading>
      <Text>Cette adresse ne correspond à aucune page.</Text>
      {/* Un lien avec l'allure d'un bouton, comme sur la page d'analyse (relecture T11, M4). */}
      <Button asChild alignSelf="start">
        <RouterLink to="/">Analyser un lancer</RouterLink>
      </Button>
    </Stack>
  )
}
