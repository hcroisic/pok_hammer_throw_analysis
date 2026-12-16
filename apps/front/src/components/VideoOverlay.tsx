/**
 * Vidéo du lancer avec le squelette superposé (T12, UC4, CA6), `VideoOverlay` du cadrage §7.4.
 *
 * Synchronisation (fiche T12, §1) :
 * - le squelette dessine l'image **réellement affichée**, lue à chaque image présentée par
 *   `requestVideoFrameCallback` (`mediaTime` × `fileFps`, jamais `captureFps`, R8) ;
 * - la page demande une image par `seekRequest` (courbe, flèches) : pause, puis saut au milieu de
 *   l'image (`seekTime`) ;
 * - l'image affichée remonte à la page (`onFrame`) quand la vidéo mène : en lecture, ou après un
 *   saut fait avec les contrôles du lecteur. Les sauts demandés par la page ne remontent pas :
 *   sinon un arrondi du conteneur ferait reculer le curseur d'une image.
 *
 * Points : blancs si mesurés, orange en tirets (segments) et creux (points) si interpolés (R1) ;
 * un point non fiable n'est pas dessiné (R2) ; le pied droit est en carrés.
 */
import { Box, Button, Grid, HStack, Stack, Text } from '@chakra-ui/react'
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { flushSync } from 'react-dom'
import type { Landmarks, SeriesEvent } from '../api/types'
import {
  adjacentEventFrame,
  eventLabel,
  nearestEvent,
  skeletonAt,
} from '../lib/skeleton'
import { frameAtMediaTime, seekTime } from '../lib/videoTime'
import { useWidth } from './useWidth'

/** Demande de saut venue de la page ; `seq` distingue deux demandes de la même image. */
export interface SeekRequest {
  frame: number
  seq: number
}

/** Largeur supposée avant la mesure (rendu serveur des tests). */
const FALLBACK_WIDTH = 640
/** Hauteur maximale de la vidéo, en % de l'écran : les courbes restent visibles dessous. */
const VIDEO_MAX_SVH = 30
/** Rayon d'un point, en pixels d'écran. */
const JOINT_RADIUS_PX = 4

export function SkeletonSvg({
  landmarks,
  frame,
  displayWidth = FALLBACK_WIDTH,
}: {
  landmarks: Landmarks
  frame: number | null
  displayWidth?: number
}) {
  const [w, h] = landmarks.imageSize
  // Unités de la viewBox par pixel d'écran : les points gardent leur taille à l'écran.
  const unit = w / Math.max(1, displayWidth)
  const r = JOINT_RADIUS_PX * unit
  const { segments, joints } =
    frame === null ? { segments: [], joints: [] } : skeletonAt(landmarks, frame)
  const cls = (base: string, interpolated: boolean) =>
    interpolated ? `${base} overlay-interpolated` : base
  return (
    <svg
      viewBox={`0 0 ${w} ${h}`}
      preserveAspectRatio="xMidYMid meet"
      className="overlay-svg"
      data-frame={frame ?? undefined}
      aria-hidden="true"
    >
      {segments.map((s) => (
        <line
          key={`halo${s.key}`}
          x1={s.x1}
          y1={s.y1}
          x2={s.x2}
          y2={s.y2}
          className="overlay-halo"
        />
      ))}
      {segments.map((s) => (
        <line
          key={s.key}
          data-key={s.key}
          x1={s.x1}
          y1={s.y1}
          x2={s.x2}
          y2={s.y2}
          className={cls('overlay-segment', s.interpolated)}
        />
      ))}
      {joints.map((j) =>
        j.rightFoot ? (
          <rect
            key={j.index}
            data-index={j.index}
            x={j.x - r}
            y={j.y - r}
            width={2 * r}
            height={2 * r}
            className={cls('overlay-joint', j.interpolated)}
          />
        ) : (
          <circle
            key={j.index}
            data-index={j.index}
            cx={j.x}
            cy={j.y}
            r={r}
            className={cls('overlay-joint', j.interpolated)}
          />
        ),
      )}
    </svg>
  )
}

function LegendSwatch({
  kind,
}: {
  kind: 'measured' | 'interpolated' | 'foot'
}) {
  return (
    <svg width="26" height="12" aria-hidden="true" className="overlay-legend">
      {kind === 'foot' ? (
        <rect x="9" y="2" width="8" height="8" className="overlay-joint" />
      ) : (
        <>
          <line x1="1" y1="6" x2="17" y2="6" className="overlay-halo" />
          <line
            x1="1"
            y1="6"
            x2="17"
            y2="6"
            className={
              kind === 'interpolated'
                ? 'overlay-segment overlay-interpolated'
                : 'overlay-segment'
            }
          />
          <circle
            cx="20"
            cy="6"
            r="4"
            className={
              kind === 'interpolated'
                ? 'overlay-joint overlay-interpolated'
                : 'overlay-joint'
            }
          />
        </>
      )}
    </svg>
  )
}

