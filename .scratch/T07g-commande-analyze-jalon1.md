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
  - le traitement tient en moins de 2 min pour 8 s à 240 i/s (KPI §9, temps à relever).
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
