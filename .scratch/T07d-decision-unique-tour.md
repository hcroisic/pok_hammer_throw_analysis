# T07d — Une seule décision : « cette phase d'appui est-elle un tour ? »
- Statut : **terminé** (2026-12-15), en mode **PRODUIRE** à la demande de l'étudiant (code de
  `events.py` écrit par l'agent ; décisions Q1 à Q5 ci-dessous).
- Mode d'origine : APPRENDRE (code dans `apps/api/src/hammer/pipeline/events.py`, écrit par
  l'étudiant ; l'agent explique, questionne et relit — skill `tuteur`). Les tests de spécification
  (`tests/pipeline/test_events.py`, section T07d) sont écrits avant le code.
- Départ : `ec5e6f8` (T07c). `detect_turns` décide qu'une phase est un tour à plusieurs endroits
  (coupure de moulinets `first_cycle_idx`, `first_cycle_active`, chaînage arrière avant
  `first_lp`, cycle vide conservé ou non, récupération après `last_lp`). Ces règles ne s'accordent
  pas : quatre relectures de suite ont trouvé des cas où le nombre de tours saute quand on ajoute
  un point bas ou qu'un appui est raté, souvent sans drapeau (limites listées dans
  `T07-pied-droit-points-bas.md`, fin de la sous-section T07c). Les deux vraies vidéos
  (`reference-01`, Hindelang) ne déclenchent aucun de ces cas.
- Action : remplacer ces règles par **une seule décision**, prise sur les appuis d'abord, les
  points bas ne servant ensuite qu'à poser les bornes des tours.
- Principe retenu (2026-12-10) :
  1. **Chaîne rythmique des appuis.** La suite des tours est la chaîne de phases d'appui dont les
     levers consécutifs respectent la **cadence locale** (écart comparé à celui des voisins), et
     non un seuil absolu de 1,30 s.
  2. **Appui raté.** Un trou d'environ **2 × la cadence** dans la chaîne est un appui raté par
     T07a : on insère un tour vide **signalé** (`support_phase = None`, drapeaux R3 levés) au lieu
     de couper la chaîne.
  3. **Points bas = bornes seulement.** Une fois la chaîne fixée, chaque tour reçoit ses points bas
     d'ouverture et de clôture s'ils existent ; un point bas absent laisse la borne à `None` sans
     retirer le tour. Ajouter ou retirer un point bas ne change donc jamais quelles phases sont
     des tours (monotonie).
