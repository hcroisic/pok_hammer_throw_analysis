import { Heading, Link, Stack, Text } from '@chakra-ui/react'
import { Link as RouterLink } from 'react-router'

export function NotFoundPage() {
  return (
    <Stack gap="3">
      <Heading size="lg">Page introuvable</Heading>
      <Text>Cette adresse ne correspond à aucune page.</Text>
      <Link asChild>
        <RouterLink to="/">Analyser un lancer</RouterLink>
      </Link>
    </Stack>
  )
}
