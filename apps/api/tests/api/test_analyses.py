"""T10 — API asynchrone : `POST /analyses`, suivi, séries, SQLite (cadrage §7.2, §7.3).

`TestClient` exécute les tâches de fond juste après la réponse : un `POST` suivi d'un `GET`
parcourt donc toute l'analyse. La pose est synthétique (`conftest.fake_pose_loader`).
"""

import io
import json
import sqlite3
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import UUID

import anyio
import pytest
from fastapi import UploadFile
from fastapi.testclient import TestClient
from synthetic_mp4 import MP4_FRAMES, write_mp4
from synthetic_pose import PoseLoader, fake_pose_loader

from hammer.analysis import LoadedPose
from hammer.api import worker
from hammer.api.settings import Settings
from hammer.api.store import AnalysisStore
from hammer.api.uploads import UploadRejected, save_upload

ClientFactory = Callable[[PoseLoader | None], TestClient]


def _post(
    client: TestClient,
    video: Path | None,
    *,
    capture_fps: Any = "240",
    filename: str = "lancer.mp4",
    content_type: str = "video/mp4",
    handedness: str | None = None,
) -> Any:
    data: dict[str, Any] = {}
    if capture_fps is not None:
        data["captureFps"] = capture_fps
    if handedness is not None:
        data["handedness"] = handedness
    files = None if video is None else {"video": (filename, video.read_bytes(), content_type)}
    return client.post("/analyses", data=data, files=files)


def _rows(settings: Settings) -> list[sqlite3.Row]:
    if not settings.database_path.exists():
        return []
    with sqlite3.connect(settings.database_path) as con:
        con.row_factory = sqlite3.Row
        return list(con.execute("SELECT * FROM analyses"))


def _analysis_dirs(settings: Settings) -> list[str]:
    if not settings.data_dir.exists():
        return []
    return sorted(p.name for p in settings.data_dir.iterdir() if p.is_dir())


# --- POST /analyses puis GET /analyses/{id} -----------------------------------------------------


def test_ca1_post_returns_202_with_id_and_location_then_done(
    client: TestClient, mp4_video: Path
) -> None:
    """CA1, R4 : 202 + id (UUID v7) + `Location` ; la tâche de fond termine l'analyse."""
    response = _post(client, mp4_video)

    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "queued"
    assert UUID(body["id"]).version == 7
    assert response.headers["location"] == f"/analyses/{body['id']}"

    analysis = client.get(f"/analyses/{body['id']}").json()
    assert analysis["status"] == "done"
    assert analysis["progress"] == 1.0
    assert analysis["kpis"]["turns"] == 3
    assert analysis["kpis"]["turnDurationsS"] == pytest.approx([0.8, 0.8, 0.8], abs=0.01)
    assert analysis["error"] is None


def test_r4_statuses_go_queued_processing_done(
    make_client: ClientFactory, settings: Settings, mp4_video: Path
) -> None:
    """R4 : pendant l'estimation de pose, l'analyse est `processing` (avancement > 0)."""
    seen: list[tuple[str, float]] = []

    def spying_loader(video: Path, capture_fps: float) -> LoadedPose:
        (row,) = _rows(settings)
        seen.append((row["status"], row["progress"]))
        return fake_pose_loader(video, capture_fps)

    client = make_client(spying_loader)
    analysis_id = _post(client, mp4_video).json()["id"]

    assert seen == [("processing", pytest.approx(0.05))]
    (row,) = _rows(settings)
    assert row["status"] == "done"
    assert row["started_at"] <= row["finished_at"]
    assert client.get(f"/analyses/{analysis_id}").json()["status"] == "done"


def test_ca10_capture_fps_prevails_over_file_fps(client: TestClient, mp4_video: Path) -> None:
    """CA10, R8 : fichier à 30 i/s déclaré à 240 i/s ; la durée réelle utilise 240."""
    analysis_id = _post(client, mp4_video, capture_fps="240").json()["id"]

    listed = client.get("/analyses").json()
    assert listed[0]["id"] == analysis_id
    assert listed[0]["durationS"] == pytest.approx(MP4_FRAMES / 240.0, abs=1e-3)
    video = client.get(f"/analyses/{analysis_id}").json()["video"]
    assert video["captureFps"] == 240.0
    assert video["fileFps"] == pytest.approx(30.0)


