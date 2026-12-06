# T06 — Interpolation par spline et marquage (M3)
- Mode : APPRENDRE (code dans `apps/api/src/hammer/pipeline/`, écrit par l'étudiant ; l'agent
  explique, questionne et relit — skill `tuteur`)
- Départ : T04 et T05 fournissent des positions (N, 33, 3) en mètres où les points non fiables
  valent NaN (`mark_missing`, après `fix_left_right_swaps`), avec les temps R8 (`timestamps`).
- Action : étape 4 du pipeline (cadrage, section 5) : pour chaque coordonnée, `CubicSpline`
  (SciPy, « not-a-knot ») ajustée sur les images fiables et évaluée dans les trous de 100 ms au
  plus. « La durée d'un trou va de la dernière image fiable avant à la première après ; au-delà,
  les images restent vides et « non fiables ». »
- Règles : R1 (un point interpolé est toujours signalé) ; R2 (aucun trou de plus de 100 ms
  interpolé, ses images restent non fiables).
- Résultat attendu :
  - CA4 : à 120 i/s, un poignet masqué 6 images est interpolé et marqué `interpolated` ;
  - CA5 : un masquage de 40 images (333 ms) reste NaN, aucune valeur inventée ;
  - sur une trajectoire synthétique circulaire, erreur ≈ 1 cm sur un trou de 100 ms
    (simulation du cadrage), points hors trous inchangés.
