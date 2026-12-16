/**
 * Page « Analyse » (`/analyses/:id`, cadrage §7.4) : statut suivi chaque seconde (CA3), puis
 * qualité, tableau par tour et trois courbes synchronisées. État local : l'image sous le curseur
 * (partagée par les courbes, et plus tard par la vidéo, S2) et le tour sélectionné.
 */
import {
  Box,
  Button,
  HStack,
  Heading,
  Spinner,
  Stack,
  Text,
} from '@chakra-ui/react'
import { useMemo, useState } from 'react'
import { Link as RouterLink, useParams } from 'react-router'
import { ApiError } from '../api/client'
import { useAnalysis, useSeries } from '../api/hooks'
import type { Analysis, Series } from '../api/types'
import { CursorReadout } from '../components/CursorReadout'
import { MetricChart, type ChartMarker } from '../components/MetricChart'
import { QualitySummary } from '../components/QualitySummary'
import { StatusBanner } from '../components/StatusBanner'
import { TurnTable } from '../components/TurnTable'
import { focusDomain, turnBands } from '../lib/chart'

const tibias = (v: number) => v.toFixed(1).replace('.', ',')
const twoDigits = (v: number) => v.toFixed(2).replace('.', ',')

function Charts({
  analysis,
  series,
  selectedTurn,
}: {
  analysis: Analysis
  series: Series
  selectedTurn: number | null
}) {
  const [cursorIndex, setCursorIndex] = useState<number | null>(null)
  const [wholeVideo, setWholeVideo] = useState(false)
  const bands = useMemo(() => turnBands(analysis.turns), [analysis.turns])
  const lowPoints = series.events
    .filter((e) => e.type === 'lowPoint')
    .map((e) => e.t)
  const footMarkers: ChartMarker[] = series.events.flatMap((e) =>
    e.type === 'liftoff' || e.type === 'touchdown'
      ? [{ t: e.t, kind: e.type }]
      : [],
  )
  const whole: [number, number] = [
    series.t[0] ?? 0,
    series.t[series.t.length - 1] ?? 1,
  ]
  // Par défaut, les tours occupent la largeur (la préparation peut durer plus que les tours).
  const domainT = wholeVideo ? whole : focusDomain(series.t, bands, 0.5)
  const common = {
    t: series.t,
    domainT,
    bands,
    lowPoints,
    cursorIndex,
    onCursor: setCursorIndex,
    selectedTurn,
  }
  return (
    <Stack gap="4">
      <Box position="sticky" top="0" bg="bg" zIndex="1" py="2">
        <HStack justify="space-between" align="start" gap="4">
          <CursorReadout series={series} index={cursorIndex} />
          {bands.length > 0 && (
            <Button
              size="xs"
              variant="outline"
              onClick={() => setWholeVideo(!wholeVideo)}
            >
              {wholeVideo ? 'Centrer sur les tours' : 'Toute la vidéo'}
            </Button>
          )}
        </HStack>
      </Box>
      <MetricChart
        {...common}
        title="Vitesse des mains"
        unit={series.units.handsSpeed}
        values={series.handsSpeed}
        interpolated={series.interpolated.handsSpeed}
        markers={[]}
        format={twoDigits}
      />
      <MetricChart
        {...common}
        title="Rayon (milieu des épaules → mains)"
        unit={series.units.radius}
        values={series.radius}
        interpolated={series.interpolated.radius}
        markers={[]}
        format={twoDigits}
      />
      <MetricChart
        {...common}
        title="Hauteur du pied droit"
        unit="longueurs de tibia"
        values={series.rightFootHeight}
        interpolated={series.interpolated.rightFootHeight}
        markers={footMarkers}
        format={tibias}
      />
    </Stack>
  )
}

/**
 * Retour au dépôt : un lien (`<a href="/">`) qui a l'allure d'un bouton (relecture T11, M4). En
 * `outline`, la bordure prend `fg.muted` : celle de Chakra (1,27:1) ne le distinguait pas du texte.
 */
function NewAnalysisLink({
  variant,
  label = 'Analyser un autre lancer',
}: {
  variant: 'solid' | 'outline'
  label?: string
}) {
  return (
    <Button
      asChild
      variant={variant}
      borderColor={variant === 'outline' ? 'fg.muted' : undefined}
      alignSelf="start"
    >
      <RouterLink to="/">{label}</RouterLink>
    </Button>
  )
}

export function AnalysisPage() {
  const { id = '' } = useParams()
  const analysis = useAnalysis(id)
  const done = analysis.data?.status === 'done'
  const series = useSeries(id, done)
  const [selectedTurn, setSelectedTurn] = useState<number | null>(null)

  if (analysis.isPending) return <Spinner />
  // Une erreur passagère après des données déjà reçues ne masque pas la page (H1).
  if (analysis.isError && !analysis.data) {
    const notFound =
      analysis.error instanceof ApiError && analysis.error.status === 404
    return (
      <Stack gap="3">
        <Heading size="lg">
          {notFound ? 'Analyse introuvable' : 'Erreur'}
        </Heading>
        <Text>
          {notFound
            ? 'Cette analyse n’existe pas ou a été supprimée.'
            : analysis.error instanceof Error
              ? analysis.error.message
              : 'Erreur inconnue'}
        </Text>
        <NewAnalysisLink variant="solid" />
      </Stack>
    )
  }

  const data = analysis.data
  return (
    <Stack gap="6">
      <Heading size="xl">Analyse du lancer</Heading>
      <StatusBanner
        status={data.status}
        progress={data.progress}
        error={data.error}
      />
      {done && data.quality && (
        <QualitySummary
          quality={data.quality}
          video={data.video}
          turnCount={data.turns.length}
        />
      )}
      {done && (
        <Stack gap="2">
          <Heading size="md">Par tour</Heading>
          <TurnTable
            turns={data.turns}
            quality={data.quality}
            selectedTurn={selectedTurn}
            onSelect={setSelectedTurn}
          />
        </Stack>
      )}
      {done && (
        <Stack gap="2">
          <Heading size="md">Courbes</Heading>
          {series.isPending && <Spinner />}
          {series.isError && (
            <Text color="fg.error">{series.error.message}</Text>
          )}
          {series.data && (
            <Charts
              analysis={data}
              series={series.data}
              selectedTurn={selectedTurn}
            />
          )}
        </Stack>
      )}
      {/* Après un échec, seule suite possible : bouton plein, dans les mots de la consigne (M3). */}
      {data.status === 'failed' ? (
        <NewAnalysisLink variant="solid" label="Déposer de nouveau la vidéo" />
      ) : (
        <NewAnalysisLink variant="outline" />
      )}
    </Stack>
  )
}
