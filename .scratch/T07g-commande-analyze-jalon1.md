# T07g — Commande `python -m hammer analyze` (Jalon 1) et planning réel
- Mode : PRODUIRE pour la CLI, l'orchestration et l'écriture des fichiers (hors
  `apps/api/src/hammer/pipeline/`) ; aucune logique de calcul hors du pipeline (AGENTS.md).
  Si l'orchestration va dans `pipeline/`, elle passe en mode APPRENDRE (voir Q1).
- Départ :
  - CLI `hammer` avec `info` (T01) et `annotate` (T08, T09) ;
  - chaîne T04 → T07c, plus T07e et T07f quand ils seront faits ;
  - `scripts/t09_rejeu.py` enchaîne déjà ces étapes (`_clean`), mais c'est un outil de validation
    hors du paquet.
- Action :
  1. `uv run python -m hammer analyze VIDEO --capture-fps N` lance MediaPipe, puis T05, T04, T06b,
     T07a, T07b, T07c/T07d et T07f. Il écrit dans `data/<id>/` :
     - `summary.json` : synthèse par tour et qualité, de même forme que `kpis` et `quality` du
       contrat d'API §7.2, pour que le sprint 2 les reprenne tels quels ;
     - `series.json` : t, vitesse des mains, rayon, hauteur du pied droit, événements,
       `interpolated`, `reliable` ;
     - `landmarks.json` : points image par image ;
     - les **courbes** (Jalon 1, §10), voir Q3.
     La commande imprime aussi la synthèse.
  2. Mettre à jour le planning de `docs/cadrage.md` §10 : statut et heures réelles des tâches 1
     à 9, et lignes des tickets hors estimation (T07d à T07g).
- Résultat attendu :
  - sur `reference-01`, la validation et Hindelang, `summary.json` redonne les tours, T_k, Δ_k et
    durées d'appui du rejeu T09, plus v_max et la perte de rayon de T07f ;
  - `--capture-fps` est obligatoire (R8) ; sous 120 i/s, la synthèse porte « imprécis » (R9) ;
  - aucune copie de la vidéo dans `data/` (vie privée) ;
  - le traitement tient en moins de 2 min pour 8 s à 240 i/s (KPI §9 ; mesuré : 79,7 s pour
    6,9 s de vidéo, voir plus bas).
- Vérification :
  - `make test-one F=apps/api/tests/test_analyze.py` ;
  - `make check` ;
  - un `analyze` réel par vidéo, avec le temps de traitement noté ici ;
  - relecture `code-reviewer`.
