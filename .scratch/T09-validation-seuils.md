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
| `SWAP_COLLAPSE_DIST_M` / `SWAP_CLEAN_DIST_M` / `SWAP_PENALTY_M` / `SWAP_MAX_REF_AGE_S` (remplace `SWAP_COST_RATIO` / `SWAP_MIN_GAIN_M` = `0.5 / 0.05`, T05b 2026-12-15) | 0.16 / 0.25 / 0.10 / 0.1 | calibré analytiquement sur H4 ($d_\perp \ge 0,173\text{ m}$) ; non-régression vérifiée sur les 3 vidéos aux deux cadences |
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
| `reference-01` (Luminy, 7 déc.) | 1661 | 240 | passage 1 (appuis) ; passage 2 (appuis et points bas) | réglage |
| `hindelang-240fps` (en ligne) | 2126 | 240 | passages 1 et 2 (appuis) | réglage ; tours sans point bas lisible |
| `PXL_20261207_113512880~2` (Luminy, 2e lancer, même séance) | 1764 | 240 (confirmé le 2026-12-10) | passages 1 et 2 à l'aveugle (appuis et points bas) | **validation à l'aveugle** |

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
   - **Incertitude de l'annotateur sur un point bas** (estimation de l'étudiant, 2026-12-10) : au
     moins **6 à 7 images (25–29 ms) à 240 i/s** autour du creux, contre ± 1 image sur une pose
     (T08). Un écart détecté − manuel sur les points bas n'est donc interprétable qu'au-delà de
     cette bande ; il se lit avec l'écart entre les deux passages manuels et l'incertitude propre
     de MediaPipe sur un extremum plat (± 2–3 images, T07b). Conséquence pour Δ_k : sa précision
     est bornée par celle du point bas, pas par celle de la pose (± 4 ms, CA9).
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
   points bas annotés (`scripts/t09_analyses.py delta`, règle de clôture de H12 : le tour k est le
   cycle de points bas qui contient le lever k).
6. **Sensibilité des seuils provisoires** : balayer chaque seuil marqué « oui » autour de sa valeur
   sur les trois vidéos (tours, événements, faux positifs, zones illisibles) ; retenir une valeur
   au milieu d'un plateau stable. Distributions à relever : dérive de l'écart entre poignets sur
   toutes les plages mono-poignet ; proéminence de tous les extremums (bruit contre vrais points
   bas) ; durées d'appui simple, de tour et délai point bas → 1er lever (H8).
   Outils : `t09_analyses.py balayage` (un seuil à la fois, les autres gelés) et `durees`.
7. **Levers à +8 images** (`reference-01`, tours 2 et 3) : comparer la définition du détecteur (fin
   du plateau avant le flanc de pente) à celle du repérage (« dernière image de contact », H7) avant
   de toucher au seuil de pente ; les deux passages de Hindelang diffèrent déjà de 3 à 5 images sur
   les levers.
8. **Masquage artificiel** (cadrage §5) : sur des passages bien suivis (visibilité > 0,9), effacer
   des trous de 20 à 200 ms, interpoler, comparer à la position d'origine ; courbe erreur médiane
   en fonction de la durée ; confirme ou déplace `MAX_INTERP_GAP_S` (KPI ≤ 2 cm).
   Outil : `t09_analyses.py masquage`.
9. **Go conditionnel (poignets)** : part d'images avec au moins un poignet visible à partir du
   1er tour, sur les trois vidéos (condition ≥ 80 % ; 79,1 % sur `reference-01`).
   Outil : `t09_analyses.py poignets`.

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
  120 i/s, deux zones illisibles touchent cet appui, `(757, 770)` (signal d'appui) et `(771, 790)`
  (poignets). La seconde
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
- **Contre le passage 2** (appuis et points bas, 2026-12-10) : poses +2 / +1 / 0 images, soit
  **3 sur 3** dans la cible ; levers +3 / +9 / +7 images (0 sur 3) ; points bas −14 / −4 / −1 / −1
  images (2 sur 4 dans la cible). À 120 i/s : poses 3 sur 3, levers 1 sur 3, mêmes tours.
- Répétabilité de l'annotateur (passage 2 − passage 1) : poses +2 / +1 / +1 images, levers
  0 / −1 / +1 image. L'écart de la pose du tour 1 (+4 images contre le passage 1, +2 contre le
  passage 2) est donc pour moitié dans le bruit du repérage.