def test_done_analysis_metadata_is_stored_in_sqlite(
    client: TestClient, settings: Settings, mp4_video: Path
) -> None:
    """§7.3 : la ligne garde cadence, images, latéralité, KPI et qualité ; jamais le nom envoyé."""
    _post(client, mp4_video, filename="../../Marie Dupont.mp4")

    (row,) = _rows(settings)
    assert row["capture_fps"] == 240.0
    assert row["file_fps"] == pytest.approx(30.0)
    assert row["frames"] == MP4_FRAMES
    assert row["handedness"] == "right"
    assert '"turns": 3' in row["kpis"]
    assert '"reliableRatio"' in row["quality"]
    assert row["video_path"] == f"{row['id']}/video.mp4"
    assert "Marie" not in " ".join(str(v) for v in tuple(row))


def test_uploaded_name_never_reaches_disk(
    client: TestClient, settings: Settings, mp4_video: Path
) -> None:
    """§8 : fichier enregistré sous un nom généré ; un nom piégé n'écrit rien hors de
    `data/<id>/`."""
    analysis_id = _post(client, mp4_video, filename="../../evil.mp4").json()["id"]

    tmp_root = settings.data_dir.parent
    assert not list(tmp_root.rglob("evil*"))
    assert sorted(p.name for p in (settings.data_dir / analysis_id).iterdir()) == [
        "landmarks.json",
        "series.json",
        "summary.json",
        "video.mp4",
    ]


def test_mov_is_accepted_and_stored_as_mov(
    client: TestClient, settings: Settings, mp4_video: Path
) -> None:
    analysis_id = _post(
        client, mp4_video, filename="LANCER.MOV", content_type="video/quicktime"
    ).json()["id"]

    assert (settings.data_dir / analysis_id / "video.mov").is_file()


# --- erreurs d'envoi : 400, 413, 415 ------------------------------------------------------------


@pytest.mark.parametrize("capture_fps", [None, "0", "-240", "abc", "nan", "inf", "5000"])
def test_invalid_capture_fps_is_400(
    client: TestClient, settings: Settings, mp4_video: Path, capture_fps: str | None
) -> None:
    """R8 : la cadence de capture est obligatoire, finie et > 0 ; aucune analyse n'est créée."""
    response = _post(client, mp4_video, capture_fps=capture_fps)

    assert response.status_code == 400
    assert "detail" in response.json()
    assert _rows(settings) == []


def test_missing_video_is_400(client: TestClient, settings: Settings) -> None:
    response = _post(client, None)

    assert response.status_code == 400
    assert _rows(settings) == []


def test_left_handed_is_400_until_supported(
    client: TestClient, settings: Settings, mp4_video: Path
) -> None:
    response = _post(client, mp4_video, handedness="left")

    assert response.status_code == 400
    assert "gaucher" in response.json()["detail"]
    assert _rows(settings) == []


def test_unknown_handedness_is_400(client: TestClient, mp4_video: Path) -> None:
    assert _post(client, mp4_video, handedness="ambidextre").status_code == 400


def test_ca2_text_file_is_415_and_creates_nothing(
    client: TestClient, settings: Settings, tmp_path: Path
) -> None:
    """CA2, R7 : un `.txt` donne 415 ; ni ligne en base, ni dossier."""
    note = tmp_path / "note.txt"
    note.write_text("pas une vidéo")

    response = _post(client, note, filename="note.txt", content_type="text/plain")

    assert response.status_code == 415
    assert "MP4 ou MOV" in response.json()["detail"]
    assert _rows(settings) == []
    assert _analysis_dirs(settings) == []


