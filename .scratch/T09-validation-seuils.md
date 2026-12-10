# T09 — Validation : écart au repérage manuel, masquage artificiel, seuils finaux
- Mode : PRODUIRE pour l'outillage (`apps/api/scripts/t09_rejeu.py`, touche `b` de
  `hammer annotate`) ; le repérage manuel est fait par l'étudiant (vérité terrain,
  `apps/api/tests/fixtures/reference/`, lecture seule pour l'agent) ; toute modification de seuil
  dans `pipeline/config.py` reste en mode APPRENDRE.
- Départ : chaîne T04 → T07c complète (`ec5e6f8`, compléments `716d472`). Les seuils ont été
  réglés sur `reference-01` et Hindelang ; T07d (décision unique « est-ce un tour ? ») avance en
  parallèle.
- Action : mesurer la précision du détecteur sur une vidéo qu'il n'a jamais vue, fixer les seuils
  provisoires, mesurer l'erreur d'interpolation (cadrage §5, KPI « ≤ 2 cm »), vérifier R8 sur
  données réelles et la condition du go conditionnel (poignets).
- Résultat attendu : tableau des écarts détecté − manuel (poses, levers, points bas) sur les trois
  vidéos ; décision argumentée pour chaque seuil provisoire ; courbe d'erreur d'interpolation en
  fonction de la durée du trou ; KPI « écart poses ≤ 2 images » du cadrage §9 renseigné.
- Vérification : `make check` vert ; sorties de `scripts/t09_rejeu.py rejeu` recopiées ici.
- Hors périmètre : refonte de `detect_turns` (T07d) ; vitesse des mains et rayon (§6.3, §6.4).

## Gel des seuils (2026-12-10, avant tout regard sur la vidéo de validation)

Référence : `ec5e6f8` (`apps/api/src/hammer/pipeline/` identique à ce commit). La vidéo
`PXL_20261207_113512880~2` ne doit **pas** être rejouée avant que les seuils ci-dessous soient
recopiés ici et committés. Si un seuil change ensuite, le noter avec sa raison : la validation
sur cette vidéo n'est plus alors à l'aveugle pour ce seuil.

| Seuil (`config.py`) | Valeur gelée | Provisoire ? |
|---|---|---|
| `MIN_VISIBILITY` | 0.5 | à revalider |
| `MAX_LANDMARK_SPEED_MPS` | 20.0 | à revalider (H3) |
| `MAX_INTERP_GAP_S` | 0.1 | **oui** : fixé par le masquage artificiel |
| `INTERP_MIN_ISLAND_S` / `INTERP_MIN_SEGMENT_POINTS` / `INTERP_GAP_TOL_S` | 0.03 / 4 / 1e-9 | — |
| `SWAP_COST_RATIO` / `SWAP_MIN_GAIN_M` / `SWAP_MAX_REF_AGE_S` | 0.5 / 0.05 / 0.1 | à revalider (H4) |
| `SUPPORT_HIGH_THRESHOLD_TIBIA` / `SUPPORT_LOW_THRESHOLD_TIBIA` | 0.30 / 0.15 | réglés sur Hindelang |
| `SUPPORT_GROUND_THRESHOLD_TIBIA` / `SUPPORT_HEEL_GROUND_THRESHOLD_TIBIA` | 0.08 / 0.30 | réglés sur Hindelang / reference-01 |
| `SUPPORT_HEEL_REBOUND_THRESHOLD_TIBIA` | 0.15 | — |
| `SUPPORT_FLANK_SLOPE_THRESHOLD_TIBIA_PER_S` / `SUPPORT_FLANK_LOOKAHEAD_S` | 2.5 / 0.02 | **oui** : datent les levers (+8 images) |
| `SUPPORT_SAVGOL_WINDOW_S` / `SUPPORT_MIN_DURATION_S` / `SUPPORT_MIN_DOUBLE_SUPPORT_S` | 0.03 / 0.10 / 0.08 | — |
| `SUPPORT_PRE_LIFTOFF_WINDOW_S` / `SUPPORT_MIN_PRE_LIFTOFF_SAMPLES` | 0.10 / 3 | — |
| `LOW_POINT_SAVGOL_WINDOW_S` / `LOW_POINT_MIN_DISTANCE_S` | 0.10 / 0.35 | — |
| `LOW_POINT_MIN_PROMINENCE_TIBIA` | 0.15 | **oui** |
| `LOW_POINT_MAX_OFFSET_DRIFT_TIBIA` | 0.10 | **oui** (5 plages seulement) |
| `LOW_POINT_OFFSET_ANCHOR_S` / `LOW_POINT_MAX_SINGLE_WRIST_S` | 0.02 / 0.25 | — |
| `TURN_MAX_SINGLE_SUPPORT_S` | 0.65 | **oui** |
| `TURN_MAX_ENTRY_GAP_S` | 0.75 | **oui** |
| `TURN_MAX_DURATION_S` | 1.30 | **oui** (son rôle change avec T07d) |
| `TURN_MIN_RELIABLE_RATIO` | 0.80 | règle R3 du cadrage, pas un réglage |

