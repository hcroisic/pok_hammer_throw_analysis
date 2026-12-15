"""Analyses T09 sur les caches de `t09_rejeu.py extract` (outil hors pipeline, mode PRODUIRE).

Depuis `apps/api` (les chemins `NPZ` et `REF` sont ceux de `data/t09/` et de
`tests/fixtures/reference/`) :

    uv run python scripts/t09_analyses.py delta NPZ --reference REF
    uv run python scripts/t09_analyses.py durees REF [REF ...]
    uv run python scripts/t09_analyses.py balayage --cas NPZ=REF [--cas NPZ=REF ...]
    uv run python scripts/t09_analyses.py masquage NPZ [NPZ ...] [--seed 0]
    uv run python scripts/t09_analyses.py poignets NPZ --reference REF
    uv run python scripts/t09_analyses.py reconstruction NPZ --reference REF \
        [--local-s 0.10] [--gap-s 0.10]

- `delta` : métriques par tour détectées (T07c) contre les mêmes métriques calculées sur le
  repérage manuel, avec la règle de clôture de H12 (le tour k est le cycle de points bas qui
  contient le lever k ; Δ_k = point bas de clôture − pose).
- `durees` : distributions manuelles (appui simple, double appui, tour, point bas → lever).
- `balayage` : sensibilité de chaque seuil provisoire de T09, les autres restant gelés.
- `masquage` : erreur de la spline (R2) sur des trous artificiels de 20 à 200 ms, sur des passages
  bien suivis (visibilité > 0,9) ; référence = MediaPipe brut. `--repere monde` : cm dans le
  repère monde de MediaPipe, **centré sur le milieu des hanches** (erreur relative au bassin) ;
  `--repere image` : pixels et % de tibia, les coordonnées que T07 utilise pour dater.
- `poignets` : condition du go conditionnel (au moins un poignet fiable à partir du 1er tour).
- `reconstruction` : erreur de P_m reconstruit depuis un seul poignet et l'écart moyen (R1).

Rien n'est écrit sur disque : tout est imprimé.
"""

import argparse
import json
import math
import sys
import zlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from t09_rejeu import TARGET_S, Cached, _clean, _load, _match

from hammer.pipeline.cleaning import fix_left_right_swaps, mark_missing
from hammer.pipeline.config import INTERP_MIN_ISLAND_S
from hammer.pipeline.events import (
    LowPointDetectionResult,
    SupportDetectionResult,
    TurnDetectionResult,
    TurnMetrics,
    detect_hand_low_points,
    detect_single_support_phases,
    detect_turns,
)
from hammer.pipeline.interpolation import interpolate_short_gaps

LEFT_WRIST, RIGHT_WRIST = 15, 16
KNEES, ANKLES = (25, 26), (27, 28)
MATCH_WINDOW_S = 0.10  # appariement d'un tour détecté à un tour manuel, par le lever


# --- repérage manuel -----------------------------------------------------------------------


@dataclass(frozen=True)
class ManualTurn:
    liftoff: int
    touchdown: int | None
    start_pb: int | None
    end_pb: int | None
    next_liftoff: int | None


def _read_reference(path: Path, cached: Cached | None = None) -> dict[str, Any]:
    if not path.is_file():
        raise SystemExit(f"erreur : référence introuvable : {path}")
    doc: dict[str, Any] = json.loads(path.read_text())
    if cached is not None:
        ref_fps = doc.get("capture_fps")
        if ref_fps is None or not math.isclose(float(ref_fps), cached.source_fps):
            print(f"ATTENTION : cadence de {path.name} ({ref_fps}) ≠ cache ({cached.source_fps:g})")
        if doc.get("video") != cached.video:
            print(f"ATTENTION : {path.name} décrit « {doc.get('video')} », pas « {cached.video} »")
    return doc


