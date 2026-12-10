# T07d — Une seule décision : « cette phase d'appui est-elle un tour ? »
- Mode : APPRENDRE (code dans `apps/api/src/hammer/pipeline/events.py`, écrit par l'étudiant ;
  l'agent explique, questionne et relit — skill `tuteur`). Les tests de spécification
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
| A1 | 508, 700, 892 | 160, 352, 736 (544 raté) | **1 tour** | 4 tours : 160, 352, vide signalé, 736 | xfail : `test_t07d_a1_…` |
| A2 | 100 | 160, 352, 620 (40 img) | **3 tours**, `t_double` = 0,783 s sans drapeau | 2 tours, `t_double` du tour 2 = None | xfail : `test_t07d_a2_n1_…[lp100]` |
| N1 (a) | 100, 292 | 160, 352, 620 (40 img) | **1 tour** | comme A2 : 2 tours (monotonie) | xfail : `test_t07d_a2_n1_…[lp100_292]` |
| N1 (b) | 100, 340, 600, 792, 984, 1176 (1368 non détecté) | 660, 852, 1044, 1236 | **3 tours** (dernier écarté) | 4 tours, le dernier avec `end_low_point = None` | xfail : `test_t07d_n1_…` |
| A3 | 100 + 192·i, i = 0..5 | 160, 736, 928 (544 et 352 ratés ?) | 4 tours sans le point bas 1060, **2 avec** | ajouter 1060 ne retire aucun appui des tours | xfail : `test_t07d_a3_…` (monotonie seule) |
| N2 | 100, 292, 484, 676 | 160, 352, pas en 760 | 3 tours (cycle vide fantôme, `duration_low_confidence = False`) | **à trancher** (voir Q3) | aucun test : attendu non fixé |
| N3 | 100, 340, 600, 792, 984, 1176, 1368 | 450 (dans le cycle 340 → 600), 660, 852, 1044, 1236 | 5 tours, tour 1 avec R3 `F/F/F` | **à trancher** (voir Q4, H12) | aucun test : attendu non fixé |
| N4 | 900 | 160, 736 | 3 tours | **à trancher** (voir Q2) | aucun test : attendu non fixé |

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
