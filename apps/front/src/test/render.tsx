/**
 * Rendu HTML d'un composant pour les tests (sans navigateur ni jsdom) : `react-dom/server` avec le
 * fournisseur Chakra et le même système (`src/theme.ts`) que l'application.
 */
import { ChakraProvider } from '@chakra-ui/react'
import type { ReactElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { system } from '../theme'

export function renderHtml(element: ReactElement): string {
  return renderToStaticMarkup(
    <ChakraProvider value={system}>{element}</ChakraProvider>,
  )
}

/** Texte visible du HTML (balises retirées, espaces normalisés). */
export function textOf(html: string): string {
  return html
    .replace(/<style[^>]*>[\s\S]*?<\/style>/g, ' ')
    .replace(/<[^>]+>/g, ' ')
    .replace(/&amp;/g, '&')
    .replace(/&#x27;/g, "'")
    .replace(/\s+/g, ' ')
    .trim()
}