def test_text_renamed_mp4_is_415(client: TestClient, settings: Settings, tmp_path: Path) -> None:
    """R7, §8 : l'extension ne suffit pas, le contenu doit être un conteneur MP4 ou MOV."""
    fake = tmp_path / "faux.mp4"
    fake.write_text("pas une vidéo, malgré l'extension" * 10)

    assert _post(client, fake).status_code == 415
    assert _analysis_dirs(settings) == []


def test_avi_renamed_mp4_is_415(
    client: TestClient, settings: Settings, synthetic_video: Path
) -> None:
    """R7 : un AVI lisible par OpenCV mais renommé `.mp4` n'est ni MP4 ni MOV → 415."""
    assert _post(client, synthetic_video, filename="lancer.mp4").status_code == 415
    assert _rows(settings) == []


def test_unreadable_mp4_container_is_415(
    client: TestClient, settings: Settings, mp4_video: Path, tmp_path: Path
) -> None:
    """§8 : en-tête MP4 valide mais contenu tronqué → lecture d'essai OpenCV en échec → 415."""
    truncated = tmp_path / "tronque.mp4"
    truncated.write_bytes(mp4_video.read_bytes()[:64])

    assert _post(client, truncated).status_code == 415
    assert _rows(settings) == []
    assert _analysis_dirs(settings) == []


def test_too_large_file_is_413(
    make_client: ClientFactory, settings: Settings, tmp_path: Path
) -> None:
    """R7 : au-delà de la taille maximale (abaissée pour le test), 413 et rien de conservé."""
    big = write_mp4(tmp_path / "gros.mp4", frames=400)
    assert big.stat().st_size > 1024
    small_settings = Settings(**{**settings.__dict__, "max_upload_bytes": 1024})
    client = TestClient(_app_with(small_settings))

    with client:
        response = _post(client, big)

    assert response.status_code == 413
    assert _rows(small_settings) == []
    assert _analysis_dirs(small_settings) == []


def test_more_than_30_real_seconds_is_413(
    client: TestClient, settings: Settings, mp4_video: Path
) -> None:
    """R7, R8 : 40 images déclarées à 1 i/s font 40 s réelles (> 30 s) → 413."""
    response = _post(client, mp4_video, capture_fps="1")

    assert response.status_code == 413
    assert "30 s" in response.json()["detail"]
    assert _rows(settings) == []
    assert _analysis_dirs(settings) == []


def _app_with(settings: Settings) -> Any:
    from hammer.api.main import create_app

    return create_app(settings, pose_loader=fake_pose_loader)


# --- GET /analyses/{id}, séries, liste ----------------------------------------------------------


@pytest.mark.parametrize(
    "analysis_id",
    ["0193f2c4-7b1e-7c3a-9d2e-5f8a1b2c3d4e", "pas-un-uuid", "..", "%2e%2e%2fhammer.db"],
)
def test_unknown_or_malformed_id_is_404(client: TestClient, analysis_id: str) -> None:
    for suffix in ("", "/series", "/landmarks", "/video"):
        assert client.get(f"/analyses/{analysis_id}{suffix}").status_code == 404


@pytest.mark.parametrize("analysis_id", ["0193f2c4-7b1e-7c3a-9d2e-5f8a1b2c3d4e", "pas-un-uuid"])
def test_unknown_video_is_404_from_the_route(client: TestClient, analysis_id: str) -> None:
    """T12 : le 404 vient de la route `/video`, et non d'une route absente (« Not Found »).
    (`..` et `%2e%2e…` sont normalisés avant le routage : aucun message propre à vérifier.)"""
    response = client.get(f"/analyses/{analysis_id}/video")

    assert response.status_code == 404
    assert response.json() == {"detail": "Analyse introuvable"}