## Vidéos

| Vidéo | Images | Capture | Vérité terrain | Rôle |
|---|---|---|---|---|
| `reference-01` (Luminy, 7 déc.) | 1661 | 240 | passage 1 (appuis) | réglage |
| `hindelang-240fps` (en ligne) | 2126 | 240 | passages 1 et 2 (appuis) | réglage ; tours sans point bas lisible |
| `PXL_20261207_113512880~2` (Luminy, 2e lancer, même séance) | 1764 | 240 (confirmé le 2026-12-10) | à faire | **validation à l'aveugle** |

Toutes sont enregistrées à 30 i/s dans le fichier : `--capture-fps 240` est obligatoire (R8).

## Protocole

1. **Gel** : committer cette fiche (tableau ci-dessus) avant tout rejeu de la vidéo de validation.
2. **Vérité terrain (étudiant)** avec `hammer annotate` (touches `t` pose, `l` lever, `b` point
   bas) :
   - `PXL_20261207_113512880~2` : deux passages à l'aveugle (appuis et points bas), à quelques
     heures d'écart ;
   - `reference-01` : 2e passage (appuis) et points bas des mains ;
   - Hindelang : points bas des mains (facultatif : aucun point bas n'est lisible pendant les
     tours, mais leur position manuelle dira si c'est un défaut du détecteur ou de MediaPipe).
   - **Point bas des mains** = image où la poignée (milieu des deux mains) est au plus bas **en
     image**. L'extremum est plat : noter l'image du milieu du plateau. À rapprocher de H5 (le
     point bas des mains tient lieu de point bas du marteau).
   - Le JSON imprimé contient un nouveau champ `hand_low_points` (liste triée). Penser à le
     décrire dans `apps/api/tests/fixtures/reference/README.md` (fichier en lecture seule pour
     l'agent).
3. **Poses MediaPipe** (une fois par vidéo, ~2 min chacune, cache dans `data/t09/`) :
   ```bash
   cd apps/api
   uv run python scripts/t09_rejeu.py extract ../../data/videos/<vidéo>.mp4 --capture-fps 240
   ```
4. **Écart au manuel** sur les trois vidéos, puis à 120 i/s (`--decimate 2`, R8 sur données
   réelles) :
   ```bash
   uv run python scripts/t09_rejeu.py rejeu ../../data/t09/<vidéo>_pose.npz \
       --reference tests/fixtures/reference/<vidéo>.json [--decimate 2]
   ```
   Critère du cadrage (§2, §9) : poses à **± 2 images à 240 i/s, soit ± 8,3 ms** ; le script
   l'applique en temps, quelle que soit la cadence rejouée (à 120 i/s, ± 2 images vaudraient
   16,7 ms : critère deux fois plus lâche). Comparer à la précision de l'annotateur (écart
   passage 2 − passage 1). `--decimate` garde une image sur K **après** MediaPipe : il teste R8
   sur la chaîne T04 → T07c, pas une vraie capture à 120 i/s (MediaPipe suit et lisse à 240 i/s).
5. **Δ_k manuel contre Δ_k détecté** : à partir des poses et points bas manuels, une fois les
   points bas annotés.
6. **Sensibilité des seuils provisoires** : balayer chaque seuil marqué « oui » autour de sa valeur
   sur les trois vidéos (tours, événements, faux positifs, zones illisibles) ; retenir une valeur
   au milieu d'un plateau stable. Distributions à relever : dérive de l'écart entre poignets sur
   toutes les plages mono-poignet ; proéminence de tous les extremums (bruit contre vrais points
   bas) ; durées d'appui simple, de tour et délai point bas → 1er lever (H8).
