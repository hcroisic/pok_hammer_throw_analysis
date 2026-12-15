/**
 * Rendu HTML d'un composant pour les tests (sans navigateur ni jsdom) : `react-dom/server` avec le
 * fournisseur Chakra, comme dans l'application.
 */
import { ChakraProvider, defaultSystem } from '@chakra-ui/react'
import type { ReactElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'

export function renderHtml(element: ReactElement): string {
  return renderToStaticMarkup(
    <ChakraProvider value={defaultSystem}>{element}</ChakraProvider>,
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