### Vidéo de validation `PXL_20261207_113512880~2`, 2026-12-10, pipeline `ec5e6f8`, seuils gelés

Rejouée pour la première fois après le gel (`f80e637`) et les deux passages manuels à l'aveugle.
Aucun seuil n'a été modifié depuis. Références : `tests/fixtures/reference/PXL_20261207_113512880~2.json`
(passage 1) et `….passage2.json`.

**Détection** : 3 tours, 3 appuis complets, 4 points bas (le 1er sur un seul poignet), R3 `F/F/F`,
aucun faux positif ni événement manqué à 240 i/s.

| Événement | Passage 1 | Passage 2 | Détecté | Écart / P1 (img) | Écart / P2 (img) |
|---|---|---|---|---|---|
| poses | 1251 / 1450 / 1627 | 1253 / 1450 / 1629 | 1255 / 1451 / 1628 | **+4** / +1 / +1 | +2 / +1 / −1 |
| levers | 1165 / 1362 / 1537 | 1165 / 1362 / 1535 | 1170 / 1367 / 1544 | **+5 / +5 / +7** | **+5 / +5 / +9** |
| points bas | 1071 / 1303 / 1489 / 1664 | 1080 / 1305 / 1489 / 1663 | 1062 / 1299 / 1495 / 1668 | −9 / −4 / +6 / +4 | −18 / −6 / +6 / +5 |

**Poses, KPI « ± 2 images » (cadrage §2, §9), trois vidéos :**

| Vidéo | Écart / P1 (img) | Écart / P2 (img) | Écart P2 − P1 humain (img) |
|---|---|---|---|
| validation | +4 / +1 / +1 | +2 / +1 / −1 | +2 / 0 / +2 |
| `reference-01` | +4 / +2 / +1 | +2 / +1 / 0 | +2 / +1 / +1 |
| Hindelang | −2 / +1 / +3 | −1 / +2 / +2 | −1 / −1 / +1 |

- Contre les passages 2 : **9 poses sur 9 dans ± 2 images** ; contre les passages 1 : 6 sur 9
  (max 4 images). Sur la seule vidéo de validation : 2 sur 3 (P1), 3 sur 3 (P2).
- Les trois dépassements tombent sur des poses où les deux passages humains diffèrent déjà de
  1 à 2 images. Verdict : **tenu à la précision de l'annotateur près**. Neuf poses, trois
  lancers, deux athlètes : c'est un indice, pas un taux ; à confirmer sur d'autres lancers.

**Levers : retard du détecteur sur Luminy.**

| Vidéo | Écart / P1 (img) | Écart / P2 (img) |
|---|---|---|
| validation | +5 / +5 / +7 | +5 / +5 / +9 |
| `reference-01` | +3 / +8 / +8 | +3 / +9 / +7 |
| Hindelang | −3 / 0 / −1 | 0 / +5 / +4 |

- Sur Luminy, **+3 à +9 images (12 à 38 ms), toujours en retard**, alors que les deux passages
  humains y diffèrent de 2 images au plus : ce n'est pas du bruit d'annotation.
- Sur Hindelang, le verdict dépend du passage (quasi nul contre P1, +4 à +5 contre P2) : les deux
  passages humains y diffèrent de 3 à 5 images sur les levers. On ne peut donc pas dire que
  Hindelang « n'a pas ce biais ».
- Conséquences : t_simple détecté sous-estimé de 4 à 42 ms, t_double surestimé de 4 à 34 ms ;
  Δ_k n'en dépend pas.