def test_series_and_landmarks_are_409_before_done(
    client: TestClient, settings: Settings, mp4_video: Path
) -> None:
    """§7.2 : séries demandées avant la fin → 409 (conflit avec l'état actuel)."""
    store = AnalysisStore(settings.database_path)
    analysis_id = "0193f2c4-7b1e-7c3a-9d2e-5f8a1b2c3d4e"
    (settings.data_dir / analysis_id).mkdir(parents=True)
    store.create(analysis_id, "x/video.mp4", 240.0, 30.0, 40, "right", {})

    for suffix in ("/series", "/landmarks"):
        assert client.get(f"/analyses/{analysis_id}{suffix}").status_code == 409
    queued = client.get(f"/analyses/{analysis_id}").json()
    assert queued["status"] == "queued"
    assert queued["progress"] == 0.0
    assert queued["kpis"] is None
    assert queued["quality"] is None
    assert queued["video"]["durationS"] == pytest.approx(40 / 240.0, abs=1e-3)


def test_series_and_landmarks_after_done(client: TestClient, mp4_video: Path) -> None:
    analysis_id = _post(client, mp4_video).json()["id"]

    series = client.get(f"/analyses/{analysis_id}/series")
    landmarks = client.get(f"/analyses/{analysis_id}/landmarks")

    assert series.status_code == 200
    assert series.headers["content-type"].startswith("application/json")
    assert series.json()["units"]["handsSpeed"] == "m/s"
    assert set(series.json()["interpolated"]) == {"handsSpeed", "radius", "rightFootHeight"}
    assert landmarks.status_code == 200
    assert landmarks.json()["captureFps"] == 240.0


# --- GET /analyses/{id}/video (T12) : lecture avec `Range` --------------------------------------


def test_video_is_served_whole_with_accept_ranges(client: TestClient, mp4_video: Path) -> None:
    """§7.2 : 200 sans `Range`, tous les octets, et l'annonce que les plages sont acceptées."""
    analysis_id = _post(client, mp4_video).json()["id"]

    response = client.get(f"/analyses/{analysis_id}/video")

    assert response.status_code == 200
    assert response.headers["content-type"] == "video/mp4"
    assert response.headers["accept-ranges"] == "bytes"
    assert response.content == mp4_video.read_bytes()


def test_video_range_gives_206_with_content_range(client: TestClient, mp4_video: Path) -> None:
    """§7.2 : le lecteur du navigateur demande des plages ; 206 et `Content-Range`."""
    analysis_id = _post(client, mp4_video).json()["id"]
    whole = mp4_video.read_bytes()

    first = client.get(f"/analyses/{analysis_id}/video", headers={"Range": "bytes=0-99"})
    rest = client.get(f"/analyses/{analysis_id}/video", headers={"Range": "bytes=100-"})

    assert first.status_code == 206
    assert first.headers["content-range"] == f"bytes 0-99/{len(whole)}"
    assert first.content == whole[:100]
    assert rest.status_code == 206
    assert rest.headers["content-range"] == f"bytes 100-{len(whole) - 1}/{len(whole)}"
    assert rest.content == whole[100:]


def test_video_range_beyond_file_is_416(client: TestClient, mp4_video: Path) -> None:
    """Plage hors du fichier : 416 (Starlette), précisé au cadrage §7.2 (T12)."""
    analysis_id = _post(client, mp4_video).json()["id"]
    size = mp4_video.stat().st_size

    response = client.get(
        f"/analyses/{analysis_id}/video", headers={"Range": f"bytes={size + 10}-"}
    )

    assert response.status_code == 416


def test_mov_video_is_served_as_quicktime(client: TestClient, mp4_video: Path) -> None:
    analysis_id = _post(
        client, mp4_video, filename="LANCER.MOV", content_type="video/quicktime"
    ).json()["id"]

    response = client.get(f"/analyses/{analysis_id}/video")

    assert response.status_code == 200
    assert response.headers["content-type"] == "video/quicktime"