def manual_turns(doc: dict[str, Any]) -> list[ManualTurn]:
    """Tours manuels : lever k, pose suivante, points bas qui encadrent le lever (H12)."""
    feet = doc.get("right_foot", [])
    lows = sorted(doc.get("hand_low_points", []))
    liftoffs = [s["takeoff"] for s in feet if s.get("takeoff") is not None]
    touchdowns = [s["touchdown"] for s in feet if s.get("touchdown") is not None]
    turns: list[ManualTurn] = []
    for k, lift in enumerate(liftoffs):
        next_lift = liftoffs[k + 1] if k + 1 < len(liftoffs) else None
        # la pose du tour k est entre son lever et le lever suivant ; sinon elle manque
        after = [td for td in touchdowns if td > lift and (next_lift is None or td < next_lift)]
        before_pb = [pb for pb in lows if pb <= lift]
        after_pb = [pb for pb in lows if pb > lift]
        turns.append(
            ManualTurn(
                liftoff=lift,
                touchdown=after[0] if after else None,
                start_pb=before_pb[-1] if before_pb else None,
                end_pb=after_pb[0] if after_pb else None,
                next_liftoff=next_lift,
            )
        )
    return turns


def _sec(a: int | None, b: int | None, fps: float) -> float | None:
    return None if a is None or b is None else (b - a) / fps


@dataclass(frozen=True)
class TurnValues:
    duration_s: float | None
    single_s: float | None
    double_s: float | None
    delta_s: float | None


def manual_values(turn: ManualTurn, fps: float) -> TurnValues:
    return TurnValues(
        duration_s=_sec(turn.start_pb, turn.end_pb, fps),
        single_s=_sec(turn.liftoff, turn.touchdown, fps),
        double_s=_sec(turn.touchdown, turn.next_liftoff, fps),
        delta_s=_sec(turn.touchdown, turn.end_pb, fps),
    )


# --- chaîne de détection paramétrable ------------------------------------------------------


@dataclass(frozen=True)
class Chain:
    supports: SupportDetectionResult
    lows: LowPointDetectionResult
    turns: TurnDetectionResult


def run_chain(
    cached: Cached,
    cleaned: tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.bool_]],
    support_kw: dict[str, float] | None = None,
    low_kw: dict[str, float] | None = None,
    turn_kw: dict[str, float] | None = None,
) -> Chain:
    image, t, interp = cleaned
    supports = detect_single_support_phases(
        image, t, interp, cached.image_size, **(support_kw or {})
    )
    lows = detect_hand_low_points(image, t, interp, cached.image_size, **(low_kw or {}))
    turns = detect_turns(supports, lows, image, t, interp, **(turn_kw or {}))
    return Chain(supports, lows, turns)


def match_turn(chain: Chain, liftoff: int, fps: float) -> TurnMetrics | None:
    """Tour détecté dont le lever est le plus proche du lever manuel, à ± MATCH_WINDOW_S."""
    best: TurnMetrics | None = None
    best_gap = MATCH_WINDOW_S + 1e-9
    for k in chain.turns.turns:
        sp = k.support_phase
        if sp is None or sp.liftoff_frame is None:
            continue
        gap = abs(sp.liftoff_frame - liftoff) / fps
        if gap <= best_gap:
            best, best_gap = k, gap
    return best


def _ms(x: float | None) -> str:
    return "—" if x is None else f"{x * 1000:+6.1f}"


def _val(x: float | None) -> str:
    return "—" if x is None else f"{x:.3f}"


# --- delta ---------------------------------------------------------------------------------


def run_delta(npz: Path, reference: Path) -> int:
    cached = _load(npz, 1)
    chain = run_chain(cached, _clean(cached.pose))
    doc = _read_reference(reference, cached)
    fps = cached.capture_fps
    print(f"{npz.name} contre {reference.name} (règle de clôture H12) ; écarts détecté − manuel")
    print(
        "tour | lever man/dét | T_k man  dét   écart | t_simple man dét | t_double man dét |"
        " Δ_k man  dét   écart (ms)"
    )
    for mt in manual_turns(doc):
        man = manual_values(mt, fps)
        det_turn = match_turn(chain, mt.liftoff, fps)
        if det_turn is None:
            print(f"     | {mt.liftoff:5d} / —    | tour non retrouvé")
            continue
        d = TurnValues(
            det_turn.duration_s,
            det_turn.single_support_s,
            det_turn.double_support_s,
            det_turn.delta_s,
        )

        def err(a: float | None, b: float | None) -> str:
            return "—" if a is None or b is None else f"{(b - a) * 1000:+6.1f}"

        lift_det = det_turn.support_phase.liftoff_frame if det_turn.support_phase else None
        print(
            f"{det_turn.turn_index:4d} | {mt.liftoff:5d} / {lift_det!s:5} | "
            f"{_val(man.duration_s)} {_val(d.duration_s)} {err(man.duration_s, d.duration_s)} | "
            f"{_val(man.single_s)} {_val(d.single_s)} | {_val(man.double_s)} {_val(d.double_s)} | "
            f"{_val(man.delta_s)} {_val(d.delta_s)} {err(man.delta_s, d.delta_s)}"
        )
    return 0


