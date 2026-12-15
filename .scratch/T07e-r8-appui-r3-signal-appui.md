# T07e — R8 sur les phases d'appui à 120 i/s ; R3 sur le signal d'appui
- Mode : APPRENDRE (code dans `apps/api/src/hammer/pipeline/events.py`, écrit par l'étudiant ;
  l'agent explique, questionne et relit — skill `tuteur`). Pour chaque partie : d'abord un test
  qui échoue, puis le correctif (AGENTS.md).
- Départ : `ec5e6f8` (T07a–T07c), constats de T09 (`.scratch/T09-validation-seuils.md`, sections
  « R8 à 120 i/s » et « Décisions »).
- Action :
  - **A (R8)** : une même phase d'appui doit être détectée entière à 120 comme à 240 i/s ;
  - **B (R3)** : `support_low_confidence` doit tenir compte des intervalles illisibles du signal
    d'appui.
- Résultat attendu :
  - A : rejeu `--decimate 2` de la validation, tour 1 avec sa pose (≈ 626, à ± 1 image) ; 1er appui
    de Hindelang en une seule phase ; résultats à 240 i/s inchangés (tableaux de T09) ;
  - B : règle écrite ici, puis testée ; valeurs attendues sur les trois vidéos recopiées ici avant
    le code.
- Vérification : `make test-one F=apps/api/tests/pipeline/test_events.py`, `make check`, rejeu des
  trois vidéos à 240 et 120 i/s (`scripts/t09_rejeu.py rejeu … [--decimate 2]`), relecture
  `code-reviewer`.
- Hors périmètre : la décision « est-ce un tour ? » (T07d) ; le retard des levers sur Luminy
  (attend H7) ; les seuils de T07a (gelés par T09).
- Ordre : **avant T07d**. B touche `detect_turns`, que T07d réécrit : le test de B protégera la
  refonte. Indice pour T07d : séparer la décision « quelles phases sont des tours » du calcul des
  métriques et des drapeaux, pour que le code de B survive.
- Recadrage (2026-12-11) : la cause de A est en amont de T07a (voir « Diagnostic de A »).
  Séquence : **B** → **T05b** (`.scratch/T05b-r8-inversions-120.md`) → **A réduite** → T07f → T07d
  → T07g.

## A — Phase d'appui scindée ou tronquée à 120 i/s (R8)

### Faits (T09, corrigés le 2026-12-11)

| Vidéo | Cadence | Zone illisible du signal d'appui | Phases détectées | Manuel |
|---|---|---|---|---|
| validation | 240 i/s | `(1191, 1244)` | `(1170, 1255)` | lever 1165, pose 1251–1253 |
| validation | 120 i/s | `(601, 616)` | `(585, None)`, puis rien jusqu'au lever suivant | pose ≈ 626 |
| Hindelang | 240 i/s | aucune dans le 1er appui | `(1479, 1554)` | lever 1482, pose 1555–1556 |
| Hindelang | 120 i/s | `(757, 770)` | `(739, None)` + `(None, 777)` | pose ≈ 778 |

- Les zones sont en convention T06 : bornes = dernière image fiable avant, première après.
- La zone de la validation tombe **au milieu** de l'appui aux deux cadences et se termine
  ~ 11 images avant la pose (≈ 45 ms à 240 i/s, ≈ 92 ms à 120 i/s).
- À 240 i/s, la phase traverse la zone ; à 120 i/s, elle s'arrête dessus. Sur la validation,
  aucune phase ne reprend après la zone ; sur Hindelang, une phase `(None, 777)` reprend.
- Attention : la liste « zones illisibles » imprimée par le rejeu réunit les zones du signal
  d'appui et celles des poignets. `(1176, 1252)` et `(588, 626)` sont des zones des **poignets** :
  elles ne touchent pas T07a.

### Ton hypothèse, à revoir

Tu as relevé que le plancher de 5 images de `_savgol_window_len` (`max(5, …)` ; il n'y a pas de
constante `_SAVGOL_MIN_LEN` dans le code committé) vaut 20,8 ms à 240 i/s et 41,7 ms à 120 i/s.
C'est juste, et c'est bien un écart à R8. Mais l'explication « il consomme les images valides
juste après la zone » reposait sur la zone des poignets. Avec la vraie zone, il reste ~ 92 ms
d'images valides entre la fin de la zone et la pose à 120 i/s : plus que la fenêtre.

Questions pour remonter à la cause :
1. Qu'est-ce qui, dans T07a, **termine** une phase quand une zone illisible apparaît en plein
   appui ? Pourquoi la même zone ne termine-t-elle pas la phase à 240 i/s ? Compare la longueur
   de la zone en secondes aux deux cadences, et les longueurs (en images ou en secondes) que le
   code compare à cette zone.
2. Sur la validation à 120 i/s, la partie après la zone dure ~ 11 images (≈ 92 ms) jusqu'à la
   pose. Quelle durée minimale une phase doit-elle avoir pour être gardée
   (`SUPPORT_MIN_DURATION_S`) ? Que deviendrait-elle si elle commençait sans lever ?
3. Pourquoi Hindelang garde-t-il `(None, 777)`, et pas la validation ?
4. D'où vient le plancher de 5 images ? Combien de points faut-il au minimum dans une fenêtre
   de Savitzky-Golay d'ordre 3, et pourquoi la fenêtre doit-elle avoir une longueur impaire ?
   À 120 i/s, 0,03 s fait 3,6 images : que faut-il céder, et que deviennent 60 et 30 i/s (R9 :
   « imprécis » sous 120 i/s) ?

### Diagnostic de A (mesure du 2026-12-11, avant tout code)

Segments `above_low` avant fusion, preuves de fusion et sort de chaque fragment, aux deux
cadences :

- **Validation T1.**
  - 240 i/s : T05 n'échange rien ; RF manquant 1192..1243 (0,2208 s) ; segments
    `(1182, 1191, max 0,397)` et `(1244, 1251, max 0,325)` ; `ground_contact=False`, talon
    0,168..0,897 → fusion → `(1170, 1255)`.
  - 120 i/s : `fix_left_right_swaps` inverse les pieds sur une grande plage, revient brièvement à
    « non inversé » sur 616..620 ; le trou passe sur LF (602..615, 0,125 s) plus un trou court
    RH/RF (616..620, interpolé par T06). Segments `(591, 601, max 0,590)` et
    `(622, 625, max 0,256)` ; `ground_contact=True` bloque la fusion (le talon prouvait pourtant
    la continuité) ; le 2ᵉ fragment meurt à `high` (0,256 < 0,30) → `(585, None)`.
  - **Cause : T05**, pas T07a → fiche T05b.
- **Hindelang T1.**
  - 240 i/s : RH marqué sur (1516, 1538), soit 24/240 = 0,1000 s → interpolé par T06 → aucune
    zone dans T07a → `(1479, 1554)`.
  - 120 i/s : la décimation retire l'image fiable 1515 ; le trou mesure 13/120 = 0,1083 s > 0,10 s
    → non interpolé → 12 NaN sur RH → `heel_ok=False` (légitime) ; le 2ᵉ fragment atteint 0,555
    ≥ 0,30 → `(739, None)` + `(None, 777)`.
  - `detect_turns` recolle déjà les deux fragments (`_group_support_events`) : 3 tours, R3
    T/F/T, **identiques à 240 i/s**. Au niveau des tours, il n'y a pas d'écart R8.
- Le plancher `max(5, …)` de `_savgol_window_len` n'est pas en cause dans A (il l'est dans B,
  voir plus bas).

