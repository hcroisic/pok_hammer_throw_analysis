"""Tâche de fond d'une analyse (T10) : orchestre `run_analysis`, aucun calcul ici.

Cadrage §7.1 : une analyse à la fois. `process_queued` attend son tour sur un
`anyio.CapacityLimiter(1)` **sans occuper de thread** (le pool d'anyio, 40 threads, sert aussi
les GET), puis traite dans l'ordre d'arrivée (relecture T10, M1). Le verrou de `process_analysis`
reste une garde pour les autres appelants ; il est pris avant le passage à `processing`.
"""

import json
import logging
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Literal, cast

import anyio
import anyio.to_thread

from hammer.analysis import AnalysisError, LoadedPose, run_analysis
from hammer.api.settings import Settings
from hammer.api.store import AnalysisStore
from hammer.video import VideoError

PoseLoader = Callable[[Path, float], LoadedPose]

_ONE_AT_A_TIME = threading.Lock()
# Avancement par étape : l'estimation de pose prend presque tout le temps (~48 ms par image).
STAGE_PROGRESS = {"pose": 0.05, "metrics": 0.9, "writing": 0.95}

log = logging.getLogger("hammer.api")


def _log(analysis_id: str, event: str, **fields: object) -> None:
    """Une ligne JSON par étape et par analyse (cadrage §8, Observabilité)."""
    log.info(json.dumps({"analysis": analysis_id, "event": event, **fields}, ensure_ascii=False))


def public_error(exc: Exception, settings: Settings) -> str:
    """Message montré au front : court, sans trace ni chemin absolu."""
    if isinstance(exc, AnalysisError | VideoError):
        return str(exc).replace(str(settings.data_dir), "data")
    return f"erreur interne pendant l'analyse ({type(exc).__name__})"


def process_analysis(
    analysis_id: str,
    settings: Settings,
    store: AnalysisStore,
    pose_loader: PoseLoader | None,
) -> None:
    with _ONE_AT_A_TIME:
        row = store.get(analysis_id)
        if row is None or not store.mark_processing(analysis_id):
            return  # déjà traitée, échouée au redémarrage, ou inconnue
        start = time.perf_counter()
        last = [start]

        def on_stage(stage: str) -> None:
            now = time.perf_counter()
            _log(analysis_id, stage, previousStageS=round(now - last[0], 3))
            last[0] = now
            store.set_progress(analysis_id, STAGE_PROGRESS[stage])

        _log(analysis_id, "processing")
        # Tout ce qui suit `processing` est dans le `try` : aucune ligne ne reste bloquée en
        # `processing` (relecture T10, B2). La garde R4 rend `mark_failed` sans danger.
        try:
            run = run_analysis(
                settings.data_dir / row["video_path"],
                float(row["capture_fps"]),
                handedness=cast(Literal["right", "left"], row["handedness"]),
                data_dir=settings.data_dir,
                cache_dir=None,  # jamais de cache côté API (relecture T07g, H-1)
                plots=False,  # le front trace ses courbes
                pose_loader=pose_loader,
                analysis_id=analysis_id,
                on_stage=on_stage,
                model_path=settings.model_path,
            )
            kpis, quality = run.summary["kpis"], run.summary["quality"]
            store.mark_done(analysis_id, kpis, quality)
        except Exception as exc:  # toute erreur devient `failed`, le serveur continue
            log.exception("analyse %s en échec", analysis_id)
            store.mark_failed(analysis_id, public_error(exc, settings))
            _log(analysis_id, "failed", totalS=round(time.perf_counter() - start, 3))
            return
        _log(
            analysis_id,
            "done",
            totalS=round(time.perf_counter() - start, 3),
            turns=kpis["turns"],
            reliableRatio=quality["reliableRatio"],
            interpolatedRatio=quality["interpolatedRatio"],
            longestGapMs=quality["longestGapMs"],
        )


async def process_queued(
    limiter: anyio.CapacityLimiter,
    analysis_id: str,
    settings: Settings,
    store: AnalysisStore,
    pose_loader: PoseLoader | None,
) -> None:
    """Tâche de fond de `POST /analyses` : attend son tour sans thread, puis analyse dans un thread
    (MediaPipe est bloquant)."""
    async with limiter:
        await anyio.to_thread.run_sync(process_analysis, analysis_id, settings, store, pose_loader)