function Legend() {
  return (
    <HStack gap="3" fontSize="xs" color="fg.muted" wrap="wrap">
      <HStack gap="1">
        <LegendSwatch kind="measured" /> mesuré
      </HStack>
      <HStack gap="1">
        <LegendSwatch kind="interpolated" /> interpolé (estimé)
      </HStack>
      <HStack gap="1">
        <LegendSwatch kind="foot" /> pied droit
      </HStack>
      <Text>segment absent : point non fiable</Text>
    </HStack>
  )
}

type Problem = 'no-fps' | 'no-frame-callback' | 'unreadable'

const PROBLEMS: Record<Problem, string> = {
  'no-fps':
    'Squelette indisponible : la cadence du fichier vidéo est inconnue.',
  'no-frame-callback':
    'Squelette indisponible : ce navigateur ne suit pas la vidéo image par image. Mettez-le à jour (Chrome, Safari ou Firefox récents).',
  unreadable:
    'Ce navigateur ne lit pas cette vidéo (format HEVC d’iPhone, par exemple). Les mesures restent valables ; essayez Safari, ou exportez la vidéo en H.264.',
}

export interface VideoOverlayProps {
  src: string
  landmarks: Landmarks
  /** Cadence du fichier (`video.fileFps`) : celle de `currentTime`, et non de capture (R8). */
  fileFps: number | null
  events: SeriesEvent[]
  /** Image où placer la vidéo à l'ouverture (début de la fenêtre des tours), sans la remonter. */
  startFrame: number
  seekRequest: SeekRequest | null
  /** Image affichée quand la vidéo mène (lecture, contrôles du lecteur, boutons). */
  onFrame: (frame: number) => void
  onPlayingChange: (playing: boolean) => void
  /** Lecture des valeurs à l'instant courant (`CursorReadout`), placée à côté de la vidéo. */
  readout?: ReactNode
  /** Le navigateur ne lit pas la vidéo : la page cesse de la garder collée en haut. */
  onUnreadable?: () => void
}