### Tests à écrire d'abord (spécification, réduite après le diagnostic)

- **A1** devient un test **vert attendu** : avec une entrée propre (pas d'échange, talon présent
  dans la zone), T07a donne une seule phase complète aux deux cadences. Il prouve que T07a n'est
  pas en cause ; sa docstring le dit. À écrire après T05b.
- **A2** vérifie le recollement en T07c : deux fragments `(lever, None)` + `(None, pose)` en
  T07a (talon absent sur une zone de ~ 0,11 s) → un seul appui complet dans `detect_turns`, aux
  deux cadences.
- **A3** reste le garde-fou (pied reposé pendant la zone = vraie fin de phase).

### Spécification d'origine (avant le diagnostic, gardée pour mémoire)

Durées réelles des zones (convention T06) : validation 221 ms à 240 i/s et 125 ms à 120 i/s ;
Hindelang 108 ms à 120 i/s. Toutes dépassent `SUPPORT_MIN_DURATION_S` (0,10 s), et la phase de
la validation traverse pourtant entière la zone de 221 ms à 240 i/s.

- **A1** (cas de la validation) : trajectoire synthétique du pied droit, une phase d'appui
  simple de ~ 0,35 s ; zone illisible de ~ 0,12 à 0,22 s au milieu, qui se termine ~ 90 ms avant
  la pose ; échantillonnée à 240 puis à 120 i/s sur **la même chronologie en secondes**.
  Attendu : une seule phase, avec lever et pose, aux deux cadences ; instants égaux à une image
  (de la cadence la plus basse) près.
