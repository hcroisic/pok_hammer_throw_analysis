/**
 * Largeur affichée d'un élément, suivie par `ResizeObserver` (sans dépendance). Mesurée avant que
 * le navigateur peigne (`useLayoutEffect`) ; `fallback` tant qu'elle ne l'est pas (rendu serveur
 * des tests). La ref de rappel suit le nœud, même s'il n'apparaît qu'après coup.
 * Sortie de `MetricChart` (T11c) pour servir aussi au squelette (T12).
 */
import { useLayoutEffect, useState } from 'react'

export function useWidth(fallback: number) {
  const [node, setNode] = useState<HTMLElement | null>(null)
  const [width, setWidth] = useState(fallback)
  useLayoutEffect(() => {
    if (!node) return
    const measure = () => {
      const measured = node.getBoundingClientRect().width
      if (measured > 0) setWidth(measured)
    }
    measure()
    if (typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(measure)
    observer.observe(node)
    return () => observer.disconnect()
  }, [node])
  return [setNode, width] as const
}