export function VideoOverlay({
  src,
  landmarks,
  fileFps,
  events,
  startFrame,
  seekRequest,
  onFrame,
  onPlayingChange,
  readout,
  onUnreadable,
}: VideoOverlayProps) {
  const videoRef = useRef<HTMLVideoElement>(null)
  const [measureRef, displayWidth] = useWidth(FALLBACK_WIDTH)
  const [shown, setShown] = useState<number | null>(null)
  const [problem, setProblem] = useState<Problem | null>(
    fileFps ? null : 'no-fps',
  )
  /** Dernier `currentTime` posé par ce composant : un saut à cette position n'est pas remonté. */
  const ownTarget = useRef(0)
  /** Dernière image demandée : reprise au chargement des métadonnées, qui l'écraserait sinon. */
  const requested = useRef<number | null>(null)
  const onFrameRef = useRef(onFrame)
  useEffect(() => {
    onFrameRef.current = onFrame
  }, [onFrame])
  const frames = landmarks.points.length
  const [w, h] = landmarks.imageSize

  const goTo = useCallback(
    (frame: number, report: boolean) => {
      const video = videoRef.current
      if (!video || !fileFps) return
      const target = Math.min(Math.max(frame, 0), frames - 1)
      video.pause()
      requested.current = target
      ownTarget.current = seekTime(target, fileFps)
      video.currentTime = ownTarget.current
      // Sans rappel par image, on ne sait que ce qu'on a demandé.
      if (!('requestVideoFrameCallback' in video)) setShown(target)
      if (report) onFrameRef.current(target)
    },
    [fileFps, frames],
  )

  // Chaque image présentée : on la dessine, et on la remonte si la vidéo mène.
  useEffect(() => {
    const video = videoRef.current
    if (!video || !fileFps) return
    if (!('requestVideoFrameCallback' in video)) {
      setProblem('no-frame-callback')
      return
    }
    let handle = 0
    const onPresented = (_now: number, meta: VideoFrameCallbackMetadata) => {
      // Réinscrit d'abord : une erreur plus bas ne doit pas figer le squelette.
      handle = video.requestVideoFrameCallback(onPresented)
      const frame = frameAtMediaTime(meta.mediaTime, fileFps, frames)
      // Rendu immédiat : le squelette est peint avec cette image, pas une image plus tard (CA6).
      flushSync(() => setShown(frame))
      const ownSeek = Math.abs(video.currentTime - ownTarget.current) < 1e-6
      if (frame !== null && (!video.paused || !ownSeek))
        onFrameRef.current(frame)
    }
    handle = video.requestVideoFrameCallback(onPresented)
    return () => video.cancelVideoFrameCallback(handle)
  }, [fileFps, frames])

  // Demande de la page (courbe, flèches) : pause et saut, sans remontée.
  useEffect(() => {
    if (seekRequest) goTo(seekRequest.frame, false)
  }, [seekRequest, goTo])

  const current = shown ?? startFrame
  const nearby =
    shown === null ? null : nearestEvent(events, shown, landmarks.captureFps)
  const previousEvent = adjacentEventFrame(events, current, -1)
  const nextEvent = adjacentEventFrame(events, current, 1)
  const ready = problem === null || problem === 'no-frame-callback'

  const step = (
    symbol: string,
    name: string,
    target: number | null,
    disabled: boolean,
  ) => (
    <Button
      size="xs"
      variant="outline"
      borderColor="fg.muted"
      minW="8"
      aria-label={name}
      title={name}
      onClick={() => target !== null && goTo(target, true)}
      disabled={disabled || target === null}
    >
      {symbol}
    </Button>
  )

  // Bureau : grille à deux colonnes, la vidéo à gauche ; à droite, dans l'ordre, commandes,
  // étiquette, valeurs et légende. La page fait coller tout le bloc.
  // Téléphone : la grille s'efface (`display: contents`) ; la pile collante garde la vidéo, les
  // commandes (seul pas à pas au doigt), l'étiquette et les valeurs ; la légende défile.
  // Vidéo illisible : plus de cadre noir ni de collage, seulement le message.
  const unreadable = problem === 'unreadable'
  const side = { md: unreadable ? '1' : '2' }
  const videoWidth = `calc(${VIDEO_MAX_SVH}svh * ${w} / ${h})`
  return (
    <Grid
      className="overlay-root"
      display={{ base: 'contents', md: 'grid' }}
      templateColumns={unreadable ? '1fr' : `min(${videoWidth}, 55%) 1fr`}
      templateRows={unreadable ? undefined : 'repeat(5, auto) 1fr'}
      columnGap="4"
      rowGap="1.5"
      alignItems="start"
    >
      <Stack
        gap="1.5"
        display={{ base: 'flex', md: 'contents' }}
        position={unreadable ? 'static' : 'sticky'}
        top="0"
        zIndex="1"
        bg="bg"
        py="2"
        borderBottomWidth={unreadable ? '0' : '1px'}
        borderColor="border"
      >
        <Box
          ref={measureRef}
          display={unreadable ? 'none' : 'block'}
          gridColumn={{ md: '1' }}
          gridRow={{ md: '1 / span 6' }}
          position="relative"
          width="100%"
          maxW={videoWidth}
          aspectRatio={`${w} / ${h}`}
          mx="auto"
          bg="black"
        >
          <video
            ref={videoRef}
            src={src}
            controls
            muted
            playsInline
            preload="auto"
            className="overlay-video"
            aria-label="Vidéo du lancer, avec le squelette mesuré"
            onLoadedMetadata={() =>
              goTo(requested.current ?? startFrame, false)
            }
            onPlay={() => onPlayingChange(true)}
            onPause={() => onPlayingChange(false)}
            onEnded={() => onPlayingChange(false)}
            onError={() => {
              setProblem('unreadable')
              onUnreadable?.()
            }}
          />
          {problem === null && (
            <SkeletonSvg
              landmarks={landmarks}
              frame={shown}
              displayWidth={displayWidth}
            />
          )}
        </Box>
        {problem !== null && (
          <Text gridColumn={side} color="fg.error" fontSize="sm" role="status">
            {PROBLEMS[problem]}
          </Text>
        )}
        {ready && (
          <HStack gridColumn={side} gap="4" wrap="wrap" fontSize="sm">
            <HStack gap="1">
              <Text>Image</Text>
              {step('◀', 'Image précédente', current - 1, current <= 0)}
              {step('▶', 'Image suivante', current + 1, current >= frames - 1)}
            </HStack>
            <HStack gap="1">
              <Text>Événement</Text>
              {step('◀', 'Événement précédent', previousEvent, false)}
              {step('▶', 'Événement suivant', nextEvent, false)}
            </HStack>
          </HStack>
        )}
        {ready && (
          <Text
            gridColumn={side}
            fontSize="sm"
            fontWeight="semibold"
            minH="1.5em"
          >
            {nearby ? eventLabel(nearby, current, landmarks.captureFps) : ''}
          </Text>
        )}
        {readout !== undefined && <Box gridColumn={side}>{readout}</Box>}
      </Stack>
      {problem === null && (
        <Box gridColumn={side}>
          <Legend />
        </Box>
      )}
    </Grid>
  )
}