- **A2** (cas de Hindelang) : zone de ~ 0,11 s au milieu de l'appui, plus près de la pose ; même
  attendu.
- **A3** (garde-fou) : le pied **reposé** pendant une zone illisible doit rester une vraie fin de
  phase. La durée de la zone ne suffit pas à distinguer les deux cas (voir les durées
  ci-dessus). Question : qu'est-ce que le signal montre **de part et d'autre** de la zone, dans
  un cas et dans l'autre ? Écrire A3 une fois ce critère trouvé.
- Paramétrer les tests par la cadence (`@pytest.mark.parametrize("fps", [120.0, 240.0])`) et
  exprimer toutes les durées en secondes (R8).

## B — R3 sur le signal d'appui

### Ta proposition

> Si plus de 20 % du cycle d'appui tombe dans un intervalle illisible du signal d'appui, lever
> `support_low_confidence`, car `both_feet_tracked` seul ne détecte pas la perte d'un repère
> nécessaire au calcul de l'élévation relative.

### Ce que donnerait cette règle sur les vraies vidéos

Part de l'appui simple (images strictement intérieures entre lever et pose) en zone illisible du
signal d'appui :

| Vidéo | 240 i/s | 120 i/s |
|---|---|---|
| validation | 62 / 48 / 39 % | — / 48 / 39 % |
| `reference-01` | 40 / 38 / 61 % | 40 / 38 / 43 % |
| Hindelang | 0 / 0 / 0 % | 32 / 0 / 0 % |

Avec un seuil de 20 % sur l'intérieur de l'appui simple, **les six tours de Luminy passeraient
en « faible confiance »**, alors que T09 date leurs poses à ± 2 images.

### Questions à trancher avant le test

1. **Sur quelles images t_simple est-il « calculé » au sens de R3 ?** t_simple est la différence
   de deux instants. Quelles images servent réellement à le produire ?
2. **Quelle fenêtre ?** « Cycle d'appui » : l'appui simple [lever, pose], tout le cycle [lever,
   lever suivant], ou un voisinage de chaque événement ? Un seul drapeau couvre t_simple et
   t_double : la fenêtre doit convenir aux deux.
3. **Δ_k** (pose → point bas) : une zone illisible du signal d'appui juste avant la pose doit-elle
   aussi lever `delta_low_confidence` ?
4. **Compte** : en images (strictement intérieures, convention T06) ou en secondes (R8) ? Les deux
   coïncident-ils à 120 et 240 i/s ?
5. **Seuil** : R3 dit « moins de 80 % d'images fiables ». Exactement 20 % illisibles : faible
   confiance ou non ?

### Tests à écrire une fois les questions tranchées

- **B1** : zone qui couvre une grande part de la fenêtre retenue → drapeau levé.
- **B2** : zone hors de la fenêtre → drapeau baissé.
- **B3** : deux zones qui, cumulées, dépassent le seuil, chacune restant en dessous → drapeau levé.
- **B4** : exactement au seuil → valeur décidée à la question 5.
- **B5** : mêmes résultats à 120 et 240 i/s (même chronologie en secondes).
- Recopier ici, avant le code, les drapeaux attendus sur les trois vidéos (tableau ci-dessus
  rejoué avec la règle retenue) ; le rejeu final doit les retrouver.

### Règle retenue (2026-12-11)

- **Images qui calculent t_simple et t_double** : seulement les fenêtres autour des bornes datées
  (t_LD, t_PD, et t_LD,k+1 pour t_double), où agissent Savitzky-Golay et la descente de flanc.
  L'intérieur de l'appui ne date rien : c'est pourquoi Luminy est juste à ± 2 images malgré
  38–62 % de zone intérieure illisible.
- **Pourquoi `feet_all_finite` ne suffit pas** : un tronçon fini plus court que `window_len` reste
  NaN après Savitzky-Golay. Il est donc dans `unreadable_intervals` sans être vu par
  `feet_all_finite`.