- Vérification : `make test-one F=apps/api/tests/pipeline/test_interpolation.py` (ou le fichier
  choisi) ; `make check` vert ; contrôle sur Tokyo et Hindelang (part d'images comblées).
- Dépendance : SciPy, prévue par le cadrage et AGENTS.md, **pas encore installée** (absente de
  `apps/api/pyproject.toml`) → à ajouter par la procédure `add-dependency`.
- Hors périmètre : lissage et dérivée Savitzky-Golay (étape 5), statut « faible confiance » par
  tour (R3, T07-T08), affichage hachuré (front).
- Questions à trancher pendant la tâche :
  - Comment mesurer la durée d'un trou (images manquantes ou écart entre images fiables) ?
    Cohérent avec CA4 (« 6 images, 50 ms ») ?
  - Trou au début ou à la fin de la vidéo (pas d'image fiable d'un côté) ?
  - Spline sur toute la trajectoire, ou locale autour de chaque trou ? Combien de points fiables
    minimum ? Que faire si des trous longs coupent la trajectoire en morceaux ?
  - Une articulation = 3 coordonnées : un point est-il fiable coordonnée par coordonnée, ou d'un
    bloc ?
  - Forme de la sortie : positions comblées + masque `interpolated` (N, 33) ? Entrée non mutée ?
  - Seuil 100 ms : `<` ou `<=` ? Où vit la constante ?
- Décisions :
  - Durée d'un trou = t(première image fiable après) − t(dernière image fiable avant), soit
    (k + 1) / fps pour k images manquantes (cadrage, étape 4). Comblable si ≤ 100 ms :
    11 images max à 120 i/s, 23 à 240 i/s, **1 seule à 25 i/s** (2 images = 120 ms). Argument de
    plus pour 120-240 i/s.
  - CA4 corrigé dans le cadrage : « 6 images (50 ms) » comptait k / fps ; le trou réel dure
    7/120 ≈ 58 ms, toujours ≤ 100 ms, donc toujours interpolé.
  - Frontière des 100 ms : en float64, t[a+12] − t[a] à 120 i/s vaut 0,0999…98, 0,1 ou
    0,1000…09 selon a → un même trou de 11 images serait comblé ou refusé selon sa position.
    Choix : comparaison sur les temps avec une tolérance, `durée <= max_gap_s + tolérance`
    (tolérance ~1e-9 s, constante nommée dans `config.py` : ≫ erreur d'arrondi ~1e-16 s, ≪ une
    image à 240 i/s ≈ 4,2 ms). Signature sans `fps` en double des `timestamps` (R8). Écartée :
    comparaison en nombre d'images (demande `fps` en plus, et `floor(0,1 × fps)` est lui-même
    un calcul flottant).
  - Pas d'extrapolation : un trou sans image fiable d'un côté (début ou fin de vidéo) reste NaN,
    quelle que soit sa durée (sa durée n'est d'ailleurs pas définie au sens de l'étape 4).
  - Une spline cubique est globale (continuité C², système tridiagonal) : l'influence d'un nœud
    décroît d'un facteur ≈ 0,27 (2 − √3) par nœud, faible à 240 i/s mais pas à 25 i/s où peu de
    nœuds séparent deux trous. Choix : **une spline par segment**, la trajectoire étant coupée à
    chaque trou long (> 100 ms) ; la spline ne traverse jamais un trou non comblé.
  - Minimum de points : SciPy accepte 2 points (droite) ou 3 (parabole) ; une vraie cubique
    « not-a-knot » en demande 4. Décision à prendre par l'étudiant.
  - Minimum **4 points fiables par segment** (`INTERP_MIN_SEGMENT_POINTS`) : le repli de SciPy en
    droite (2 points) ou parabole (3) serait silencieux et marqué `interpolated` comme une vraie
    cubique, sans la précision de ~1 cm de la simulation. Sous le minimum : trou laissé NaN,
    `interpolated` à False.
  - Fiabilité par articulation, d'un bloc (`np.all(np.isfinite(...), axis=-1)`) : `mark_missing`
    met déjà x, y, z à NaN ensemble. « Pour chaque coordonnée » = une spline 1D par axe
    (`CubicSpline(..., axis=0)`). Masque `interpolated` de forme (N, K), comme `visibilities`.
  - Signature : `interpolate_short_gaps(positions, timestamps, *, max_gap_s=MAX_INTERP_GAP_S,
    gap_tol_s=INTERP_GAP_TOL_S, min_segment_points=INTERP_MIN_SEGMENT_POINTS)
    -> tuple[NDArray[np.float64], NDArray[np.bool_]]` ; entrée non mutée ; `interpolated` vrai
    seulement sur les points NaN effectivement comblés (R1). Module : à trancher (AGENTS.md de
    l'API prévoit `interpolation.py`).
  - Module `pipeline/interpolation.py` (prévu par `apps/api/AGENTS.md`). Validation partagée :
    fonction publique `validate_positions_and_timestamps(positions, timestamps)`, appelée par
    `interpolation.py` et par `_validate_pose_arrays` de `cleaning.py` (qui ajoute le contrôle des
    visibilités). Pas d'import d'une fonction privée d'un module à l'autre.
  - 4 points minimum et refus du repli : décision prise « dans l'esprit de R2 » (R2 ne fixe que
    les 100 ms).
  - `SWAP_MAX_REF_AGE_S` et `MAX_INTERP_GAP_S` restent distincts (rôles différents, même origine).
  - Tests prévus (`tests/pipeline/test_interpolation.py`, cercle 0,6 m à 2,5 tr/s), chacun avec sa
    mutation : CA4 (6 images à 120 i/s, erreur < 2 cm ; mutation linéaire : flèche ≈ 6,2 cm),
    trou long laissé NaN + segments isolés (CA5), frontière 12/120 stable, pas d'extrapolation en
    bord, minimum de 4 points, non-mutation, entrées invalides, indépendance des articulations.
  - Résultats sur vraie vidéo (chaîne `fix_left_right_swaps` → `mark_missing` →
    `interpolate_short_gaps`, 2026-12-06) :

    | Vidéo | Pieds fiables → après T06 | Poignets → après T06 | Au moins un poignet |
    | --- | --- | --- | --- |
    | Tokyo (25 i/s) | 100 % → 100 % | 45,3 % → 45,7 % | 77,6 % → 78,3 % |
    | Hindelang (240 i/s) | 97,3 % → 99,8 % | 50,9 % → 54,4 % | 77,2 % → 80,3 % |

    À 25 i/s, seuls les trous d'une image sont comblables : T06 n'apporte presque rien. À
    240 i/s, les pieds passent presque à 100 %. Poignets : seuil de 80 % (go conditionnel)
    atteint de justesse à 240 i/s, toujours manqué à 25 i/s.
  - Condition aux limites protégée par le test « Spline exacte » du cadrage (section 9) :
    polynôme de degré 3, trou **près d'un bord du segment** (au milieu, « natural » et
    « not-a-knot » donnent presque le même résultat, l'influence d'un nœud décroissant d'un facteur
    ≈ 0,27 par nœud).
  - Fiabilité d'un bloc : avec `any`, un point où seul x vaut NaN serait « fiable » ; `CubicSpline`
    lève alors `ValueError: y must contain only finite values` (vérifié, SciPy 1.18.1) et fait
    échouer toute l'analyse (statut `failed`) ; sans autre trou dans le segment, le NaN resterait en
    sortie sans être signalé.
  - Condition `index_gaps > 1` retirée : sans effet sous R8 ; avec des temps irréguliers, couper à
    un écart de plus de 100 ms entre deux images consécutives est sain (la spline ne traverse pas
    un tel saut).