# --- durees --------------------------------------------------------------------------------


def run_durees(references: Sequence[Path]) -> int:
    print("Durées manuelles (s) : appui simple | double appui | tour (PB → PB) | PB → lever")
    for ref in references:
        doc = _read_reference(ref)
        fps = float(doc["capture_fps"])
        turns = manual_turns(doc)
        single = [manual_values(t, fps).single_s for t in turns]
        double = [manual_values(t, fps).double_s for t in turns]
        tour = [manual_values(t, fps).duration_s for t in turns]
        entry = [_sec(t.start_pb, t.liftoff, fps) for t in turns]
        print(
            f"  {ref.name}\n    simple {[_val(x) for x in single]}  double "
            f"{[_val(x) for x in double]}\n    tour {[_val(x) for x in tour]}  PB→lever "
            f"{[_val(x) for x in entry]}"
        )
    return 0


# --- balayage ------------------------------------------------------------------------------


SWEEPS: dict[str, tuple[str, str, list[float]]] = {
    # nom affiché : (étage, argument, valeurs) ; la valeur gelée figure dans chaque liste
    "LOW_POINT_MIN_PROMINENCE_TIBIA": (
        "low",
        "min_prominence_tibia",
        [0.06, 0.08, 0.10, 0.12, 0.15, 0.18, 0.20, 0.25, 0.30],
    ),
    "LOW_POINT_MAX_OFFSET_DRIFT_TIBIA": (
        "low",
        "max_offset_drift_tibia",
        [0.03, 0.05, 0.08, 0.10, 0.15, 0.20, 0.30, 10.0],
    ),
    "SUPPORT_FLANK_SLOPE_THRESHOLD_TIBIA_PER_S": (
        "support",
        "flank_slope_threshold",
        [0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0],
    ),
    "SUPPORT_FLANK_LOOKAHEAD_S": (
        "support",
        "flank_lookahead_s",
        [0.0, 0.01, 0.02, 0.03, 0.04, 0.06],
    ),
    "TURN_MAX_SINGLE_SUPPORT_S": (
        "turn",
        "max_single_support_s",
        [0.40, 0.50, 0.65, 0.80, 1.00],
    ),
    "TURN_MAX_ENTRY_GAP_S": ("turn", "max_entry_gap_s", [0.40, 0.50, 0.60, 0.75, 0.90, 1.10]),
    "TURN_MAX_DURATION_S": ("turn", "max_turn_duration_s", [0.90, 1.00, 1.10, 1.30, 1.50, 1.80]),
}