- **Fenêtre en secondes, pas sur `foot_half_win`** : `foot_half_win` vaut 3 images (12,5 ms) à
  240 i/s et 2 images (16,7 ms, plancher `max(5, …)`) à 120 i/s, soit +33 %, ce qui ne respecte
  pas R8.
- **Fenêtre asymétrique de 50 ms**, élargie du côté où `_descend_flank` regarde (à l'extérieur de
  l'appui simple), demi-fenêtre Savitzky-Golay 0,015 s plus `flank_lookahead_s` 0,020 s :
  - lever : [t_LD − 35 ms, t_LD + 15 ms] ;
  - pose : [t_PD − 15 ms, t_PD + 35 ms] ;
  - mesure : une fenêtre symétrique de ± 35 ms mord déjà à 14 % dans une zone intérieure sur
    `reference-01` T2 (pose), contre 0 % avec la fenêtre asymétrique.
- **Compte** : intersection continue en secondes entre la fenêtre tronquée aux bornes de la vidéo
  `[max(t_0, w_lo), min(t_fin, w_hi)]` et chaque `[iv.start_time_s, iv.end_time_s]` :
  Σ max(0, min(w_hi, iv.end) − max(w_lo, iv.start)) / (w_hi − w_lo). Ce compte est cohérent avec
  T06 (signal inconnu entre les deux images fiables de bord), additif sur des intervalles
  disjoints, et invariant en cadence à intervalles physiques identiques (R8). **Réserve R8** :
  une vraie occlusion passée par la convention T06 s'allonge d'un pas (+4,2 ms = +8 % de la
  fenêtre à 240 i/s ; +8,3 ms = +17 % à 120 i/s) et peut donc basculer près du seuil de 20 %
  selon la cadence.
- **Évaluation par borne** : le drapeau est levé si **au moins une** borne utilisée par la
  métrique dépasse le seuil. Une borne propre ne doit pas diluer une borne illisible.
- **Seuil (R3)** : faible confiance si la part illisible est strictement supérieure à
  1 − `TURN_MIN_RELIABLE_RATIO` (avec tolérance `TURN_UNREADABLE_RATIO_TOL = 1e-9` dans
  `config.py`). Exactement 80 % fiable donne donc `False`.
- **Δ_k** : `delta_low_confidence` contrôle aussi `support_result.unreadable_intervals`, sur la
  seule fenêtre de t_PD. Les fenêtres de t_LD et `duration_low_confidence` ne changent pas.
- **B4** : la frontière vaut 10 ms sur 50 ms. Elle tombe sur 2 images entières à 200 i/s
  (dt = 5 ms).

### Drapeaux R3 attendus (duration / support / delta), recopiés avant le code

Le recouvrement de la fenêtre de 50 ms avec `unreadable_intervals` est de **0 %** sur chaque
borne datée des trois vidéos, à 240 et à 120 i/s. B ne change donc aucun drapeau réel :

| Vidéo | Cadence | T1 | T2 | T3 |
|---|---|---|---|---|
| `reference-01` | 240 et 120 | F/F/F | F/F/F | F/F/F |
| validation | 240 | F/F/F | F/F/F | F/F/F |
| validation | 120 (avant T05b) | F/T/T (pose None) | F/F/F | F/F/F |
| Hindelang | 240 et 120 | T/F/T | T/F/T | T/F/T |

## Décisions

- 2026-12-11 — Partie A recadrée : la cause est dans T05 (validation) et au bord des 0,10 s de
  T06 (Hindelang). Nouvelle fiche T05b, placée avant la clôture de A. A1 devient un test vert,
  A2 vérifie le recollement en T07c, A3 est gardé.
- 2026-12-11 — Le déplacement d'une image du seuil de 0,10 s de T06 à 120 i/s (24/240 = 0,1000 s
  contre 13/120 = 0,1083 s) est une limite normale d'échantillonnage, acceptable au regard de
  R8/R9.
- 2026-12-11 — Règle B retenue : voir « Règle retenue » ci-dessus.
- 2026-12-12 — **Bord de vidéo (partie B)** : la fenêtre asymétrique de 50 ms est tronquée à
  `[timestamps[0], timestamps[-1]]` (cohérent avec les fenêtres par image de
  `_compute_turn_confidence_flags`). Le hors-vidéo ne compte pas comme illisible et ne dilue pas
  un trou dans la portion couverte (`B7`).