def test_video_is_served_whatever_the_status(
    make_client: ClientFactory, settings: Settings, mp4_video: Path
) -> None:
    """Vidéo servie dès l'envoi et après un échec : pas de 409, contrairement aux séries."""

    def broken_loader(video: Path, capture_fps: float) -> LoadedPose:
        raise RuntimeError("pose impossible")

    client = make_client(broken_loader)
    failed_id = _post(client, mp4_video).json()["id"]
    store = AnalysisStore(settings.database_path)
    queued_id = "0193f2c4-7b1e-7c3a-9d2e-5f8a1b2c3d4e"
    (settings.data_dir / queued_id).mkdir(parents=True)
    (settings.data_dir / queued_id / "video.mp4").write_bytes(mp4_video.read_bytes())
    store.create(queued_id, f"{queued_id}/video.mp4", 240.0, 30.0, 40, "right", {})

    assert client.get(f"/analyses/{failed_id}").json()["status"] == "failed"
    assert client.get(f"/analyses/{failed_id}/video").status_code == 200
    assert client.get(f"/analyses/{queued_id}/video").status_code == 200


def test_missing_video_file_is_404(client: TestClient, settings: Settings, mp4_video: Path) -> None:
    analysis_id = _post(client, mp4_video).json()["id"]
    (settings.data_dir / analysis_id / "video.mp4").unlink()

    response = client.get(f"/analyses/{analysis_id}/video")

    assert response.status_code == 404
    assert response.json() == {"detail": "Vidéo introuvable"}


def test_list_is_most_recent_first_and_limited(client: TestClient, mp4_video: Path) -> None:
    ids = [_post(client, mp4_video).json()["id"] for _ in range(3)]

    listed = client.get("/analyses").json()
    assert [a["id"] for a in listed] == ids[::-1]
    assert set(listed[0]) == {"id", "status", "createdAt", "durationS"}
    assert [a["id"] for a in client.get("/analyses?limit=2").json()] == ids[:0:-1]
    assert client.get("/analyses?limit=0").status_code == 400
    assert client.get("/analyses?limit=101").status_code == 400


# --- échecs, redémarrage, une analyse à la fois -------------------------------------------------


def test_failed_analysis_has_readable_error_and_keeps_video(
    make_client: ClientFactory, settings: Settings, mp4_video: Path
) -> None:
    """R4 : un échec donne `failed` avec un message lisible, sans chemin absolu ; la vidéo reste."""

    def broken_loader(video: Path, capture_fps: float) -> LoadedPose:
        raise RuntimeError(f"plantage dans {video}")

    client = make_client(broken_loader)
    analysis_id = _post(client, mp4_video).json()["id"]

    analysis = client.get(f"/analyses/{analysis_id}").json()
    assert analysis["status"] == "failed"
    assert analysis["error"]
    assert str(settings.data_dir) not in analysis["error"]
    assert client.get(f"/analyses/{analysis_id}/series").status_code == 409
    assert sorted(p.name for p in (settings.data_dir / analysis_id).iterdir()) == ["video.mp4"]


def test_missing_model_without_loader_fails_with_message(
    make_client: ClientFactory, settings: Settings, mp4_video: Path
) -> None:
    """Sans pose injectée, l'API lance MediaPipe avec le modèle de `DATA_DIR` ; absent → failed."""
    client = make_client(None)
    analysis_id = _post(client, mp4_video).json()["id"]

    analysis = client.get(f"/analyses/{analysis_id}").json()
    assert analysis["status"] == "failed"
    assert "modèle MediaPipe introuvable" in analysis["error"]
    # Relecture T10 (B1) : chemin relatif à `data/`, jamais le chemin absolu du serveur.
    assert str(settings.data_dir) not in analysis["error"]
    assert "data/models/absent.task" in analysis["error"]


def test_restart_marks_interrupted_analyses_failed(
    make_client: ClientFactory, settings: Settings
) -> None:
    """§7.1 : une tâche de fond meurt avec le serveur ; au démarrage, `queued` et `processing`
    passent en `failed` avec un message explicite. `done` ne bouge pas."""
    settings.data_dir.mkdir(parents=True)
    store = AnalysisStore(settings.database_path)
    store.init_db()
    ids = [
        "0193f2c4-7b1e-7c3a-9d2e-5f8a1b2c3d4a",
        "0193f2c4-7b1e-7c3a-9d2e-5f8a1b2c3d4b",
        "0193f2c4-7b1e-7c3a-9d2e-5f8a1b2c3d4c",
    ]
    for analysis_id in ids:
        store.create(analysis_id, f"{analysis_id}/video.mp4", 240.0, 30.0, 40, "right", {})
    assert store.mark_processing(ids[1])
    assert store.mark_processing(ids[2])
    assert store.mark_done(ids[2], {"turns": 0}, {"confidence": "low"})

    make_client(fake_pose_loader)

    statuses = {row["id"]: (row["status"], row["error"]) for row in _rows(settings)}
    assert statuses[ids[0]][0] == "failed"
    assert statuses[ids[1]][0] == "failed"
    assert "redémarrage" in (statuses[ids[1]][1] or "")
    assert statuses[ids[2]] == ("done", None)