- Hors périmètre :
  - API, SQLite, tâche de fond (tâche 10) ;
  - page de résultats (tâche 11) ;
  - gauchers (`handedness` : `right` seulement pour l'instant).
- Ordre : **en dernier**. Le squelette peut toutefois être écrit dès T07e, avec les métriques
  disponibles. Il remplace alors `t09_rejeu.py` pour rejouer les vidéos pendant T07d et T07f.

## Questions à trancher

1. **Q1 — Où vit l'enchaînement des étapes ?** Il est partagé par la CLI et par la future tâche de
   fond de l'API. Options :
   - (a) un module `hammer/analysis.py`, hors du pipeline : mode PRODUIRE, l'agent l'écrit ;
     c'est de l'assemblage, pas un calcul ;
   - (b) `hammer/pipeline/analysis.py` : mode APPRENDRE, l'étudiant l'écrit.

   Recommandation : (a). AGENTS.md dit que le pipeline est « appelé par la CLI et par la tâche de
   fond » : un module d'assemblage au-dessus de lui respecte cette phrase.
2. **Q2 — Unités du JSON** : le code est en SI (s, m, m/s). Le contrat d'API §7.2 nomme
   `rightFootLeadMs`, `radiusLossMaxCm`, etc. Faut-il convertir dans `summary.json` (frontière
   d'affichage), ou garder le SI et laisser le front convertir ? Le contrat est à aligner dans
   les deux cas.
3. **Q3 — Courbes du Jalon 1** :
   - (a) PNG avec matplotlib. Il est déjà installé, mais seulement comme dépendance de
     mediapipe : l'importer directement oblige à le **déclarer** (skill `add-dependency`, à
     justifier) ;
   - (b) `series.json` seul, tracé plus tard par le front (tâche 11). Le Jalon 1 n'aurait alors
     pas de « courbes » ;
   - (c) un SVG écrit à la main : sans dépendance, mais plus de code.

   Recommandation : (a). Comme `analyze` trace les courbes à l'exécution, une dépendance de
   développement ne suffit pas : il faut un extra optionnel (par exemple `hammer[plots]`) et un
   import paresseux dans la commande, avec un message clair si l'extra manque. L'API n'en a pas
   besoin.
4. **Q4 — Identifiant de `data/<id>/`** : UUID v7, comme l'API (§7.3). Le nom de la vidéo est
   écarté : il vient de l'utilisateur, finirait tel quel dans un chemin, et peut porter des
   données personnelles (`PXL_<date>`). Reste à décider : imprimer l'identifiant, et faut-il un
   index local des analyses de la CLI ?
5. **Q5 — Cache MediaPipe** : réutiliser `data/t09/<vidéo>_pose.npz` s'il existe (option
   `--cache`), pour ne pas relancer 2 min de MediaPipe à chaque essai de T07d ?

## Tests (mode PRODUIRE, `tests/test_analyze.py`)

- Pas de vraie vidéo dans les tests unitaires : `estimate_pose` est remplacé par une
  `PoseSequence` synthétique (deux tours à réponse connue).
- Cas à couvrir :
  - `--capture-fps` absent : erreur claire ;
  - valeur ≤ 0 : refusée (`positive_float`) ;
  - fichiers écrits sous `data/<id>/` et nulle part ailleurs ; l'identifiant ne dérive pas du nom
    de la vidéo (test avec un nom contenant `../`) ;
  - forme de `summary.json` (champs de §7.2) ;
  - « imprécis » sous 120 i/s (R9) ;
  - métrique « faible confiance » propagée (R3) ;
  - points interpolés marqués dans `series.json` (R1) ;
  - unités cohérentes avec Q2.

## Planning et heures réelles (`docs/cadrage.md` §10)

- **Statuts** à mettre à jour d'après l'historique git :
  - tâche 7 : T07a à T07c faits ; T07d à T07g en cours ;
  - tâche 8 : fait (T08) ;
  - tâche 9 : fait (T09, avec les décisions du 2026-12-11) ;
  - tâche 2 : vidéos de Luminy tournées le 7 déc. **dans l'axe, caméra au ras du sol**, et non
    de côté comme le prévoyait le cadrage.
- **Heures réelles** : colonne « Réel (h) » vide. **Seul l'étudiant les connaît** : à fournir par
  tâche. Les dates des commits donnent les jours de travail, pas les heures.
- **Dépassement** : T07d, T07e, T07f et T07g ne sont pas dans les 8 h prévues pour le pipeline.
  À chiffrer, puis dire ce qui est coupé au sprint 2 (le cadrage prévoit S3, puis S2).

## Décisions et réalisation (2026-12-15, mode PRODUIRE)

Les 5 recommandations sont validées par l'étudiant :
- **Q1** : `hammer/analysis.py`, hors pipeline (assemblage seulement). Seul ajout au pipeline :
  `right_foot_height_tibia` (`events.py`), extraite de `detect_single_support_phases` qui
  l'appelle désormais (rejeu identique 6 sur 6) ; elle alimente `rightFootHeight`.