7. **Levers à +8 images** (`reference-01`, tours 2 et 3) : comparer la définition du détecteur (fin
   du plateau avant le flanc de pente) à celle du repérage (« dernière image de contact », H7) avant
   de toucher au seuil de pente ; les deux passages de Hindelang diffèrent déjà de 3 à 5 images sur
   les levers.
8. **Masquage artificiel** (cadrage §5) : sur des passages bien suivis (visibilité > 0,9), effacer
   des trous de 20 à 200 ms, interpoler, comparer à la position d'origine ; courbe erreur médiane
   en fonction de la durée ; confirme ou déplace `MAX_INTERP_GAP_S` (KPI ≤ 2 cm). Outil à écrire.
9. **Go conditionnel (poignets)** : part d'images avec au moins un poignet visible à partir du
   1er tour, sur les trois vidéos (condition ≥ 80 % ; 79,1 % sur `reference-01`). Outil à écrire.

## Résultats

Écarts détecté − manuel en ms (cible ± 8,3 ms) ; « img » = images à la cadence rejouée. Vidéos
de réglage : ces chiffres ne valident rien, ils servent de point de comparaison pour la vidéo de
validation.

### Hindelang (réglage), 2026-12-10, pipeline `ec5e6f8`

Poses MediaPipe fraîchement extraites : mêmes appuis et mêmes tours qu'au rejeu de T07c.

| Événement | Manuel (passage 1) | Détecté 240 i/s | Écart 240 i/s | Écart 120 i/s (`--decimate 2`) |
|---|---|---|---|---|
| poses | 1556 / 1735 / 1877 | 1554 / 1736 / 1880 | −8,3 / +4,2 / **+12,5** ms | −8,3 / +4,2 / **+12,5** ms |
| levers | 1482 / 1669 / 1816 | 1479 / 1669 / 1815 | **−12,5** / 0 / −4,2 ms | **−16,7** / −4,2 / −8,3 ms |

- 240 i/s : 2 poses sur 3 et 2 levers sur 3 dans la cible.
- 120 i/s : mêmes proportions (2/3 et 2/3), mêmes 3 tours ; durées d'appui à moins d'une image
  (8,3 ms) de celles à 240 i/s.
- **Écart R8 sur la sortie de T07a (à 120 i/s)** : le 1er appui est coupé en deux phases,
  `(739, None)` puis `(None, 777)`, au lieu d'une phase complète à 240 i/s ; `detect_turns` les
  recolle, d'où les mêmes tours. Piste pour l'étudiant (code de T07a, mode APPRENDRE) : à
  120 i/s, deux zones illisibles touchent cet appui, `(757, 770)` et `(771, 790)`. La seconde
  existe déjà à 240 i/s (`(1543, 1580)`) ; seule la première, `(757, 770)` (≈ images 1514–1540 à
  240 i/s, en plein appui), est propre à 120 i/s. Qu'est-ce qui, dans la chaîne, rend ces images
  illisibles à 120 i/s et pas à 240 i/s ?

### reference-01 (réglage), 2026-12-10, pipeline `ec5e6f8`

Mêmes 3 tours et mêmes valeurs que la fiche T07c (point 5).

| Événement | Manuel (passage 1) | Détecté 240 i/s | Écart |
|---|---|---|---|
| poses | 1158 / 1355 / 1546 | 1162 / 1357 / 1547 | **+16,7** / +8,3 / +4,2 ms |
| levers | 1074 / 1272 / 1463 | 1077 / 1280 / 1471 | **+12,5** / **+33,3** / **+33,3** ms |

- 2 poses sur 3 dans la cible ; pose du tour 1 à +4 images. Aucun lever dans la cible.
- À 120 i/s (`--decimate 2`) : mêmes 3 tours, R3 `F/F/F` ; poses à +16,7 / +12,5 / +8,3 ms,
  soit **1 sur 3** dans la cible (contre 2 sur 3 à 240 i/s) ; levers 1 sur 3. T = 0,967 / 0,825 /
  0,750 s et Δ = 0,217 / 0,225 / 0,183 s, à une image (8,3 ms) au plus des valeurs à 240 i/s
  (R8 tenu sur les KPI, mais précision des poses dégradée).
- **Sur les deux vidéos de réglage, une pose sur trois sort de la cible** (+3 et +4 images),
  alors que les seuils y ont été réglés : l'objectif de ± 2 images n'est pas acquis avant même
  la vidéo de validation.