- 2026-12-12 — **Réserve R8 sur les occlusions réelles** : le rallongement d'un pas dû à la
  convention T06 (+8 % à 240 i/s, +17 % à 120 i/s) peut faire basculer une occlusion courte près
  du seuil de 20 % selon la cadence — limite d'échantillonnage acceptée, comme pour les 0,10 s de
  T06.
- 2026-12-12 — **Rejeu final partie B** : `reference-01`, validation et Hindelang à 240 et
  120 i/s conformes au tableau des drapeaux attendus (0 % de recouvrement sur chaque borne
  datée, aucune régression).

## Clôture partie A réduite (2026-12-15, après T05b)

- **Critère d'acceptation R8 reformulé :** en équivalent `240 i/s`, la pose du tour 1 de la vidéo de validation tombe à `1255` à `240 i/s` (`5,2292 s`) et `628` (`628 × 2 = 1256`, `5,2333 s`) à `120 i/s`, soit un écart entre cadences de **`4,2 ms` (0,5 image à 120 i/s)**, bien sous la tolérance R8 d'une image de la cadence la plus basse (`8,33 ms`). L'écart au repérage manuel (`1251–1253`, soit `+16,7 ms` à `240 i/s` et `+20,8 ms` à `120 i/s`) relève du réglage T07a/T09 et non d'un biais de cadence R8.
- **Premier appui de Hindelang à `120 i/s` :** reste scindé en `[(739, None), (None, 777)]` en sortie de `detect_single_support_phases` (le trou du talon droit passant de `24/240 = 0,1000 s` à `13/120 = 0,1083 s > 0,10 s` en T06, `heel_ok=False` légitime), puis recollé en un seul tour (`739..777`, `t_simple = 0,317 s` vs `0,312 s` à `240 i/s`, drapeaux R3 `T/F/T` identiques) par `detect_turns`. T05b n'a pas altéré ce mécanisme.
- **Tests A1, A2, A3 ajoutés dans `apps/api/tests/pipeline/test_events.py` :** `test_t07e_a1_mid_support_toe_gap_with_visible_heel_fuses_consistently`, `test_t07e_a2_split_support_fragments_rejoin_in_detect_turns` et `test_t07e_a3_touchdown_inside_unreadable_gap_does_not_fuse_phases` passent tous au vert aux deux cadences (`120` et `240 i/s`) sans modification du code pipeline.
- **Note pour la suite (post-T07d) :** ouvrir la fiche d'ancrage absolu `H1/H2` (ex. `T07h`) avec son déclencheur en aval de `detect_turns` (drapeau R1 si `lifted_label` s'inverse par rapport à la latéralité du lanceur).

- 2026-12-15 — **Clôture T07e (M2, M3, B2) :** (a) A2 teste le recollement `detect_turns` sur des
  fragments ouverts, et un test dédié (`test_t07e_a2_t06_gap_threshold_boundary_240_vs_120_fps`)
  couvre la frontière T06 (`24/240 = 0,1000 s` vs `13/120 = 0,1083 s`) ; (b) la « tolérance d'une
  image » (`1/120 s = 8,33 ms`) est une convention de nos fiches (`.scratch/T05b-r8-inversions-120.md`
  et spécification T07e ci-dessus), non une règle de `docs/cadrage.md` ; (c) A3 impose un retour du
  talon au sol encadré par une élévation nette et vérifie les bornes en secondes ; (d) fiche
  `.scratch/T07h-ancrage-absolu-h1-h2.md` ouverte pour la suite post-T07d.
- 2026-12-15 — **A3 réécrit (mode PRODUIRE, demandé par l'étudiant).** Les versions précédentes
  ne passaient jamais par `_heel_proves_continuity` : talon `NaN` ou au sol sur tout le trou, donc
  pas de preuve positive, et le `and` court-circuitait la garde. Nouveau scénario : pointe
  illisible sur ]0,50 ; 0,70 s[, talon lisible levé au bord du trou puis au sol sur
  [0,55 ; 0,65 s]. Vérifié en mémoire à 120 et 240 i/s : la garde est appelée (et renvoie
  `False`) ; si on la force à `True`, les deux fragments fusionnent et A3 échoue.