- **Q2** : unités du contrat §7.2 dans `summary.json` (s, ms pour Δ, m/s, m, cm pour la perte) ;
  SI dans `series.json`, avec un champ `units`. `handsSpeedMaxMs` garde le nom du contrat mais
  vaut des **m/s** (à renommer `handsSpeedMaxMps` au sprint 2, front et contrat ensemble).
- **Q3** : `curves.png` (matplotlib, import paresseux, backend Agg). Extra optionnel
  `plots = ["matplotlib>=3.11"]` ajouté selon la skill `add-dependency` (PyPI : organisation
  Matplotlib, 3.11.2 du 11 sept. 2026, licence PSF, ~210 M de téléchargements par mois ; déjà
  installé par mediapipe). Sans l'extra : JSON écrits, message `uv sync --extra plots`.
- **Q4** : UUID v7 écrit à la main (`uuid7`, RFC 9562 ; la bibliothèque standard ne l'a qu'en
  Python 3.14). Pas d'index local des analyses de la CLI (l'API aura SQLite).
- **Q5** : cache `data/t09/<stem>_pose.npz` relu s'il a la même `capture_fps` (sinon MediaPipe) ;
  `--no-cache` pour forcer. Aucun cache n'est écrit (rien hors de `data/<id>/`).

Commande : `cd apps/api && uv run python -m hammer analyze VIDEO --capture-fps N
[--handedness right] [--data-dir DIR] [--no-cache] [--no-plots]`. Gaucher refusé (hors
périmètre).

**Sorties** (`data/<id>/`) : `summary.json` (forme `GET /analyses/{id}` + `turns[]` détaillé avec
drapeaux R1, R3 et T07h ; `quality.imprecise` pour R9 ; `quality.anchoring`), `series.json`,
`landmarks.json` (points image `[x, y]` ou `null`, masque `interpolated`), `curves.png`.

**Rejeu réel** (à partir du cache, 240 i/s) :

| Vidéo | Tours | T_k (s) | Δ_k (ms) | v_max (m/s) | perte R (cm) | Temps |
|---|---|---|---|---|---|---|
| reference-01 | 3 | 0,971 / 0,825 / 0,746 | 220,8 / 233,3 / 187,5 | 6,21 / 5,25 / 6,08 | 0,6 / 5,8 / 2,5 | 0,6 s |
| validation (Luminy) | 3 | 0,987 / 0,817 / 0,721 | 183,3 / 183,3 / 166,7 | 5,95 / 7,28 / 6,82 | 5,1 / 2,8 / 3,7 | 0,6 s |
| Hindelang | 3 | — | — | — | — | 0,7 s |