- Résultat attendu : les tests `test_t07d_*` passent (retirer `@_T07D_XFAIL` au fur et à
  mesure, `strict=True` fait échouer la suite dès qu'un test passe encore marqué) ; tous les tests
  T07c existants restent verts ; rejeu inchangé sur les vraies vidéos.
- Vérification : `make test-one F=apps/api/tests/pipeline/test_events.py`, `make check`, rejeu
  `reference-01` et Hindelang, puis relecture `code-reviewer`.
- Hors périmètre : T07a (détection des appuis) et T07b (points bas) ; calibration des seuils
  (T09) ; vitesse des mains et rayon.

## Liens avec T07e et T07f (2026-12-11)

- **T07e passe avant** : sa partie B ajoute un drapeau R3 dans `detect_turns` et le teste. La
  refonte doit garder ce test vert.
- Indice de conception : séparer la **décision** (quelles phases sont des tours, avec quelles
  bornes) du **calcul** des métriques et des drapeaux. La refonte touche alors la première partie
  sans réécrire la seconde, et T07f (vitesse, rayon) n'a besoin que des bornes des tours.
- Le rejeu des vraies vidéos à 120 i/s (`--decimate 2`) dépend de T07e (partie A) : avant
  T07e, le tour 1 de la validation y perd sa pose quelle que soit la décision de T07d.

## Scénarios de spécification

240 i/s, appuis de 80 images, cadence nominale de 192 images (0,80 s) entre levers, sauf mention.
« xfail » = test rouge marqué `@_T07D_XFAIL` ; « vert » = test T07c existant, à garder vert.

| Id | Points bas | Levers (durée d'appui) | Aujourd'hui (`ec5e6f8`) | Attendu | Test |
|---|---|---|---|---|---|
| A | 100 + 192·i, i = 0..4 | 160, 544, 736 (352 raté) | 4 tours | 4 tours, tour 2 vide signalé | vert : `test_detect_turns_reviewer_a_missed_second_turn_keeps_all_four_turns` |
| B | 200 + 192·i, i = 0..4 | 120 (50 img), 644, 836 | 2 tours | 2 tours (pas d'ajustement avant moulinets vides) | vert **sous réserve de Q2** : `test_detect_turns_reviewer_b_…` |
| C | 100, 292, 484 | 160, 352, 576 (60 img) | 2 tours | 2 tours, `t_double` du tour 2 = None | vert **sous réserve de Q1 et Q3** : `test_detect_turns_reviewer_c_…` |
| D | 700 | 160, 352, 544 | 3 tours | 3 tours, le dernier fermé sur 700 | vert : `test_detect_turns_reviewer_d_…` |
| Hindelang | 659, 1048 | 1479, 1669, 1815 (réels) | 3 tours à bornes None | inchangé | vert : `test_detect_turns_hindelang_with_distant_windup_low_points` |
| A1 | 508, 700, 892 | 160, 352, 736 (544 raté) | **1 tour** | 4 tours : 160, 352, vide signalé, 736 | `test_t07d_a1_…` |
| A2 | 100 | 160, 352, 620 (40 img) | **3 tours**, `t_double` = 0,783 s sans drapeau | 2 tours, `t_double` du tour 2 = None | `test_t07d_a2_n1_…[lp100]` |
| N1 (a) | 100, 292 | 160, 352, 620 (40 img) | **1 tour** | comme A2 : 2 tours (monotonie) | `test_t07d_a2_n1_…[lp100_292]` |
| N1 (b) | 100, 340, 600, 792, 984, 1176 (1368 non détecté) | 660, 852, 1044, 1236 | **3 tours** (dernier écarté) | 4 tours, le dernier avec `end_low_point = None` | `test_t07d_n1_…` |
| A3 | 100 + 192·i, i = 0..5 | 160, 736, 928 (544 et 352 ratés ?) | 4 tours sans le point bas 1060, **2 avec** | 2 tours (736, 928) avec ou sans 1060 : un trou de 3 × coupe la chaîne (Q2) | `test_t07d_a3_…` |
| N2 | 100, 292, 484, 676 | 160, 352, pas en 760 (2,13 ×) | 3 tours (cycle vide fantôme, `duration_low_confidence = False`) | pas court (< 0,8 × la durée médiane) : 2 tours ; durée normale : 4 tours dont un vide signalé (Q3) | `test_t07d_q3_…[40-2]`, `[80-4]` |
| N3 | 100, 340, 600, 792, 984, 1176, 1368 | 450 (dans le cycle 340 → 600), 660, 852, 1044, 1236 | 5 tours, tour 1 avec R3 `F/F/F` | inchangé : 5 tours (Q4, au rythme 0,91 ×, indiscernable d'un vrai 1er tour ; question H12 à l'entraîneuse) | aucun test (dépend de l'entraîneuse) |
| N4 | 900 | 160, 736 | 3 tours | 1 tour (736) : un seul point bas entre les appuis ne prouve pas l'appui raté ; départage par les points bas (2e relecture) | `test_t07d_q2_two_supports_far_apart_…` |

Pourquoi N2, N3, N4 et le nombre exact de tours de A3 n'ont pas de test : leur bonne réponse
dépend d'une décision métier encore ouverte. Un test écrit maintenant figerait une supposition
comme si c'était la spec.

## Questions à trancher avant d'écrire le code (étudiant)

- **Q1 — Cadence locale.** Comment l'estimer de façon robuste (voisins immédiats, médiane d'une
  fenêtre de levers) ? Quelle bande de tolérance autour de 1 × la cadence (les tours
  raccourcissent d'environ 10–20 % par tour, H8) ? Contraintes imposées par les scénarios, en
  écart entre levers rapporté à la cadence :
  - Hindelang (vrai lancer) : 1815 − 1669 = 146 img contre ~190, soit **0,77 ×** → doit rester
    dans la chaîne ;
  - C : 576 − 352 = 224 img contre 192, soit **1,17 ×** → doit sortir de la chaîne (pas de
    récupération), donc une bande **asymétrique**, environ [0,75 ; 1,15] ; une bande symétrique de
    ± 20 % ferait de ce pas un tour et casserait C ;
  - A2 et N1 (a) : **1,40 ×** → doit tomber hors de la bande « 1 × » **et** hors de la bande
    « ≈ 2 × » (sinon : un tour vide plus le pas, soit 4 tours) ;
  - A1 : 736 − 352 = 384 img, soit **2,00 ×** → dans la bande « ≈ 2 × » (un tour vide inséré).
  Si la bande retenue ne peut pas satisfaire toutes ces contraintes, c'est le test (ou le
  scénario) qu'il faut rediscuter, pas un seuil à ajuster pour faire passer un cas.
- **Q2 — Trous de 2,5 × la cadence et plus** (A3 à 3 ×, B à 2,73 ×, N4). Combien de tours vides inférer, et à partir
  de quel multiple considère-t-on que la chaîne est rompue (moulinets, pas isolé) ? Avec deux
  phases seulement (N4), aucune cadence n'est mesurable : que fait-on ?
- **Q3 — Pas après le lâcher** (C à 1,17 ×, A2 à 1,40 ×, N2 à environ 2,1 ×). Un pas proche
  de la cadence (C) sort-il par la bande de Q1 seule, ou faut-il un second critère ? Un pas à
  environ 2 × la cadence après le dernier tour (N2) est-il un tour avec un appui raté entre les
  deux, ou une récupération ? La durée d'appui (40–60 images contre 80) et le point bas qui le
  suit peuvent-ils trancher ?
- **Q4 — Pas pendant les moulinets** (N3, B). Un appui au rythme des tours mais dans un cycle
  de moulinets plus long que les suivants (1,08 s contre 0,80 s) est-il le premier tour ? La
  décroissance des durées de tour (H8) suffit-elle à l'écarter ?
- **Q5 — Bornes.** Quel point bas ouvre et ferme un tour de la chaîne quand il en existe
  plusieurs candidats, ou aucun (garder la règle de clôture de H12 et le rôle de
  `TURN_MAX_ENTRY_GAP_S`) ?

Questions à l'entraîneuse, déjà au registre (H12, question n° 6 de `docs/hypotheses-metier.md`) :
pas d'ajustement pendant les moulinets, pas de récupération après le lâcher. Elles fixent Q3 et Q4.

## Non-régression

- Valeurs de `reference-01` et de Hindelang inchangées (sous-section T07c, point 5).
- Tous les tests `test_detect_turns_*` existants restent verts, en particulier A, D, Hindelang,
  constats 1 à 4, H12 et CA5 ; R8 identique à 120 et 240 i/s.
- B et C restent verts **sous réserve** des réponses à Q1 à Q3 : s'ils passent au rouge, noter
  ici la décision qui les fait changer (et la réponse de l'entraîneuse si elle la fonde) avant de
  modifier leur attendu.

## Décisions (2026-12-15, mode PRODUIRE)

Code : `_collapse_close_phases`, `_build_support_chains`, `_select_turn_chain`,
`_drop_short_trailing_step` et `_assign_turn_bounds` dans `events.py`. La décision (quels appuis
sont des tours) est séparée du calcul : la boucle des métriques et des drapeaux R3 de
`detect_turns` n'a pas changé. Constantes `TURN_*` de T07d dans `config.py`.

- **Fragments** : deux levers à moins de 0,35 s (`TURN_MIN_SUPPORT_SPACING_S`) sont un même
  appui découpé ; on garde l'appui principal (`_select_primary_phase`).
- **Q1 — cadence locale** : chaque écart entre levers est comparé à l'écart précédent de la
  chaîne. Rapport dans [0,75 ; 1,15] : même chaîne. Dans [1,80 ; 2,30] : appui raté, un tour
  vide signalé est inséré et la référence devient l'écart / 2. Sinon : coupure. Premier écart
  d'une chaîne : gardé s'il fait ≤ 1,30 s ; sinon appui raté si son rapport à l'écart suivant
  (ou à la cadence des points bas) tombe dans [1,80 ; 2,30] ; sinon coupure. La bande « raté »
  commence à 1,80 et non 1,50 parce que le pas de récupération du constat 4 est à 1,68 × la
  cadence. Limite : un appui raté en fin de lancer, quand les tours raccourcissent vite, peut
  tomber vers 1,7 × et sera vu comme une coupure.
- **Q2** : un trou de plus de 2,30 × la cadence coupe la chaîne (moulinets, pas isolé ; A3 à
  3 ×, B à 2,73 ×). Avec deux appuis et aucune cadence (N4), seule la borne absolue de 1,30 s
  s'applique.
- **Choix de la chaîne** : la plus longue (tours vides compris). En cas d'égalité, celle qui a
  le plus de points bas dans [1er lever − 0,75 s ; dernier lever + 1,30 s], puis la plus tardive.
  C'est la seule exception au principe « points bas = bornes seulement » : un point bas ajouté
  peut départager deux chaînes **de même longueur**, jamais retirer un appui d'une chaîne plus
  longue.
- **Q3 — pas après le lâcher** : le dernier appui d'une chaîne est retiré s'il dure moins de
  0,8 × la médiane des autres (`TURN_LAST_SUPPORT_MIN_RATIO`), avec les tours vides qui le
  précèdent. Pas de 40 à 60 images contre 80 ; Hindelang 65/71 = 0,92 et reference-01 76/81 sont
  gardés. Un pas de récupération de durée normale à 2 × la cadence (N2 à 80 images) devient un
  tour : indiscernable sans l'entraîneuse.
- **Q4** (N3) : un appui au rythme des tours pendant les moulinets reste le 1er tour. La
  question va à l'entraîneuse (H12, question 6 du registre).
- **Q5 — bornes** : ancre = lever (pic en repli), tour vide = milieu de ses voisins. Clôture
  (H12) : 1er point bas strictement après l'ancre et avant l'ancre suivante, à ≤ 1,30 s.
  Ouverture : dernier point bas ≤ ancre et après l'ancre précédente ; au 1er tour, à ≤ 0,75 s.
  Tour de plus de 1,30 s : on garde la clôture, on retire l'ouverture.
- **Scénario CA9 corrigé** (`test_detect_turns_nominal_three_turns_and_end_to_end_ca9`) : le
  lever du tour 3 était en 586 (1,22 × la cadence) pour placer la pose 40 ms avant le point bas
  676. Il passe à 544 (au rythme), avec la pose en 624 et le point bas de clôture en 634 (tour 3
  plus court). On corrige le scénario, pas la bande (règle de Q1). Attendus inchangés.
- **Vérification** : 292 tests verts, plus aucun xfail ; les 5 tests `test_t07d_*` passent ;
  4 tests de décision ont été ajoutés (N2 ×2, N4, départage, fragments), d'abord rouges sauf le
  départage, déjà vert. Rejeu `t09_rejeu.py` sur validation, reference-01 et Hindelang, à 240 et
  120 i/s : **tableaux identiques** au rejeu d'avant la refonte (6 sur 6).

## Révision après relecture (2026-12-15)

La relecture `code-reviewer` a trouvé 3 défauts graves et 3 moyens ; chacun a d'abord un test
rouge, puis le correctif. Les décisions ci-dessus sont amendées ainsi :

- **Monotonie (H1)** : la cadence des points bas (médiane globale, moulinets compris) servait de
  référence au premier écart d'une chaîne ; ajouter un point bas de moulinet ou parasite pouvait
  retirer un appui. **Supprimée** : les points bas ne servent plus du tout au chaînage. Premier
  écart > 1,30 s : appui raté si son rapport à l'écart suivant plausible est dans [1,80 ; 2,30],
  ou, sans écart suivant, s'il fait ≤ 2 × 1,30 s ; sinon coupure. **N4 change : 3 tours**
  (160, vide, 736), sans consulter les points bas. Test `test_t07d_monotony_…` (3 variantes).
- **Appui sans lever (H2)** : l'ancre de chaînage d'un appui sans lever est pose − durée médiane
  des appuis (pic − demi-médiane en repli), et non plus le pic (biais ~ 0,17 s).
  `_chain_anchor_time`. Test `test_t07d_support_without_liftoff_keeps_the_rhythm`.
- **Appui caché en fin de chaîne (H3, régression)** : si le lever suivant attendu (dernière ancre
  + dernier écart) tombe dans une zone illisible des pieds, un tour vide signalé est ajouté
  (`_extend_over_occluded_supports`), puis borné par les points bas. Test
  `test_t07d_occluded_trailing_support_keeps_its_turn`. Un appui caché **en tête** n'est pas
  rattrapé (limite écrite).
- **Bande de chaînage (M1, M3)** : [0,75 ; 1,15] → **[0,70 ; 1,40]**. Le lever glisse d'un tour à
  l'autre (CA9 d'origine à 1,22) et ±1 image à 60 i/s fait ±15 % ; le pas court de C est retiré
  par Q3 (durée), le pas de récupération (1,68) reste hors bande. **Scénario CA9 d'origine
  rétabli** (lever 586, point bas 676) : la modification précédente masquait une régression.
  Test `test_t07d_turns_shortening_by_27_percent_stay_chained`.
- **Pas d'ajustement avant l'entrée (M2)** : premier écart plausible coupé si l'écart suivant
  fait moins de 0,70 × lui. Test `test_t07d_adjustment_step_before_entry_…`.
- **Vérification** : 300 tests verts ; rejeu des 3 vidéos à 240 et 120 i/s **identique** à la
  référence (6 sur 6).
- **Questions pour l'entraîneuse** (registre à compléter) : un tour peut-il durer plus de 1,4 × le
  précédent, ou moins de 0,7 × ? Un pas d'ajustement ~ 1,2 s avant l'entrée est-il fréquent ?

## Révision après la 2e relecture (2026-12-15) — état final

Ces décisions annulent celles de la section précédente quand elles les contredisent :

- **Premier écart trop long (H-b, M-b, constat 2)** : appui raté seulement si (a) son rapport à
  l'écart suivant plausible est dans [1,80 ; 2,30], ou (b) sans écart suivant plausible, s'il
  fait ≤ 2 × 1,30 s **et** qu'au moins deux points bas tombent entre les deux appuis (preuve d'un
  tour entier entre eux : constat 2). Sinon coupure. Des pas isolés tous les 2,5 s ne sont plus
  chaînés (H-b) ; **N4 = 1 tour** (736), un seul point bas entre les appuis.
- **Monotonie, formulation finale** : un point bas peut (1) départager deux chaînes de même
  longueur, (2) prouver un appui raté, (3) garder un dernier appui tardif (ci-dessous) ou un tour
  caché par une occlusion. Il ne retire jamais un appui **de sa chaîne**. Il peut en revanche,
  en allongeant une chaîne, la faire préférer à une autre : limite écrite, sans cas réel connu.
- **Pas de récupération tardif (M-a)** : un dernier appui à plus de 1,15 × l'écart précédent
  (`TURN_LATE_STEP_RATIO`) n'est gardé qu'avec un point bas de clôture à ≤ 1,30 s. CA9 (1,22) a
  le sien.
- **Occlusion en fin de chaîne (H-a)** : au plus **un** tour vide ajouté, et seulement si la zone
  illisible finit avant la fin de la vidéo ou qu'un point bas de clôture le prouve.
- **Fragments (M-c)** : regroupés par rapport au **dernier** membre du groupe (un appui découpé en
  3 fragments est un seul appui).
- **Tests ajoutés** (d'abord rouges) : pas isolés à 2,5 s, pas tardif à 1,35 ×, appui en
  3 fragments, occlusion jusqu'à la fin avec et sans point bas ; N4 et monotonie réécrits.
- **Vérification** : 305 tests verts ; rejeu des 3 vidéos à 240 et 120 i/s identique (6 sur 6).
- **Questions pour l'entraîneuse** (en plus des précédentes) : à quel délai après la dernière
  pose vient le pas de récupération ? Un pas d'ajustement ~ 2,4 s avant l'entrée est-il fréquent ?

## Révision après la 3e relecture (2026-12-15)

Chaque correctif est arrivé après un test rouge qui reprend le scénario de la relecture.

- **Appui découpé avec un point bas entre les fragments (H1, monotonie)** : `_recompose_group`.
  Quand l'appui principal d'un groupe n'a pas de lever, il est recomposé avec le lever d'un
  fragment (pose − lever ≤ 0,65 s). Un point bas parasite placé entre les fragments ne coupe
  plus la chaîne. Il peut encore servir de **borne** de clôture au tour, ce qui est le rôle des
  points bas : c'est la limite écrite de la détection des points bas (T07b), pas de T07d.
  Test : `test_t07d_split_support_with_low_point_between_fragments_keeps_chain`.
- **Regroupement glissant (H3)** : deux appuis complets de durée normale (≥ 0,8 × la médiane) ne
  sont jamais regroupés. Un fragment de bruit placé entre eux ne les fond plus en un seul appui.
  Test : `test_t07d_noise_fragment_never_merges_two_full_supports` (2 variantes).
- **Pas tardif après un appui raté supposé (H4)** : un dernier appui précédé d'un tour vide est
  tardif par construction. On ne le garde que si un point bas clôt cet appui ou le tour vide.
  Les pas à 1,85 et 2,20 × donnent 4 tours, et non plus 6.
  Test : `test_t07d_late_recovery_step_after_virtual_missed_support_is_dropped`.
  Le scénario du test de monotonie reçoit le point bas 1376, qui clôt le tour vide (sans lui,
  l'appui 1436 serait un pas tardif non prouvé). La note de Q3 sur N2 (« indiscernable ») est
  révisée : un pas à 2 × la cadence sans aucun point bas après est retiré ; avec le point bas
  qui clôt le tour vide, il reste un tour.
- **Brève coupure des pieds (H2)** : la zone illisible doit couvrir au moins la moitié de l'appui
  attendu [attendu ; attendu + durée médiane] **et** finir avant la fin de la vidéo. Sinon, il
  faut un point bas de clôture. Test : `test_t07d_brief_foot_glitch_after_last_turn_adds_no_turn`.
- **Pas de cascade (M1)** : si Q3 vient de retirer un pas court, la règle du pas tardif ne
  s'applique pas au tour restant (N1 tient pour un dernier tour un peu tardif).
  Test : `test_t07d_short_step_removal_does_not_cascade_to_late_last_turn`.
- **Docstring (B1)** : `_select_turn_chain` renvoie à la formulation de la monotonie.
- **Monotonie, formulation finale** : dans la décision, un point bas sert seulement à
  (1) départager deux chaînes de même longueur ; (2) prouver un appui raté, un pas tardif ou un
  tour caché ; (3) poser les bornes. En dehors de (1), en ajouter un ne retire jamais un appui.
  Dans la phase amont, `_group_support_events` refuse toujours de fusionner deux fragments
  séparés par un point bas, mais `_recompose_group` compense ce refus (avec le lever le
  plus tardif avant la pose, depuis la 4e relecture).
- **Vérification** : 312 tests verts. Le rejeu des 3 vidéos à 240 et 120 i/s est identique
  (6 sur 6). Les scénarios de `probe3.py` donnent tous l'attendu.
- **Questions pour l'entraîneuse** : un pas de récupération peut-il venir 1,8 à 2,3 tours après
  la dernière pose ? Les pieds sont-ils souvent masqués brièvement au lâcher ?

## Révision après la 4e relecture (2026-12-15)

Avis du relecteur : la décision se stabilise et n'a pas besoin d'être simplifiée. Les deux défauts
graves venaient de règles ajoutées à la 3e relecture. Chacun a d'abord eu un test rouge.

- **Recomposition (H-a)** : `_recompose_group` prend le lever **le plus tardif** avant la pose,
  et non le plus tôt. Avant, un lever de bruit (510) plus un point bas parasite (600) coupaient
  la chaîne : 5 tours tombaient à 3. Test : `test_t07d_split_support_with_noise_liftoff_…`.
- **Portée de H3 (H-b)** : deux appuis complets ne restent séparés que s'ils sont à ≥ 0,35 s
  l'un de l'autre. Avant, un appui parasite complet de 68 images, placé 70 images avant un vrai
  lever, coupait la chaîne (le biais de la médiane, calculée sur les fragments, aggravait le cas).
  Test : `test_t07d_full_parasite_support_closer_than_min_spacing_is_still_grouped`.
- **Preuve du tour vide (M-a)** : le point bas doit tomber dans [milieu + 0,5 u ; dernier lever],
  c'est-à-dire près de la clôture attendue du tour manquant. Avant, un point bas parasite juste
  après le milieu prouvait un tour vide de 0,38 s, plus court que H8.
  Test : `test_t07d_parasite_low_point_just_after_virtual_missed_turn_is_not_proof`.
- **Paire explicite de monotonie (B-c)** : sans le point bas 1376 → 2 tours ; avec → 4 tours.
  Test : `test_t07d_missed_last_support_needs_low_point_proof`.
- **Docstring de `_build_support_chains` (B-a)** et **commentaire de
  `TURN_LAST_SUPPORT_MIN_RATIO` (B-b)** alignés.
- **Vérification** : 316 tests verts. Le rejeu des 3 vidéos à 240 et 120 i/s reste identique
  (6 sur 6).