def test_store_refuses_backward_transitions(settings: Settings) -> None:
    """R4 : un seul statut à la fois, sans retour en arrière."""
    settings.data_dir.mkdir(parents=True)
    store = AnalysisStore(settings.database_path)
    store.init_db()
    analysis_id = "0193f2c4-7b1e-7c3a-9d2e-5f8a1b2c3d4e"
    store.create(analysis_id, f"{analysis_id}/video.mp4", 240.0, 30.0, 40, "right", {})

    assert not store.mark_done(analysis_id, {}, {})  # queued → done interdit
    assert store.mark_processing(analysis_id)
    assert not store.mark_processing(analysis_id)
    assert store.mark_done(analysis_id, {}, {})
    assert not store.mark_failed(analysis_id, "trop tard")
    assert not store.set_progress(analysis_id, 0.5)
    assert store.get(analysis_id)["status"] == "done"  # type: ignore[index]


def test_one_analysis_at_a_time(settings: Settings, mp4_video: Path) -> None:
    """§7.1 : deux tâches de fond lancées ensemble ne se chevauchent jamais ; la seconde attend
    en `queued`."""
    settings.data_dir.mkdir(parents=True)
    store = AnalysisStore(settings.database_path)
    store.init_db()
    ids = ["0193f2c4-7b1e-7c3a-9d2e-5f8a1b2c3d4a", "0193f2c4-7b1e-7c3a-9d2e-5f8a1b2c3d4b"]
    for analysis_id in ids:
        folder = settings.data_dir / analysis_id
        folder.mkdir()
        (folder / "video.mp4").write_bytes(mp4_video.read_bytes())
        store.create(analysis_id, f"{analysis_id}/video.mp4", 240.0, 30.0, 40, "right", {})

    events: list[str] = []
    statuses_while_running: list[list[str]] = []

    def slow_loader(video: Path, capture_fps: float) -> LoadedPose:
        events.append("start")
        statuses_while_running.append(sorted(row["status"] for row in _rows(settings)))
        time.sleep(0.2)
        events.append("end")
        return fake_pose_loader(video, capture_fps)

    threads = [
        threading.Thread(target=worker.process_analysis, args=(i, settings, store, slow_loader))
        for i in ids
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert events == ["start", "end", "start", "end"]
    assert statuses_while_running[0] == ["processing", "queued"]
    assert [store.get(i)["status"] for i in ids] == ["done", "done"]  # type: ignore[index]


# --- CORS ---------------------------------------------------------------------------------------


def test_cors_allows_only_front_origin(client: TestClient) -> None:
    """§8 : CORS limité à l'origine du front ; `Location` exposé au navigateur."""
    allowed = client.options(
        "/analyses",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"},
    )
    other = client.options(
        "/analyses",
        headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "POST"},
    )

    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "access-control-allow-origin" not in other.headers


# --- observabilité ------------------------------------------------------------------------------