def _score(chain: Chain, doc: dict[str, Any], cached: Cached) -> str:
    fps = cached.capture_fps
    feet = doc.get("right_foot", [])
    man_pose = [s["touchdown"] for s in feet if s.get("touchdown") is not None]
    man_lift = [s["takeoff"] for s in feet if s.get("takeoff") is not None]
    man_pb = list(doc.get("hand_low_points", []))
    det_pose = [p.touchdown_frame for p in chain.supports.phases if p.touchdown_frame is not None]
    det_lift = [p.liftoff_frame for p in chain.supports.phases if p.liftoff_frame is not None]
    det_pb = [lp.frame for lp in chain.lows.low_points]

    def summary(manual: list[int], detected: list[int], window_s: float) -> str:
        if not manual:
            return f"{'—':>13s}"
        ms = _match(manual, detected, fps, fps, window_s)
        errs = [abs(m.error_s) for m in ms if m.error_s is not None]
        extra = len(detected) - len(errs)
        med = f"{float(np.median(errs)) * 1000:4.1f}" if errs else "  — "
        return f"{len(errs)}/{len(manual)}+{extra} {med}ms"

    closed = sum(1 for k in chain.turns.turns if k.start_low_point and k.end_low_point)
    deltas: list[float] = []
    for mt in manual_turns(doc):
        man = manual_values(mt, fps).delta_s
        k = match_turn(chain, mt.liftoff, fps)
        if man is not None and k is not None and k.delta_s is not None:
            deltas.append(abs(k.delta_s - man))
    delta = f"{float(np.mean(deltas)) * 1000:5.1f}ms({len(deltas)})" if deltas else "     —   "
    within = sum(
        1
        for m in _match(man_pose, det_pose, fps, fps, MATCH_WINDOW_S)
        if m.error_s is not None and abs(m.error_s) <= TARGET_S + 1e-9
    )
    poses = summary(man_pose, det_pose, MATCH_WINDOW_S)
    levers = summary(man_lift, det_lift, MATCH_WINDOW_S)
    pbs = summary(man_pb, det_pb, MATCH_WINDOW_S)
    n_turns = len(chain.turns.turns)
    return (
        f"tours {n_turns} ({closed} fermés) | poses {poses} ({within} cible) | "
        f"levers {levers} | PB {pbs} | |ΔΔ| moy {delta}"
    )


def run_balayage(cases: Sequence[tuple[Path, Path]], only: str | None) -> int:
    loaded = []
    for npz, ref in cases:
        cached = _load(npz, 1)
        loaded.append(
            (
                npz.stem.removesuffix("_pose"),
                cached,
                _clean(cached.pose),
                _read_reference(ref, cached),
            )
        )
    print("Format : retrouvés/manuels+détectés en trop, |écart| médian ; |ΔΔ| = |Δ_k dét − man|")
    for name, (stage, arg, values) in SWEEPS.items():
        if only and only != name:
            continue
        print(f"\n## {name}")
        for value in values:
            kw = {arg: value}
            for video, cached, cleaned, doc in loaded:
                chain = run_chain(
                    cached,
                    cleaned,
                    support_kw=kw if stage == "support" else None,
                    low_kw=kw if stage == "low" else None,
                    turn_kw=kw if stage == "turn" else None,
                )
                print(f"  {value:6g} | {video[:16]:16s} | {_score(chain, doc, cached)}")
    return 0


# --- masquage ------------------------------------------------------------------------------


GROUPS: dict[str, tuple[int, ...]] = {
    "poignets": (15, 16),
    "pieds": (27, 28, 29, 30, 31, 32),
    # pas les hanches : origine du repère monde, presque fixes par construction
    "épaules": (11, 12),
}
DURATIONS_MS = (20, 40, 60, 80, 100, 120, 150, 200)


def _tibia_px(image_px: NDArray[np.float64], good: NDArray[np.bool_]) -> float:
    lengths = [
        np.linalg.norm(image_px[:, k] - image_px[:, a], axis=-1)[good[:, k] & good[:, a]]
        for k, a in zip(KNEES, ANKLES, strict=True)
    ]
    return float(np.median(np.concatenate(lengths)))


