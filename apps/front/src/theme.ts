/**
 * Système Chakra de l'application : celui de Chakra, sauf `fg.error` (erreurs de champ), trop pâle
 * en clair (rouge 500 : 3,76:1 sur blanc, relecture T11, M2). Le rouge 700 donne 8,37:1 ; le
 * sombre garde la valeur de Chakra. Partagé par `main.tsx` et `renderHtml` (tests).
 */
import { createSystem, defaultConfig, defineConfig } from '@chakra-ui/react'

const config = defineConfig({
  theme: {
    semanticTokens: {
      colors: {
        fg: {
          error: {
            value: { _light: '{colors.red.700}', _dark: '{colors.red.400}' },
          },
        },
      },
    },
  },
})

export const system = createSystem(defaultConfig, config)