def test_json_log_lines_reach_the_server_output(
    client: TestClient, mp4_video: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """§8 : une ligne JSON par étape et par analyse, visible dans la sortie du serveur (uvicorn ne
    configure que ses propres loggers : `hammer.api` doit avoir son handler, niveau `LOG_LEVEL`)."""
    analysis_id = _post(client, mp4_video).json()["id"]

    lines = [
        json.loads(line)
        for line in capsys.readouterr().err.splitlines()
        if line.startswith("{") and analysis_id in line
    ]
    assert [line["event"] for line in lines] == ["processing", "pose", "metrics", "writing", "done"]
    assert {"totalS", "reliableRatio", "longestGapMs"} <= set(lines[-1])


# --- relecture T10 ------------------------------------------------------------------------------


def _queued_rows(
    settings: Settings, mp4_video: Path, count: int
) -> tuple[AnalysisStore, list[str]]:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    store = AnalysisStore(settings.database_path)
    store.init_db()
    ids = [f"0193f2c4-7b1e-7c3a-9d2e-5f8a1b2c3d4{i}" for i in range(count)]
    for analysis_id in ids:
        folder = settings.data_dir / analysis_id
        folder.mkdir()
        (folder / "video.mp4").write_bytes(mp4_video.read_bytes())
        store.create(analysis_id, f"{analysis_id}/video.mp4", 240.0, 30.0, 40, "right", {})
    return store, ids


def test_waiting_analyses_hold_no_thread_and_run_in_arrival_order(
    settings: Settings, mp4_video: Path
) -> None:
    """Relecture T10 (M1) : une analyse en file n'occupe pas de thread du pool (40 au plus,
    partagé avec les GET) ; elles passent une à une, dans l'ordre d'arrivée."""
    store, ids = _queued_rows(settings, mp4_video, 4)
    order: list[str] = []

    def slow_loader(video: Path, capture_fps: float) -> LoadedPose:
        order.append(video.parent.name)
        time.sleep(0.15)
        return fake_pose_loader(video, capture_fps)

    async def scenario() -> int:
        limiter = anyio.CapacityLimiter(1)
        peak = 0
        async with anyio.create_task_group() as group:
            for analysis_id in ids:
                group.start_soon(
                    worker.process_queued, limiter, analysis_id, settings, store, slow_loader
                )
                await anyio.sleep(0.01)  # ordre d'arrivée déterministe
            while any(store.get(i)["status"] != "done" for i in ids):  # type: ignore[index]
                pool = anyio.to_thread.current_default_thread_limiter()
                peak = max(peak, int(pool.borrowed_tokens))
                await anyio.sleep(0.02)
        return peak

    peak = anyio.run(scenario)

    assert peak == 1
    assert order == ids


def test_save_upload_stops_copy_beyond_max_bytes(tmp_path: Path) -> None:
    """Relecture T10 (M2) : la limite exacte s'applique pendant la copie, bloc par bloc."""
    upload = UploadFile(file=io.BytesIO(b"\0\0\0\x1cftyp" + b"x" * 2000), filename="a.mp4")

    with pytest.raises(UploadRejected) as rejected:
        anyio.run(save_upload, upload, tmp_path / "video.mp4", 1024)

    assert rejected.value.status_code == 413


def test_file_just_under_limit_is_accepted_despite_form_overhead(
    settings: Settings, mp4_video: Path
) -> None:
    """Relecture T10 (M3) : `Content-Length` compte aussi les champs et séparateurs du formulaire ;
    le contrôle précoce garde une marge, la limite exacte est celle du fichier."""
    size = mp4_video.stat().st_size
    tight = Settings(**{**settings.__dict__, "max_upload_bytes": size + 16})

    with TestClient(_app_with(tight)) as client:
        response = _post(client, mp4_video)

    assert response.status_code == 202


def test_failure_after_run_still_marks_failed(
    client: TestClient, settings: Settings, mp4_video: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Relecture T10 (B2) : toute erreur après `processing` (synthèse incomplète, SQLite) donne
    `failed`, jamais une ligne bloquée en `processing` que le front suivrait sans fin."""

    class Incomplete:
        summary: dict[str, Any] = {}

    monkeypatch.setattr(worker, "run_analysis", lambda *a, **k: Incomplete())

    analysis_id = _post(client, mp4_video).json()["id"]

    analysis = client.get(f"/analyses/{analysis_id}").json()
    assert analysis["status"] == "failed"
    assert analysis["error"] == "erreur interne pendant l'analyse (KeyError)"