Tours, T_k et v_max identiques au rejeu T09 / T07f. Tous les tours sont « faible confiance » (R3 :
moins de 80 % d'images avec les deux poignets, déjà constaté en T07f). Fichiers : ~1,4 Mo
(`landmarks.json`), ~90 ko (`series.json`), ~130 ko (`curves.png`), 4 ko (`summary.json`).
**Temps avec MediaPipe** (sans cache, relevé par l'étudiant le 2026-12-15) : `reference-01`
(1 661 images en 1920×1080, 6,9 s à 240 i/s, modèle Heavy, sans GPU) → **79,7 s**, soit environ
48 ms par image. Extrapolé à 8 s à 240 i/s (1 920 images) : **environ 92 s**, sous la cible de
2 min du KPI §9. Résultats identiques à ceux du cache (3 tours, mêmes T_k, Δ_k, v_max et perte de
rayon). Une seule mesure, sur une seule vidéo : pas encore un p95.

**Suites ouvertes, documentées sans bloquer** :
- **Hindelang** : T07b ne détecte aucun point bas → les 3 tours n'ont ni bornes ni T_k, Δ_k,
  v_max, rayon : `null` assumés dans `summary.json` (jamais 0) ; seules les durées d'appui
  restent. Correctif éventuel à ouvrir sur T07b (points bas des mains sur cette vidéo).
- **Vitesse des mains** : cadrage §6.3 aligné sur les mesures (5,2–7,3 m/s par tour, pics
  ponctuels 6,2–8,6 m/s). La fourchette « 8–12,4 m/s » évoquée par l'étudiant ne figure dans
  aucune mesure ni fiche : non reprise.
- **Levers** (+3 à +9 images, T09/H7) et **questions 1 à 11** de l'entraîneuse (priorité H1,
  H12, H14, H11) : en attente de son retour, sans changement de code.

**Tests** (`tests/test_analyze.py`, 23 cas, sans vraie vidéo) : uuid7 (version, variante, tri),
3 tours connus à 240 et 120 i/s (T, Δ, v, rayon), unités du contrat, R9, R3 (CA5) et agrégation
de chaque drapeau, R1 (CA4), tour ouvert → `null`, écriture sous `data/<id>/` seulement avec un
nom piégé, matplotlib absent, cache à la bonne et à la mauvaise cadence, CLI (`--capture-fps`
absent ou ≤ 0, gaucher refusé). Vérifiés par mutation (Δ en s au lieu de ms, seuil R9, drapeau
du rayon).

**Planning** : `docs/cadrage.md` §10 mis à jour (tâches 2, 7, 8, 9, ligne 9b hors estimation,
point de fin de sprint et coupes S3 puis S2) ; colonne « Réel (h) » **à compléter par
l'étudiant**.

## Révision après relecture (2026-12-15)

Chaque correctif est précédé d'un test rouge (`tests/test_analyze.py`, 32 cas).

- **Cache relu pour une autre vidéo de même nom (H-1)** : le cache n'est relu que si la cadence,
  le nombre d'images et la taille d'image correspondent à la vidéo (vérifié : identiques sur les
  3 vidéos réelles). `run_analysis` n'a **plus de cache par défaut** : seule la CLI le demande.
  L'API (tâche 10), dont toutes les vidéos s'appelleront `video.mp4`, ne relira donc jamais
  `data/t09/`. Le contrôle reste léger : pas d'empreinte du fichier.
- **Dossier partiel (M-1)** : écriture dans `data/.<id>.partial/` puis renommage en
  `data/<id>/` ; tout est supprimé en cas d'erreur. Un cache illisible et une `ValueError` du
  pipeline deviennent des `AnalysisError` ; la CLI rattrape aussi `OSError`.
- **R1 par courbe (M-2)** : `series.json.interpolated` est un dictionnaire de masques
  (`handsSpeed`, `radius`, `rightFootHeight`).
- **`quality` (M-3)** : `longestGapMs` est mesuré sur le même support que les ratios (tours
  fermés). Les définitions sont écrites dans le cadrage §7.2.
- **R3 composite (M-4)** : la règle reste dans `analysis.py` (simple OU des drapeaux calculés
  par le pipeline), mais elle est écrite comme règle dans le cadrage §7.2. À déplacer dans le
  pipeline si l'étudiant le souhaite.
- **Confiance toujours `low` (M-5)** : `turns[].lowConfidenceReasons` liste les métriques en
  cause (sur les vraies vidéos : `speed` et `radius` sur chaque tour, faute d'images
  où les deux poignets sont fiables ; `reliableRatio` 0,11 à 0,22, H13).
- **Gaucher (L-2)** : refusé dans `run_analysis` (`AnalysisError`), pas seulement dans la CLI.
- **`uuid7` (L-1)** : sans compteur monotone dans une même milliseconde (facultatif, RFC 9562),
  c'est écrit dans la docstring.
- **`right_foot_height_tibia` (L-3)** : valide `image_size`.
- **Tests (L-4)** : CA4 avec exactement 6 images, `AnalysisError` au lieu d'`Exception`, tests
  du cache d'une autre vidéo et de l'absence de dossier partiel.
- **Docs (L-6)** : le maximum par tour est mesuré sur 2 vidéos (Hindelang sans point bas).