- Causes possibles, **non départagées** : la définition du lever (H7 : « dernière image de
  contact » à l'œil, fin du plateau avant le flanc pour le détecteur), l'angle de vue (Luminy :
  dans l'axe, caméra au ras du sol ; Hindelang : de côté), le réglage des seuils de T07a sur
  Hindelang. Voir « Seuil de pente » plus bas et le point 7 du protocole.

**Points bas** : |écart| de 4 à 6 images pendant les tours, **9 à 18 images sur le point bas
d'entrée** (mouvement lent, un seul poignet suivi, et les deux passages humains y diffèrent déjà
de 9 images). Pendant les tours, les écarts restent dans l'incertitude de l'annotateur (6 à
7 images) : on ne peut pas dire qui, de l'humain ou du détecteur, se trompe.

**Δ_k détecté contre manuel** (`t09_analyses.py delta`, ms ; règle de clôture H12) :

| Tour | Δ manuel P1 / P2 | Δ détecté | Écart / P1 | Écart / P2 | T_k manuel P1 / P2 | T_k détecté |
|---|---|---|---|---|---|---|
| 1 | 217 / 217 | 183 | −33 | −33 | 967 / 938 | 987 |
| 2 | 163 / 163 | 183 | +21 | +21 | 775 / 767 | 817 |
| 3 | 154 / 142 | 167 | +13 | +25 | 729 / 725 | 721 |

Sur `reference-01` (passage 2) : Δ manuel 246 / 242 / 192 ms, détecté 221 / 233 / 188 ms, soit
−25 / −8 / −4 ms.

- |Δ détecté − Δ manuel| moyen : 22 ms (P1) et 26 ms (P2) sur la validation, 12,5 ms sur
  `reference-01` ; max 33 ms (8 images), soit 2 à 20 % de la valeur (Δ vaut 140 à 250 ms). Écart
  entre les deux passages humains : 0 / 0 / 12,5 ms.
- Ce chiffre mélange l'erreur du détecteur et celle de la référence, elle-même incertaine de
  25 à 29 ms sur chaque point bas. Sur 6 tours, l'**ordre de grandeur** de l'écart combiné est
  de ± 30 ms ; ce n'est pas une précision établie.
- **CA9 (± 4 ms) est un critère d'exactitude du calcul sur trajectoire synthétique ; sur vidéo
  réelle, la précision de Δ_k est bornée par celle du point bas**, pas par celle de la pose. R9
  (« ± 1 image ») vaut pour un instant d'appui, pas pour Δ_k. Précision affichée de Δ_k : à
  trancher dans le cadrage.
- T_k : écart −8 à +50 ms ; les tours 1 et 2 sont à +21 à +50 ms (le tour 1 hérite de l'erreur
  du point bas d'entrée, le tour 2 de celle du 2e point bas).

**R8 à 120 i/s (`--decimate 2`)** :

- Tours 2 et 3 identiques à une image près (8,3 ms à 120 i/s) sur T, Δ, t_simple et t_double ;
  poses 2 sur 2 dans la cible.
- **Tour 1 dégradé** : l'appui 1 est détecté `(585, None)`, **sans pose** ; le tour 1 perd
  t_simple, t_double, Δ et phi, et passe `F/T/T`.
- **Correction (2026-12-11)** : la première version de ce paragraphe attribuait la zone
  `(1176, 1252)` au signal d'appui. C'est une zone des **poignets** : la liste « zones
  illisibles » du rejeu (`TurnDetectionResult.unreadable_intervals`) réunit celles du signal
  d'appui et celles des points bas. Zones propres à chaque signal autour du tour 1 :

  | Cadence | Signal d'appui | Poignets | Phase d'appui détectée |
  |---|---|---|---|
  | 240 i/s | `(1191, 1244)` | `(1176, 1252)` | `(1170, 1255)`, entière |
  | 120 i/s | `(601, 616)` | `(588, 626)` | `(585, None)`, sans pose ; pose attendue ≈ 626 |

  La zone du signal d'appui tombe **au milieu** de l'appui aux deux cadences, et se termine
  ~ 11 images (≈ 45 ms à 240 i/s, ≈ 92 ms à 120 i/s) avant la pose. À 240 i/s, la phase la
  traverse entière ; à 120 i/s, elle s'arrête à la zone et aucune phase ne reprend après.
  Même famille que Hindelang à 120 i/s : zone d'appui `(757, 770)` au milieu du 1er appui,
  phase scindée en `(739, None)` + `(None, 777)`. Pistes pour l'étudiant : T07e.
- **Observation sur R3** : la part de l'appui simple en zone illisible du **signal d'appui**
  (images strictement intérieures, convention T06) vaut, à 240 i/s, 62 / 48 / 39 % sur la
  validation, 40 / 38 / 61 % sur `reference-01`, 0 / 0 / 0 % sur Hindelang ; les trois vidéos
  restent `support_low_confidence = False`. Question pour l'étudiant : T07e.

### Sensibilité des seuils provisoires (`t09_analyses.py balayage`, trois vidéos)

Chaque seuil est balayé seul, les autres restant gelés. Références : validation P1,
`reference-01` P2, Hindelang P1 (sans points bas manuels, ni tours fermés).

| Seuil | Valeur gelée | Plateau stable observé | Ce qui casse hors du plateau | Proposition |
|---|---|---|---|---|
| `LOW_POINT_MIN_PROMINENCE_TIBIA` | 0,15 | 0,10 – 0,18 | ≤ 0,08 : 1 point bas en trop (validation) ; ≥ 0,20 : 1 point bas perdu (validation), et 1 aussi sur `reference-01` à partir de 0,25 | garder 0,15 (dans le plateau, marge plus faible vers le haut : 0,20) |
| `LOW_POINT_MAX_OFFSET_DRIFT_TIBIA` | 0,10 | 0,03 – 0,30 | désactivé (10) : 1 point bas en trop (`reference-01`) | garder ; seuil peu contraint par ces vidéos |
| `SUPPORT_FLANK_SLOPE_THRESHOLD_TIBIA_PER_S` | 2,5 | aucun plateau commun poses/levers | ≤ 1 : sur Luminy, |écart| médian des poses de 4 à 13 images (0 sur 3 dans la cible) ; Hindelang : 2 sur 3 à 1,0, 1 sur 3 à 0,5 ; ↑ : poses meilleures (4,0 → médiane 0 ms) mais levers de Luminy plus tardifs | garder 2,5 ; le retard des levers ne se règle pas par ce seuil (voir ci-dessous) |
| `SUPPORT_FLANK_LOOKAHEAD_S` | 0,02 | 0,01 – 0,06 (aucun effet) | 0 : levers de la validation +2 images ; poses de Hindelang 1 sur 3 dans la cible | garder |
| `TURN_MAX_SINGLE_SUPPORT_S` | 0,65 | 0,40 – 1,00 (aucun effet) | — | garder ; appui simple manuel max 0,392 s (marge × 1,66) ; à 0,40 la marge ne serait que de 8 ms |
| `TURN_MAX_ENTRY_GAP_S` | 0,75 | 0,50 – 1,10 | 0,40 : tour 1 de la validation non fermé (point bas d'entrée → lever détecté : 0,45 s) | garder ; PB → lever manuel max 0,392 s, détecté max 0,45 s (marge × 1,7) |
| `TURN_MAX_DURATION_S` | 1,30 | 1,00 – 1,80 | 0,90 : tour 1 non fermé (T_1 = 0,93 à 0,99 s) sur les deux vidéos de Luminy | garder ; T max observé 0,987 s (marge × 1,3) ; son rôle change avec T07d |

Aucun seuil de détection ne demande de changement au vu de la vidéo de validation : la
validation reste **à l'aveugle** pour ces seuils. `MAX_INTERP_GAP_S` est traité à part (masquage).

**Seuil de pente et retard des levers (point 7)** : abaisser le seuil à 0,5 ramène les levers de
Luminy à 4 – 12 ms, mais envoie les poses à +9 à +13 images ; le relever améliore les poses et
dégrade les levers. Un même seuil date les deux flancs : régler ce seuil ne corrige pas les
levers sans casser les poses. Avant de toucher à T07a (mode APPRENDRE), il faut la réponse de
l'entraîneuse sur H7 (définition du lever), puis départager définition et angle de vue.

Durées manuelles relevées (`durees`, s) : appui simple 0,346 – 0,392 (Luminy), 0,254 – 0,317
(Hindelang) ; double appui 0,354 – 0,475 (Luminy, `reference-01` P1 compris), 0,321 – 0,471
(Hindelang) ; tour (PB → PB) 0,725 – 0,967 ; point bas → lever 0,192 – 0,392 (H8 : le plus long
est toujours celui du 1er tour).

### Masquage artificiel (R2, cadrage §5 et §9, `t09_analyses.py masquage`)

Méthode : sur les trois vidéos, passages où le point est fiable avec une visibilité > 0,9 ; on
efface un trou de n images (durée (n + 1)/240 s, convention T06) entouré d'au moins
max(n, 9) images fiables de chaque côté (plus long que `INTERP_MIN_ISLAND_S`), on l'interpole
par la spline de T06b, et l'on mesure le max sur le trou de |spline − MediaPipe brut|.
200 tirages avec remise par durée, groupe et vidéo ; graine 0, propre à chaque (vidéo, groupe,
durée) : le résultat ne dépend pas de l'ordre des vidéos.

```bash
cd apps/api
uv run python scripts/t09_analyses.py masquage ../../data/t09/*_pose.npz [--repere image]
```

**Repère monde** (cm). L'origine du repère monde de MediaPipe est le **milieu des hanches** :
les erreurs sont donc relatives au bassin, et les hanches (presque fixes par construction) sont
exclues ; le tronc est représenté par les épaules.

| Durée du trou | 20 ms | 40 ms | 60 ms | 80 ms | 100 ms | 120 ms | 150 ms | 200 ms |
|---|---|---|---|---|---|---|---|---|
| poignets, médiane | 1,5 | **2,9** | 4,1 | 5,3 | **6,6** | 7,8 | (7,2) | (7,1) |
| poignets, p90 | 3,2 | 7,4 | 8,7 | 11,6 | 13,4 | 13,9 | (14,9) | (8,5) |
| pieds, médiane | 0,7 | 1,3 | 1,8 | **2,2** | 2,6 | 2,7 | 3,5 | 4,9 |
| épaules, médiane | 0,7 | 1,5 | **2,1** | 3,0 | 4,0 | 4,8 | 6,1 | 8,3 |
| positions de trou possibles, poignets | 1284 | 1127 | 822 | 560 | 326 | 173 | 88 | 4 |

**Repère image** (pixels ; tibia médian 183 px) : à 100 ms, médiane 8,5 px pour les poignets
(4,7 % de tibia), 0,7 px pour les pieds (0,4 % de tibia), 5,9 px pour les épaules. Les seuils de
T07a valent 8 à 30 % de tibia : l'erreur d'interpolation des pieds en image est 20 fois plus
petite que le plus petit d'entre eux.

- **KPI §9 « médiane ≤ 2 cm sur trous ≤ 100 ms » : non tenu.** Les pieds tiennent jusqu'à
  ~ 70 ms, les épaules jusqu'à ~ 55 ms, les poignets jusqu'à ~ 30 ms seulement. À 100 ms
  (`MAX_INTERP_GAP_S` gelé), un poignet interpolé est faux d'environ 6 à 7 cm en médiane.
- **Représentativité** : les longs passages de poignet bien suivis sont rares. À 100 ms, 326
  positions possibles, qui se recouvrent et viennent de quelques passages seulement ; à 150 et
  200 ms (colonnes entre parenthèses), elles ne viennent que de Hindelang, hors des tours (88
  positions, puis 4). Les p90 des poignets ne sont pas robustes ; seules les médianes jusqu'à
  100 ms ont un sens. Les passages bien suivis sont aussi les plus lents : l'erreur réelle
  pendant les tours est probablement **plus grande**.
- Autres limites : la référence est MediaPipe brut, avec son propre bruit (ordre de grandeur :
  l'erreur à 20 ms) ; masquage fait à 240 i/s, CA4 est à 120 i/s.
- **Écart au cadrage, à trancher** : le cadrage §9 prévoit, si le KPI n'est pas tenu, de
  **baisser le seuil de trou maximal**. Pour les poignets, il faudrait ~ 30 ms, ce qui ferait
  encore baisser la part d'images avec un poignet fiable (go conditionnel, ci-dessous), donc
  les points bas détectables. Options : (a) baisser `MAX_INTERP_GAP_S` pour tous ; (b) une
  limite par groupe de points (pieds ~ 70 ms, poignets ~ 30 ms) ; (c) garder 100 ms et ne pas
  calculer vitesse et rayon (§6.3, §6.4) sur des échantillons de poignet interpolés au-delà
  de ~ 30 ms. `MAX_INTERP_GAP_S` reste **provisoire** ; c'est un choix de l'étudiant (mode
  APPRENDRE, `config.py`) et du cadrage.

### Go conditionnel (poignets, `t09_analyses.py poignets`)

Part d'images où au moins un poignet est fiable après T04 → T06b :

| Vidéo | Fenêtre | Interpolé compris | Sans images interpolées | Deux poignets | À ± 0,1 s des points bas |
|---|---|---|---|---|---|
| validation | 1er lever 1165 → dernier PB 1664 | **77,4 %** | 77,4 % | 39 % | 100 % |
| `reference-01` | 1er lever 1074 → dernier PB 1593 | **76,9 %** | 76,9 % | 29 % | 100 % |
| Hindelang | 1er lever 1482 → dernière pose 1877 (pas de PB) | 81,6 % | 77,5 % | 21 % | — |

- **Condition du spike (≥ 80 % à ± 0,1 s des points bas) : tenue (100 %) sur les deux vidéos de
  Luminy.** C'est elle qui conditionne Δ_k.
- **Condition de l'entraîneuse (pieds et poignets ≥ 80 % à partir du 1er tour) : non tenue si
  le 1er tour commence au 1er lever**. Une image interpolée n'est pas un poignet visible au
  tournage : sans interpolation, depuis le 1er lever, aucune des trois vidéos n'atteint 80 %
  (77,4 / 76,9 / 77,5 %).
- **Le verdict dépend des bornes de la fenêtre** (sans interpolation, chiffres identiques sur
  Luminy) :

  | Fenêtre | validation | `reference-01` |
  |---|---|---|
  | 1er lever → dernière pose | 75,6 % | 74,7 % |
  | 1er lever → dernier point bas | 77,4 % | 76,9 % |
  | point bas d'entrée → dernier point bas | **81,0 %** | 79,9 % |

  Avec la borne H6 « le 1er tour commence au point bas d'entrée », la validation passe la barre
  et `reference-01` la manque de peu ; avec « au 1er lever », aucune ne la passe. 79,1 % le
  2026-12-08 sur `reference-01` avec le lever détecté (1086) comme début. Hindelang n'est pas
  comparable (fin à la dernière pose, faute de points bas). Le verdict attend H6 (début du
  1er tour), à fixer avec l'entraîneuse.
- **Approximation P_m sur un seul poignet (alerte)** : les deux poignets ne sont visibles
  ensemble que 21 à 39 % du temps des tours ; P_m reconstruit depuis un seul poignet reste le cas
  courant. Les deux points bas d'entrée, détectés sur un seul poignet, portent les plus grands
  écarts au manuel (−9 à −18 images), mais ce sont aussi les plus lents et ceux où les deux
  passages humains diffèrent le plus (9 images) : la cause n'est pas isolée. Le seul point bas
  de **clôture** vu par un seul poignet (`reference-01`, 1215, −4 images) n'est pas pire que
  ceux vus par les deux (−4 à +6 images), et le plus grand écart de Δ (−33 ms, tour 1 de la
  validation) a un point bas de clôture vu par les deux poignets. Hypothèse à suivre, n = 1.

### Synthèse T09

| Objectif | Résultat | Statut |
|---|---|---|
| Poses à ± 2 images (§2, §9) | 9/9 contre les passages 2, 6/9 contre les passages 1 ; max 4 images | tenu à la précision humaine près, sur 9 poses |
| Levers | retard de +3 à +9 images sur Luminy ; Hindelang dépend du passage | **non tenu** ; cause non départagée (H7, angle de vue, réglage) |
| Points bas | 1 à 6 images pendant les tours (validation et `reference-01`) ; 9 à 18 sur l'entrée | dans l'incertitude humaine, sauf l'entrée |
| Δ_k sur vidéo réelle | écart 4 à 33 ms (moyenne 12 à 26 ms), 6 tours | ordre de grandeur ± 30 ms (détecteur + référence) |
| Seuils de détection provisoires | aucun changement nécessaire | gel maintenu ; validation à l'aveugle |
| `MAX_INTERP_GAP_S` (KPI ≤ 2 cm) | poignets ~ 30 ms, épaules ~ 55 ms, pieds ~ 70 ms | **non tenu à 100 ms** ; écart au cadrage à trancher |
| R8 à 120 i/s | KPI identiques sauf le tour 1 de la validation (pose perdue) | **écart R8 dans T07a** (2 vidéos sur 3) |
| Go conditionnel | 100 % aux points bas ; 74,7 à 81,0 % à partir du 1er tour selon les bornes | spike tenu ; critère de l'entraîneuse suspendu à H6 (tenu sur la validation seulement avec le point bas d'entrée comme début) |

Suites proposées :
- T07a (étudiant) : pose perdue ou appui scindé après une zone illisible à 120 i/s ; définition
  du lever une fois H7 tranchée.
- Interpolation : choisir entre les options (a), (b) et (c) du masquage, puis mettre à jour
  `MAX_INTERP_GAP_S` ou le cadrage §9.
- Cadrage : précision affichée de Δ_k ; critère « 80 % à partir du 1er tour » à relire avec H6.
- Entraîneuse : H7 (lever = dernière image de contact ?) et H6 (début du 1er tour), déjà dans la
  liste de l'étudiant.

## Décisions (2026-12-11)

- **Interpolation : option (c).** `MAX_INTERP_GAP_S` reste à 0,10 s pour la détection des
  événements (T07a, T07b), qui date des instants. En coordonnées image, l'erreur
  d'interpolation à 100 ms vaut 0,4 % de tibia pour les pieds et 4,7 % pour les poignets, contre
  une proéminence minimale de 15 % pour un point bas. Les fenêtres de ± 0,1 s autour des points
  bas ont 100 % d'images avec un poignet, mesuré sur les deux vidéos de Luminy seulement. Pour la vitesse des mains (§6.3) et le rayon
  (§6.4), les images où un poignet est interpolé (`interpolated[:, 15] | interpolated[:, 16]`)
  sont mises à NaN avant le filtre de Savitzky-Golay (R1, R2, CA5), et R3 s'applique au taux
  d'images restantes. Inscrit dans `docs/cadrage.md` (§5, §6.3, §6.4, KPI §9). Mise en œuvre :
  T07f.
- **R8 à 120 i/s (T07a)** : hypothèse de l'étudiant : le plancher de 5 images de la fenêtre
  Savitzky-Golay (`max(5, …)` dans `_savgol_window_len`) vaut 20,8 ms à 240 i/s, sous la fenêtre
  de 0,03 s, mais 41,7 ms à 120 i/s, au-dessus, et consommerait les images valides juste après la
  zone illisible. Cette hypothèse reposait sur la zone `(1176, 1252)`, qui est celle des
  poignets (voir la correction plus haut) : la zone du signal d'appui se termine ~ 92 ms avant la
  pose à 120 i/s. L'hypothèse est à reprendre, avec un test qui échoue d'abord. Suite : T07e.
- **R3 sur le signal d'appui** (proposition de l'étudiant) : `support_low_confidence` doit tenir
  compte des intervalles illisibles du signal d'appui (`SupportDetectionResult.unreadable_intervals`),
  pas seulement de `both_feet_tracked` ; seuil : plus de 20 % de la fenêtre en zone illisible.
  **Attention** : appliquée à l'intérieur de l'appui simple, cette règle signalerait les six
  tours de Luminy (38 à 62 %), dont les poses sont pourtant à ± 2 images. À reprendre dans T07e
  avant d'écrire le code.

### Mesure complémentaire : P_m reconstruit depuis un seul poignet (R1)

Pour la question Q1 de T07f. Quand un poignet manque au-delà de 100 ms, R1 reconstruit P_m
depuis l'autre poignet et l'écart moyen observé, et ce point « compte comme interpolé ».

**Méthode.** On mesure sur les images où les deux poignets sont vus (repère monde), avec
d = D − G. L'erreur **par image sur P_m** vaut |d − d̄| / 2. Pour reproduire un vrai trou de plus
de 100 ms, d̄ est calculé sans les images à moins de 50 ms de l'image mesurée :
- **global** : toutes les autres images de la fenêtre ;
- **local** : les images situées entre 50 et 150 ms de l'image mesurée.

Une première version comptait les voisins à 4 ms et donnait un écart local trop optimiste
(2 à 3 cm). Elle est corrigée (relecture du 2026-12-11).

```bash
cd apps/api
uv run python scripts/t09_analyses.py reconstruction ../../data/t09/PXL_20261207_113512880~2_pose.npz \
    --reference tests/fixtures/reference/PXL_20261207_113512880~2.json
uv run python scripts/t09_analyses.py reconstruction ../../data/t09/reference-01_pose.npz \
    --reference tests/fixtures/reference/reference-01.passage2.json
uv run python scripts/t09_analyses.py reconstruction ../../data/t09/hindelang-240fps_pose.npz \
    --reference tests/fixtures/reference/hindelang-240fps.json
```

| Vidéo | Fenêtre | Images à deux poignets | Global : médiane / p90 / part ≤ 2 cm | Local : médiane / p90 / part ≤ 2 cm |
|---|---|---|---|---|
| validation | point bas d'entrée 1071 → dernier point bas 1664 | 249 (42 %) | 4,7 / 13,4 cm / 16 % | 4,0 / 11,1 cm / 11 % |
| `reference-01` (passage 2) | 996 → 1593 | 194 (32 %) | 3,3 / 12,9 cm / 16 % | 3,7 / 6,7 cm / 20 % |
| Hindelang | 1er lever 1482 → dernière pose 1877 (pas de point bas manuel) | 96 (24 %) | 10,7 / 15,5 cm / 1 % | 6,3 / 15,8 cm / 6 % |

- **La reconstruction ne tient le plafond de 2 cm sur aucune vidéo**, avec l'écart global comme
  avec l'écart local : 3 à 11 cm en médiane.
- Ces chiffres ne se comparent pas directement au masquage. Le masquage donne, pour **un
  poignet**, le **maximum** de l'erreur sur le trou : 6,6 cm à 100 ms, soit environ 3,3 cm sur
  P_m. La reconstruction donne une erreur **par image** sur P_m. Même ainsi, elle n'est pas
  meilleure qu'une interpolation sur 100 ms.
- L'écart entre les deux poignets de MediaPipe vaut 17 à 23 cm en médiane, plus que la largeur
  de deux mains sur une poignée. Une part de ces chiffres est donc le bruit de MediaPipe.
- **Conséquence** : R1 compte le point reconstruit comme interpolé. Avec la règle d'exclusion
  du 2026-12-11, le cadrage l'exclut donc déjà, et la vitesse ne se calcule que sur 24 à 42 % des
  images des tours. Toute autre option demande de modifier R1 ou §6.3. À trancher dans T07f, Q1.