def run_masquage(
    npzs: Sequence[Path], seed: int, samples: int, min_visibility: float, repere: str
) -> int:
    unit = "cm" if repere == "monde" else "px"
    print(
        f"Erreur de la spline (R2) sur trous artificiels, repère {repere} "
        f"({'centré sur le milieu des hanches' if repere == 'monde' else 'pixels'}), référence = "
        f"MediaPipe brut ; visibilité > {min_visibility} ; {samples} tirages par durée, groupe et "
        f"vidéo (avec remise), graine {seed}"
    )
    results: dict[tuple[str, int], list[float]] = {}
    positions: dict[tuple[str, int], int] = {}
    tibias: list[float] = []
    for npz in npzs:
        cached = _load(npz, 1)
        video_key = zlib.crc32(cached.video.encode())
        fixed, _ = fix_left_right_swaps(cached.pose)
        t = fixed.timestamps
        world = mark_missing(fixed.world_positions, fixed.visibilities, t)
        good = np.all(np.isfinite(world), axis=-1) & (fixed.visibilities > min_visibility)
        if repere == "monde":
            coords = world * 100.0
        else:
            width, height = cached.image_size
            # x, y en pixels ; z mis à 0 (l'interpolation attend (N, K, 3), z ne compte pas)
            coords = np.zeros_like(fixed.image_positions)
            coords[:, :, 0] = fixed.image_positions[:, :, 0] * width
            coords[:, :, 1] = fixed.image_positions[:, :, 1] * height
            tibias.append(_tibia_px(coords, good))
        fps = cached.capture_fps
        # marge > INTERP_MIN_ISLAND_S : aucun îlot court ne vient agrandir le trou artificiel
        min_margin = math.ceil(INTERP_MIN_ISLAND_S * fps) + 1
        for i_group, (group, joints) in enumerate(GROUPS.items()):
            for dur_ms in DURATIONS_MS:
                # graine propre à chaque case (nom de vidéo, groupe, durée) : résultat
                # indépendant de l'ordre et du nombre des vidéos
                rng = np.random.default_rng([seed, video_key, i_group, dur_ms])
                # trou de n images : durée (dernière fiable → première après) = (n + 1) / fps
                n = max(1, round(dur_ms / 1000.0 * fps) - 1)
                margin = max(n, min_margin)
                window = 2 * margin + n
                starts_by_joint = {}
                for j in joints:
                    ok = good[:, j].astype(np.int64)
                    run = np.convolve(ok, np.ones(window, dtype=np.int64), "valid")
                    starts_by_joint[j] = np.flatnonzero(run == window)
                usable = [j for j in joints if starts_by_joint[j].size > 0]
                key = (group, dur_ms)
                positions[key] = positions.get(key, 0) + sum(
                    starts_by_joint[j].size for j in joints
                )
                errs: list[float] = []
                for _ in range(samples if usable else 0):
                    j = int(rng.choice(usable))
                    s = int(rng.choice(starts_by_joint[j])) + margin
                    seg = coords[:, j : j + 1, :].copy()
                    seg[~good[:, j]] = np.nan  # images non fiables : hors référence
                    original = seg[s : s + n].copy()
                    seg[s : s + n] = np.nan
                    filled, _ = interpolate_short_gaps(seg, t, max_gap_s=0.5)
                    if not np.all(np.isfinite(filled[s : s + n])):
                        continue
                    err = np.linalg.norm(filled[s : s + n, 0] - original[:, 0], axis=-1)
                    errs.append(float(np.max(err)))
                results.setdefault(key, []).extend(errs)

    header = "groupe   | " + " | ".join(f"{d:>4d} ms" for d in DURATIONS_MS)
    for label, q in (("médiane du max", 50.0), ("p90 du max", 90.0)):
        print(f"\n{header}   ({label}, {unit})")
        for group in GROUPS:
            cells = [
                f"{float(np.percentile(results[(group, d)], q)):6.2f}"
                if results.get((group, d))
                else "   —  "
                for d in DURATIONS_MS
            ]
            print(f"{group:8s} | " + " | ".join(cells))
    if tibias:
        tibia = float(np.median(tibias))
        print(f"\ntibia médian {tibia:.0f} px ; médiane du max en % de tibia :")
        for group in GROUPS:
            cells = [
                f"{100.0 * float(np.median(results[(group, d)])) / tibia:6.1f}"
                if results.get((group, d))
                else "   —  "
                for d in DURATIONS_MS
            ]
            print(f"{group:8s} | " + " | ".join(cells))
    print("\npositions de trou distinctes possibles (toutes vidéos) :")
    for group in GROUPS:
        counts = " | ".join(f"{positions.get((group, d), 0):6d}" for d in DURATIONS_MS)
        print(f"{group:8s} | {counts}")
    return 0


# --- poignets ------------------------------------------------------------------------------


