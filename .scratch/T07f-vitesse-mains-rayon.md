# T07f — Vitesse des mains (§6.3) et rayon de giration (§6.4)
- Mode : APPRENDRE (nouveau module `apps/api/src/hammer/pipeline/metrics.py`, prévu dans
  `apps/api/AGENTS.md` ; code écrit par l'étudiant, skill `tuteur`). Tests de spécification
  écrits d'abord, sur trajectoires synthétiques à réponse connue, jamais sur vraie vidéo.
- Départ : chaîne T04 → T06b (positions monde en mètres, centrées sur le milieu des hanches,
  masque `interpolated`) ; tours de T07c (`TurnMetrics.start_low_point` / `end_low_point`).
  Décision d'exclusion de T09 (2026-12-11), inscrite dans `docs/cadrage.md` §6.3 et §6.4.
- Action : par tour k, calculer à partir de Pₘ(t) (milieu des poignets 15 et 16) :
  - **vitesse** v(t) = ‖dPₘ/dt‖ par Savitzky-Golay (fenêtre ≈ 0,1 s, ordre 3, §5 étape 5) ;
    synthèse : **v_max,k** et son instant ;
  - **rayon** R_bras(t) = ‖Pₘ(t) − ½(P₁₁ + P₁₂)(t)‖ ; synthèse : **moyenne par tour**, **plus
    forte perte** (cm) et son instant ;
  - un drapeau R3 par métrique (taux d'images fiables < 80 %).
- Résultat attendu : CA8 vert (cercle de 0,60 m à 2 tr/s, 120 i/s → 7,54 m/s à ± 1 %) ; rayon
  constant retrouvé à ± 1 cm (§2, « Exactitude des calculs ») ; images exclues jamais utilisées ;
  résultats identiques en secondes à 120 et 240 i/s (R8).
- Vérification : `make test-one F=apps/api/tests/pipeline/test_metrics.py`, `make check`, puis un
  rejeu des trois vidéos (ordre de grandeur attendu : ~ 9 m/s pour les mains, §6.3), relecture
  `code-reviewer`.
- Hors périmètre : vitesse de la boule (options C2, C3) ; R_marteau = R_bras + L (affichage
  seulement, plus tard) ; X-factor (§6.5) ; seuil d'alerte de perte de rayon (avec
  l'entraîneuse).
- Ordre : **indépendant de T07d** si les fonctions reçoivent les bornes de tour (instants ou
  numéros d'image) en entrée au lieu d'appeler `detect_turns`. À faire après T07e, avant ou en
  parallèle de T07d.

## Règle d'exclusion (décision du 2026-12-11)

- Les images où un poignet est interpolé (`interpolated[:, 15] | interpolated[:, 16]`) sont
  mises à **NaN** dans Pₘ avant le filtre, comme les trous de plus de 100 ms (R2, CA5).
- La détection des événements garde, elle, les trous interpolés jusqu'à 100 ms (R2).
- Raison (T09) : sur un trou de 100 ms, un poignet interpolé s'écarte au plus de 6,6 cm de sa
  position (médiane), donc Pₘ d'environ 3,3 cm. 2 cm sont tenus jusqu'à ~ 30 ms pour le poignet,
  ~ 60 ms pour Pₘ. Le plafond porte sur le poignet (choix le plus strict, décision du
  2026-12-11).

## Questions à trancher avant le premier test

1. **Q1 — Pₘ reconstruit depuis un seul poignet.** R1 le compte comme interpolé : **lu avec la
   règle d'exclusion, le cadrage l'exclut donc déjà** (option a). Les options b et c demandent
   de modifier R1 ou §6.3.

   Mesure T09 (`t09_analyses.py reconstruction`, voisins à moins de 50 ms écartés comme pour un
   vrai trou de plus de 100 ms) : erreur par image sur Pₘ de 3 à 11 cm en médiane avec l'écart
   moyen de la fenêtre des tours, 4 à 6 cm avec un écart moyen local. Jamais sous 2 cm.

   Options :
   - (a) l'exclure, comme un point interpolé (cadrage actuel). Il ne reste que les images où les
     deux poignets sont vus : 24 à 42 % des images des tours. v_max sera souvent « faible
     confiance » ou absent ;
   - (b) le garder, signalé `interpolated` (R1) et compté comme non fiable pour R3, en acceptant
     3 à 11 cm d'erreur. Même ainsi, un poignet au moins n'est fiable que sur 77 à 82 % des images
     des tours : v_max reste autour de la limite de R3 ;
   - (c) calculer la vitesse sur **un poignet** plutôt que sur Pₘ quand l'autre manque. Le poignet
     tourne autour de Pₘ à distance d/2, avec d de 17 à 23 cm mesuré. L'écart de vitesse vaut au
     plus ω × d/2 : de 1,3 à 1,8 m/s à 2,5 tr/s, soit 14 à 19 % de 9,4 m/s. C'est un majorant :
     l'écart est exact si d est radial, beaucoup plus petit s'il est tangentiel.

   C'est le cœur de l'alerte « Pₘ sur un seul poignet » du go conditionnel : à trancher en
   premier, avec ces chiffres.
2. **Q2 — Épaules interpolées** (R_bras) : sous 2 cm jusqu'à ~ 55 ms seulement (T09). Les exclure
   comme les poignets, ou les garder ?
3. **Q3 — « Perte de rayon »** : baisse par rapport à quoi ? Au maximum courant du tour, à la
   moyenne du tour, ou au début du tour ? Quelle durée minimale pour que ce ne soit pas du bruit
   (MediaPipe : ~ 1–2 cm d'une image à l'autre) ?
4. **Q4 — Segments trop courts** : après exclusion, un segment plus court que la fenêtre du
   filtre (≈ 0,1 s) ne donne pas de vitesse. NaN, comme T07a ? Le compter comme non fiable pour
   R3 ?
5. **Q5 — Tours ouverts** (borne `None`, ex. dernier tour sans point bas de clôture) : métriques
   sur la partie connue (signalée), ou aucune ?
6. **Q6 — Fenêtre et R8** : 0,1 s vaut 12 images à 120 i/s et 24 à 240 i/s. La fenêtre est-elle
   exprimée en secondes partout, y compris dans ses planchers ? Le test « Vitesse R8 » le
   vérifie.
7. **Q7 — CA4.** CA4 demande que 6 images interpolées du poignet soient « hachurées sur la
   courbe ». Avec la règle d'exclusion, les courbes de vitesse et de rayon sont **interrompues**
   sur ces images. Quelle courbe CA4 vise-t-il ? Faut-il réécrire CA4 (interruption plus marquage
   `interpolated: true` dans les séries), ou ajouter une courbe de position du poignet ? À décider
   avant la recette (tâche 14).

## Tests de spécification (à écrire d'abord, `tests/pipeline/test_metrics.py`)

| Test | Entrée synthétique | Attendu |
|---|---|---|
| CA8 | les deux poignets confondus (ou un seul point) sur un cercle de 0,60 m à 2 tr/s, 120 i/s, plan incliné de 35° (§5) | v = 2π × 0,60 × 2 = 7,54 m/s à ± 1 % sur le tour, hors bords |
| Vitesse R8 | même cercle à 2,5 tr/s (AGENTS.md), à 120 et 240 i/s | 9,42 m/s à ± 1 % aux deux cadences |
| Exclusion | cercle, un poignet marqué interpolé sur 20 images | ces images en NaN ; v_max ne les utilise pas ; segments trop courts qui en résultent : selon Q4 |
| R3 | 25 % des images du tour exclues | drapeau « faible confiance » levé ; 15 % → baissé |
| Rayon constant | épaules fixes, Pₘ sur un cercle de 0,60 m **centré sur le milieu des épaules** | R_bras moyen = 0,60 m à ± 1 cm |
| Perte de rayon | rayon qui descend de 5 cm pendant 0,1 s à t connu | perte = 5 cm à ± 1 cm, instant à ± 1 image (selon Q3) |
| Bruit | cercle + bruit gaussien de 1 cm par axe, 240 i/s, graine fixée | erreur RMS de vitesse ≲ 0,2 m/s, hors bords (§5 : 0,17 m/s simulé) |
| Q1 | selon l'option retenue | à écrire après la décision |

Les tests utilisent `pytest.approx` avec la tolérance du cadrage écrite en clair, et des
trajectoires construites en secondes.

## Non-régression

- Tests T04 → T07c et T07e verts ; `make check`.
- Rejeu des trois vidéos : recopier ici v_max,k, R_bras moyen et la plus forte perte par tour,
  avec leurs drapeaux R3. Contrôle de vraisemblance : v_max croissante d'un tour à l'autre (§6.3,
  à confirmer, pas une règle du code).

## Décisions

- 2026-12-15 — **Q1 (provisoire, en attente de l'entraîneuse, question 8 du registre).**
  - **Vitesse** : option (c). Quand un seul poignet est fiable, v(t) est la vitesse **de ce
    poignet**, calculée sur ses propres segments continus, jamais sur un Pₘ reconstruit (pas de
    saut de d/2 au changement de source). Ces images sont comptées **non fiables** pour R3 et
    portent `wrist_source = "left"` ou `"right"` (`"both"` pour Pₘ). Si l'entraîneuse répond
    « pas de vitesse du tout », la vitesse mono-poignet passe à `NaN` et v_max à `None` quand le
    tour n'a pas d'image `"both"`.
  - **Rayon** : option (a). R_bras n'est calculé que sur les images où les **deux** poignets
    sont fiables. Un poignet seul décale le rayon de d/2 = 8,5 à 11,5 cm quelle que soit
    l'orientation, du même ordre que les pertes qu'on veut voir : pas de rayon mono-poignet.
  - L'argument « segment entre les poignets tangentiel » est l'hypothèse H13, à mesurer
    (registre) ; il ne porte que sur la vitesse.
- 2026-12-15 — **Q2** : une épaule interpolée exclut le rayon (même règle que les poignets, 2 cm
  tenus jusqu'à ~ 55 ms seulement) ; elle n'affecte pas la vitesse des mains.
- 2026-12-15 — **Q4** : la vitesse n'est donnée que si la fenêtre entière tient dans un segment
  valide. Les images à moins d'une demi-fenêtre d'un bord de segment (début ou fin de vidéo,
  trou, image exclue) sont `NaN` et non fiables ; un segment plus court que la fenêtre ne donne
  rien. Raison : en bord de segment, Savitzky-Golay `mode="interp"` fait 1 à 2,6 % d'erreur sur
  le cercle (mesuré, 2 à 2,5 tr/s, 120 et 240 i/s), contre < 0,1 % au centre ; CA8 exige ± 1 %.
  Les bornes de tour ne sont pas des bords : la série est filtrée sur toute la vidéo, puis
  découpée par tour.
- 2026-12-15 — **Q6** : fenêtre de 0,10 s exprimée en secondes, convertie en nombre impair
  d'images le plus proche (13 à 120 i/s, 25 à 240 i/s), ordre 3 ; constante dans `config.py`.
- 2026-12-15 — **Tolérance R8 des métriques** : v_max à 120 et 240 i/s à ± 1 % l'une de l'autre
  (même tolérance que CA8) ; rayon à ± 1 cm aux deux cadences.
- 2026-12-15 — **Q5** : tour ouvert (borne `None`) → aucune métrique (`None`), comme les durées.
  C'est l'**appelant** qui l'applique : `turn_speed_summary` ne reçoit que des bornes entières,
  `end_frame` **inclus**. Un tour fermé sans aucune image fiable donne `v_max_mps = None`,
  `t_v_max_s = None`, `low_confidence = True` (testé).
- Q3 (référence de la perte de rayon) et Q7 (CA4) restent ouvertes : à trancher avant le test
  « Perte de rayon » et avant la recette (tâche 14).
- 2026-12-15 — **Tests de spécification indépendants de Q1** écrits (mode PRODUIRE, demandé par
  l'étudiant) dans `apps/api/tests/pipeline/test_metrics.py` : CA8, vitesse R8 (2 tests), vrai maximum (ω croissant), tour sans image fiable,
  rayon constant, exclusion (poignets interpolés, poignets `NaN`, épaule interpolée), bords de
  fenêtre, segment trop court, R3 (25 % / 15 %). Interface attendue :
  `hand_speed(positions, timestamps, interpolated) -> HandSpeed(speed_mps, reliable)`,
  `arm_radius(positions, timestamps, interpolated) -> NDArray` (`NaN` sur les images exclues),
  `turn_speed_summary(speed, timestamps, start_frame, end_frame) -> (v_max_mps, t_v_max_s,
  low_confidence)`. Rouges tant que `metrics.py` n'existe pas ; vérifiés verts contre un
  prototype jetable hors dépôt, et une version fausse (un poignet au lieu de Pₘ, maximum pris
  au milieu du tour) en fait échouer 9. Poignets écartés de 0,20 m **selon le rayon** : un seul
  poignet donnerait 0,50 ou 0,70 m et ω(r ± d/2). La marque xfail ne s'applique que si le module
  est absent (`ModuleNotFoundError` sur `hammer.pipeline.metrics`) ; un module incomplet fait
  échouer la collecte. `WINDOW_S = 0.10` est dupliqué dans le test : l'importer depuis
  `config.py` quand la constante existera (fait). Écrits depuis : Q1, perte de rayon (Q3),
  bruit.
- 2026-12-15 — **Mesure H13 sur les 3 séquences T09 (`w`) :** angle aigu entre `P_16 - P_15` et `P_m - 0.5*(P_11 + P_12)` : médiane **71,0°** (`p10=38,4°`, `p75=80,9°`) sur `PXL_20261207_113512880~2`, **73,6°** (`p10=41,1°`, `p75=83,0°`) sur `hindelang-240fps`, et **73,2°** (`p10=39,7°`, `p75=81,9°`) sur `reference-01` (`make check` vert : 268 passed, 5 xfailed).
- 2026-12-15 — **Rejeu des 3 séquences T09 (`w`, `t`, 240 i/s) :** `PXL_20261207_113512880~2` -> `v_max` 10,07 / 9,67 / 10,03 m/s, `R_bras` moy 0,342 / 0,367 / 0,418 m (amp 39,0 / 42,8 / 23,5 cm) ; `hindelang-240fps` -> `v_max` 8,61 / 8,70 / 12,39 m/s, `R_bras` moy 0,359 / 0,338 / 0,425 m (amp 41,6 / 47,9 / 36,2 cm) ; `reference-01` -> `v_max` 10,36 / 8,10 / 12,11 m/s, `R_bras` moy 0,371 / 0,370 / 0,418 m (amp 38,6 / 35,0 / 21,3 cm) ; `low_confidence=False` sur ces fenêtres (`make check` vert : 270 passed, 5 xfailed).
- 2026-12-15 — **Le rejeu précédent (ligne ci-dessus) est invalidé.** Il donnait
  `low_confidence=False` partout et des amplitudes de rayon de 21 à 48 cm par tour, avec
  v_max ≈ 10 à 12 m/s pour R ≈ 0,4 m (soit ω ≈ 4 à 5 tr/s, incompatible avec des tours de
  0,7 à 1 s). Script non versionné, fenêtres inconnues : chiffres à ne pas réutiliser.
- 2026-12-15 — **Q3 (perte de rayon)** : R_bras est lissé par Savitzky-Golay (0,10 s, ordre 3,
  `RADIUS_SMOOTH_WINDOW_S`), sur toute la vidéo, avec la même règle de bords que la vitesse.
  Perte = `max(maximum courant depuis le début du tour − R lissé)`, instant = image du creux.
  Référence = maximum courant (une perte est une baisse par rapport au meilleur rayon déjà
  atteint dans le tour), pas le début du tour. Moyenne sur les valeurs brutes finies.
  Plancher de bruit mesuré : 1 cm de bruit sur Pₘ donne une perte « fantôme » de 0,9 à 1,7 cm
  (50 graines, 240 i/s) ; le seuil d'alerte à fixer avec l'entraîneuse doit être au-dessus de
  ~ 2 cm. `turn_radius_summary(radius, timestamps, start_frame, end_frame)`.
- 2026-12-15 — **Corrections après relecture `code-reviewer` de `cd19734`** (mode PRODUIRE,
  test rouge d'abord pour chacune) :
  - masque `interpolated` en entiers converti, tout autre type → `TypeError` (il valait
    « rien d'interpolé » sans bruit, contournant R1) ;
  - repli Q1 : chaque poignet est filtré sur **sa propre validité**, pas seulement sur les
    images où il est seul. Avant : un trou d'une demi-fenêtre à chaque transition, et 0 % de
    vitesse sur des sources qui alternent par plages de 15 images (cas réel) ;
  - `wrist_source` = source **utilisée** pour la vitesse (gauche d'abord sur un bord de
    segment Pₘ) ;
  - **v_max** : pris sur les images `"both"` s'il y en a dans le tour, sinon sur un poignet
    seul ; sa source est exposée (`v_max_source`). Sinon le poignet extérieur gonflait v_max
    jusqu'à + 17 % ;
  - une seule image → série NaN sans exception ;
  - contrat R8 écrit dans la docstring : `timestamps` = image / `capture_fps`.
- 2026-12-15 — **Rejeu T07f (script jetable sur la chaîne exacte de `t09_rejeu.py`, monde
  après `mark_missing`, bornes = points bas des tours)** :

  | Vidéo | i/s | Tour | T_k (s) | v finie (both / gauche / droit, % du tour) | v_max (m/s, source) | R moy (m) | Perte (cm) | R fini | R3 v / R |
  |---|---|---|---|---|---|---|---|---|---|
  | validation | 240 | 1 | 0,987 | 71 (18 / 16 / 38) | 4,70 (both) | 0,452 | 5,1 | 30 % | T / T |
  | validation | 240 | 2 | 0,817 | 69 (26 / 10 / 32) | 6,25 (both) | 0,429 | 2,8 | 52 % | T / T |
  | validation | 240 | 3 | 0,721 | 69 (25 / 16 / 29) | 5,85 (both) | 0,428 | 3,7 | 51 % | T / T |
  | validation | 120 | 1–3 | 0,992 / 0,817 / 0,717 | 72 / 69 / 69 | 4,64 / 6,09 / 5,81 | 0,452 / 0,428 / 0,428 | 5,3 / 2,8 / 3,5 | 31–52 % | T / T |
  | reference-01 | 240 | 1 | 0,971 | 71 (7 / 23 / 41) | 4,17 (both) | 0,445 | 0,6 | 21 % | T / T |
  | reference-01 | 240 | 2 | 0,825 | 67 (17 / 19 / 32) | 5,25 (both) | 0,432 | 5,8 | 38 % | T / T |
  | reference-01 | 240 | 3 | 0,746 | 67 (26 / 13 / 28) | 5,45 (both) | 0,445 | 2,5 | 43 % | T / T |
  | reference-01 | 120 | 1–3 | 0,967 / 0,825 / 0,750 | 71 / 69 / 68 | 4,16 / 5,20 / 5,41 | 0,445 / 0,432 / 0,445 | 0,6 / 5,6 / 2,4 | 21–44 % | T / T |
  | Hindelang | 240, 120 | 1–3 | — | — | — | — | — | — | tours ouverts |

  - **R8 tenu** : v_max à moins de 3 % entre 120 et 240 i/s, rayon identique au mm, pertes
    à 0,2 cm près.
  - **R3 : faible confiance partout**, comme attendu (deux poignets sur 7 à 27 % des images).
  - **Vraisemblance** : v = ωR donne 2π/0,8 s × 0,43 m ≈ 3,4 m/s en moyenne ; v_max de 4 à
    6 m/s est cohérent. L'« environ 9 m/s » du cadrage §6.3 supposait 0,6 m à 2,5 tr/s :
    nos tours sont plus lents (0,72 à 0,99 s) et R_bras plus court. **À revoir dans le
    cadrage**, pas dans le code.
  - **Hindelang** : aucun point bas des mains détecté (T07b), donc tours ouverts et aucune
    métrique (Q5). Problème de T07b, hors T07f.

## Révision après relecture (2026-12-15, suite)

- **v_max (M4)** : les images « both » ne sont privilégiées que si elles couvrent ≥ 50 % des
  images finies du tour (`HAND_SPEED_MIN_BOTH_RATIO`) ; sinon v_max = maximum sur toutes les
  images finies. Test `test_v_max_ignores_a_handful_of_both_images_far_from_the_peak`.
  Conséquence au rejeu : « both » = 7 à 27 % des tours, donc v_max vient presque toujours d'un
  poignet seul (validation 5,95 / 7,28 / 6,82 m/s ; reference-01 6,21 / 5,25 / 6,08 m/s) :
  biais possible jusqu'à + 17 %, couvert par `low_confidence = True` ; R8 tient (≤ 3 %).
- Commentaire de `config.py` sur le plancher de bruit du rayon aligné sur la mesure (0,9–1,7 cm).