def run_poignets(npz: Path, reference: Path) -> int:
    cached = _load(npz, 1)
    image, _, interpolated = _clean(cached.pose)
    finite = np.isfinite(image[:, :, 0]) & np.isfinite(image[:, :, 1])
    one = finite[:, LEFT_WRIST] | finite[:, RIGHT_WRIST]
    both = finite[:, LEFT_WRIST] & finite[:, RIGHT_WRIST]
    raw = (finite[:, LEFT_WRIST] & ~interpolated[:, LEFT_WRIST]) | (
        finite[:, RIGHT_WRIST] & ~interpolated[:, RIGHT_WRIST]
    )
    doc = _read_reference(reference, cached)
    turns = manual_turns(doc)
    feet = doc.get("right_foot", [])
    touchdowns = [s["touchdown"] for s in feet if s.get("touchdown") is not None]
    if not turns or not touchdowns:
        raise SystemExit(f"erreur : {reference.name} n'a ni lever ni pose du pied droit")
    last_td = max(touchdowns)
    lows = sorted(doc.get("hand_low_points", []))
    end = max([last_td, *lows])
    fps = cached.capture_fps
    print(f"{npz.name} : au moins un poignet fiable (chaîne T04 → T06b, interpolé compris)")

    def share(mask: NDArray[np.bool_], a: int, b: int) -> str:
        return f"{100.0 * float(np.mean(mask[a : b + 1])):5.1f} %"

    first_lift = turns[0].liftoff
    entry = turns[0].start_pb
    print(
        f"  depuis le 1er lever ({first_lift}) jusqu'à {end} : {share(one, first_lift, end)}"
        f" (sans interpolation : {share(raw, first_lift, end)} ; deux poignets : "
        f"{share(both, first_lift, end)})"
    )
    if entry is not None:
        print(
            f"  depuis le point bas d'entrée ({entry}) : {share(one, entry, end)}"
            f" (sans interpolation : {share(raw, entry, end)})"
        )
    if end != last_td:
        print(
            f"  depuis le 1er lever jusqu'à la dernière pose ({last_td}) : "
            f"{share(one, first_lift, last_td)}"
        )
    half = round(0.10 * fps)
    if lows:
        mask = np.zeros_like(one)
        for pb in lows:
            mask[max(0, pb - half) : pb + half + 1] = True
        print(f"  à ± 0,1 s des points bas manuels : {100.0 * float(np.mean(one[mask])):5.1f} %")
    print("  condition du go conditionnel : ≥ 80 %")
    return 0


# --- reconstruction de P_m depuis un seul poignet -----------------------------------------


def run_reconstruction(npz: Path, reference: Path, local_s: float, gap_s: float) -> int:
    """Erreur de P_m reconstruit depuis un seul poignet + écart moyen (R1), en repère monde.

    Sur les images où les deux poignets sont fiables (après T04) : P_m = (G + D) / 2 ; depuis un
    seul poignet, P_m ≈ G + d̄ / 2 (ou D − d̄ / 2), avec d = D − G. L'erreur **par image sur P_m**
    vaut |d − d̄| / 2, que l'on reconstruise depuis G ou depuis D.

    R1 ne reconstruit qu'au-delà d'un trou de `gap_s` (100 ms, R2) : l'image i est alors au moins à
    `gap_s / 2` de la plus proche image vue des deux côtés. On simule ce cas en calculant d̄ sans les
    images à moins de `gap_s / 2` de i :
    - « global » : toutes les autres images de la fenêtre ;
    - « local » : les images entre `gap_s / 2` et `gap_s / 2 + local_s` de i.
    Fenêtre : du point bas d'entrée (sinon du 1er lever) au dernier point bas ou à la dernière pose.
    """
    cached = _load(npz, 1)
    fixed, _ = fix_left_right_swaps(cached.pose)
    t = fixed.timestamps
    world = mark_missing(fixed.world_positions, fixed.visibilities, t)
    doc = _read_reference(reference, cached)
    turns = manual_turns(doc)
    feet = doc.get("right_foot", [])
    touchdowns = [s["touchdown"] for s in feet if s.get("touchdown") is not None]
    if not turns or not touchdowns:
        raise SystemExit(f"erreur : {reference.name} n'a ni lever ni pose du pied droit")
    lows = sorted(doc.get("hand_low_points", []))
    start = turns[0].start_pb if turns[0].start_pb is not None else turns[0].liftoff
    end = max([*touchdowns, *lows])
    left, right = world[:, LEFT_WRIST], world[:, RIGHT_WRIST]
    both = np.all(np.isfinite(left), axis=-1) & np.all(np.isfinite(right), axis=-1)
    window = np.zeros_like(both)
    window[start : end + 1] = True
    idx = np.flatnonzero(both & window)
    if idx.size < 2:
        raise SystemExit("erreur : moins de deux images avec les deux poignets dans la fenêtre")
    d = right - left
    fps = cached.capture_fps
    ex = round(gap_s / 2.0 * fps)
    half = round(local_s * fps)
    err_global: list[float] = []
    err_local: list[float] = []
    for i in idx:
        dist = np.abs(idx - i)
        far = idx[dist > ex]
        if far.size:
            err_global.append(float(np.linalg.norm(d[i] - np.mean(d[far], axis=0))) / 2.0 * 100.0)
        near = idx[(dist > ex) & (dist <= ex + half)]
        if near.size:
            err_local.append(float(np.linalg.norm(d[i] - np.mean(d[near], axis=0))) / 2.0 * 100.0)
    norm = np.linalg.norm(d[idx], axis=-1) * 100.0
    share = 100.0 * idx.size / (end - start + 1)
    print(
        f"{npz.name} contre {reference.name} : fenêtre {start} → {end}, {idx.size} images à deux "
        f"poignets ({share:.0f} %) ; |d| médian {np.median(norm):.1f} cm"
        f" ; voisins à moins de {gap_s / 2 * 1000:.0f} ms écartés"
    )
    for label, e in (
        ("écart moyen global", err_global),
        (f"écart local {local_s * 1000:.0f} ms", err_local),
    ):
        arr = np.asarray(e)
        if arr.size == 0:
            print(f"  {label:22s} : aucune image n'a de voisin utilisable")
            continue
        within = 100.0 * float(np.mean(arr <= 2.0))
        print(
            f"  {label:22s} : erreur sur P_m médiane {np.median(arr):5.1f} cm, "
            f"p90 {np.percentile(arr, 90):5.1f} cm, part ≤ 2 cm {within:4.0f} % "
            f"({arr.size} images sur {idx.size})"
        )
    return 0


# --- main ----------------------------------------------------------------------------------


def _case(text: str) -> tuple[Path, Path]:
    npz, sep, ref = text.partition("=")
    if not sep:
        raise argparse.ArgumentTypeError("format attendu : NPZ=REF")
    return Path(npz), Path(ref)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("delta")
    p.add_argument("npz", type=Path)
    p.add_argument("--reference", type=Path, required=True)
    p = sub.add_parser("durees")
    p.add_argument("references", type=Path, nargs="+")
    p = sub.add_parser("balayage")
    p.add_argument("--cas", type=_case, action="append", required=True)
    p.add_argument("--seuil", default=None, choices=sorted(SWEEPS))
    p = sub.add_parser("masquage")
    p.add_argument("npzs", type=Path, nargs="+")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--samples", type=int, default=200)
    p.add_argument("--min-visibility", type=float, default=0.9)
    p.add_argument("--repere", choices=("monde", "image"), default="monde")
    p = sub.add_parser("reconstruction")
    p.add_argument("npz", type=Path)
    p.add_argument("--reference", type=Path, required=True)
    p.add_argument("--local-s", type=float, default=0.10)
    p.add_argument("--gap-s", type=float, default=0.10)
    p = sub.add_parser("poignets")
    p.add_argument("npz", type=Path)
    p.add_argument("--reference", type=Path, required=True)
    args = parser.parse_args(argv)
    commands: dict[str, Callable[[], int]] = {
        "delta": lambda: run_delta(args.npz, args.reference),
        "durees": lambda: run_durees(args.references),
        "balayage": lambda: run_balayage(args.cas, args.seuil),
        "masquage": lambda: run_masquage(
            args.npzs, args.seed, args.samples, args.min_visibility, args.repere
        ),
        "poignets": lambda: run_poignets(args.npz, args.reference),
        "reconstruction": lambda: run_reconstruction(
            args.npz, args.reference, args.local_s, args.gap_s
        ),
    }
    return commands[args.command]()


if __name__ == "__main__":
    sys.exit(main())
