# T10 — API asynchrone, tâche de fond et SQLite (sprint 2, M1)
- Mode : PRODUIRE (`hammer/api/` et `hammer/analysis.py`, hors pipeline). `hammer.api` ne fait
  qu'orchestrer : aucun calcul (AGENTS.md).
- Départ :
  - `run_analysis` (T07g) analyse une vidéo et écrit `data/<id>/`, mais il crée lui-même son id ;
  - l'API ne connaît que `/health` ;
  - le contrat est au cadrage §7.2, le modèle de données au §7.3, les décisions d'architecture au
    §7.1 (BackgroundTasks, SQLite, une analyse à la fois).
- Action :
  1. `POST /analyses` (multipart : `video`, `captureFps`, `handedness`) renvoie **202**, avec
     `{id, status: "queued"}` et l'en-tête `Location`. La vidéo est rangée dans
     `data/<id>/video.mp4` ou `video.mov`, jamais sous le nom envoyé.
  2. La tâche de fond appelle `run_analysis(analysis_id=id, cache_dir=None, plots=False)`, sous un
     verrou qui garantit une analyse à la fois. Elle fait passer le statut de `queued` à
     `processing`, puis à `done` ou `failed` (R4), et met à jour l'avancement par étape.
  3. `GET /analyses/{id}` renvoie `summary.json` une fois l'analyse `done`, et sinon l'état lu
     dans SQLite.
  4. Routes `GET /analyses` (liste), `/series` et `/landmarks` (409 tant que l'analyse n'est pas
     finie).
  5. Au démarrage, toute analyse `queued` ou `processing` passe en `failed` (§7.1).
- Hors périmètre : `GET /analyses/{id}/video` (tâche 12, S2) et `DELETE` (tâche 13, S3).
- Cas d'échec :
  - 400 : formulaire invalide (cadence absente, nulle, négative ou non numérique ; vidéo absente),
    ou lanceur gaucher ;
  - 413 : fichier de plus de 300 Mo, ou plus de 30 s réelles (R7, mesurées avec la cadence
    déclarée, R8) ;
  - 415 : ni MP4 ni MOV, ou fichier illisible par OpenCV (R7, CA2) ;
  - 404 : id inconnu ou mal formé ;
  - 409 : séries ou points demandés avant la fin ;
  - échec de l'analyse : `failed`, avec un message court, et la vidéo est conservée.
- Vérification :
  - `make test-one F=apps/api/tests/api/test_analyses.py` ;
  - `make test-one F=apps/api/tests/test_analyze.py` ;
  - `make check` ;
  - essai réel avec `curl` sur `reference-01` : les KPI doivent être identiques à ceux du
    Jalon 1.
- Statut : fait (2026-12-15), en attente de relecture

## Décisions (2026-12-15, plan approuvé)

- **Configuration** : variables d'environnement lues par `os.environ`, sans pydantic-settings :
  - `DATA_DIR`, défaut `data/` du dépôt ;
  - `DATABASE_PATH`, défaut `DATA_DIR/hammer.db` ;
  - `MAX_UPLOAD_MB`, défaut 300 (R7) ;
  - `MAX_REAL_DURATION_S`, défaut 30 ;
  - `FRONT_ORIGIN`, défaut `http://localhost:5173`.
  - Écart signalé : `.env.example` porte `MAX_UPLOAD_MB=500`, et `DATABASE_URL` au lieu de
    `DATABASE_PATH`.
- **Codes d'erreur** :
  - 400 plutôt que le 422 de FastAPI, comme le prévoit le contrat ;
  - 413 aussi pour une vidéo de plus de 30 s réelles ;
  - un gaucher est refusé dès l'envoi (400), puisque le pipeline ne le traite pas encore.
- **Avancement** : il change par étape (0, puis 0,05, 0,9, 0,95 et 1). Le détail image par image
  demanderait un rappel dans `pipeline/pose.py`, en mode APPRENDRE : c'est proposé à l'étudiant,
  pas fait ici.
- **SQLite** : bibliothèque standard `sqlite3`, une connexion par appel. Chaque transition est
  gardée par `WHERE status = <précédent>` (R4). Ajout au §7.3 : une colonne `progress`.

## Réalisation

- **`analysis.py`** : `run_analysis` accepte `analysis_id` (dossier existant, sorties écrites
  dans `<id>/.partial/` puis déplacées, `summary.json` en dernier ; la vidéo reste en cas
  d'échec), `on_stage` et `model_path`. La CLI ne change pas.
- **`hammer/api/`** : `settings.py`, `store.py`, `uploads.py`, `worker.py` et `main.py`
  (`create_app(settings, pose_loader)`, l'application par défaut lit l'environnement).
- **Tests** : `tests/api/` (38 cas, dont 2 pour les réglages ; TestClient, pose synthétique) et 5 cas ajoutés à
  `tests/test_analyze.py`. Les utilitaires synthétiques sont dans `tests/synthetic_pose.py` et
  `tests/synthetic_mp4.py` (`pythonpath = ["tests"]` dans `pyproject.toml`). Mutations
  vérifiées : sans le verrou, sans la garde R4 ou sans le contrôle d'en-tête MP4 (cas d'un AVI
  renommé), un test échoue.
- **Défaut trouvé à l'essai réel, corrigé avec un test rouge d'abord** : les lignes de log JSON
  n'apparaissaient pas (uvicorn ne configure que ses loggers). `hammer.api` a maintenant son
  handler, au niveau `LOG_LEVEL`.

**Essai réel (2026-12-15)** : `uvicorn` sur le port 8765, avec `DATA_DIR` dans un dossier
temporaire.
- `POST` de `reference-01.mp4` (62 Mo, 240 i/s) : **202 en 0,34 s** (CA1 : moins de 2 s). Un
  `.txt` donne 415.
- Suivi : `processing` 0,05 pendant la pose, puis `done`. KPI **identiques au Jalon 1** :
  - 3 tours ;
  - T 0,971 / 0,825 / 0,746 s ;
  - Δ 220,8 / 233,3 / 187,5 ms ;
  - v 6,21 / 5,25 / 6,08 m/s ;
  - perte de rayon 0,6 / 5,8 / 2,5 cm.
- `/series` (108 ko) et `/landmarks` (1,35 Mo) répondent 200. Le dossier contient
  `video.mp4`, `summary.json`, `series.json` et `landmarks.json`.
- Serveur tué (`kill -9`) pendant la pose, puis redémarré : l'analyse passe en `failed`, avec
  « interrompue par un redémarrage du serveur ». `/series` répond 409 et la vidéo est conservée.

**Points ouverts** :
- ~~`.env.example` à aligner~~ : fait, voir M4 ci-dessous.
- Avancement image par image : il demande un rappel dans `pipeline/pose.py` (mode APPRENDRE).
- Le renommage `handsSpeedMaxMs` → `handsSpeedMaxMps` se fera avec le front (tâche 11).

## Relecture `code-reviewer` (2026-12-15)

Rien de bloquant. Chaque correctif est précédé d'un test rouge quand le défaut se teste.
- **M1, attente du verrou** : une analyse en file gardait un thread du pool d'anyio (40 au plus,
  partagé avec les GET). Au-delà de 40 envois, l'API se figeait. La tâche de fond attend
  maintenant sur un `anyio.CapacityLimiter(1)`, sans occuper de thread, et traite dans l'ordre
  d'arrivée. Test : au plus un thread emprunté pour 4 analyses, ordre d'arrivée respecté.
- **M2, limite par blocs** : le test du 413 passait par le contrôle de `Content-Length`. Un test
  direct de `save_upload` est ajouté.
- **M3, `Content-Length`** : cet en-tête compte aussi les autres champs du formulaire. Un fichier
  juste sous la limite était refusé. Le contrôle précoce garde maintenant une marge de 64 Kio, et
  la limite exacte reste celle de la copie. Le spool de Starlette dans le dossier temporaire est
  documenté au §7.2 et accepté pour un usage local.
- **M4, `.env.example`** : corrigé avec l'accord de l'étudiant (`MAX_UPLOAD_MB=300`,
  `DATABASE_PATH=./data/hammer.db`). Aucune autre référence à `DATABASE_URL` ni à 500 Mo dans le
  dépôt. Sous Docker (`WORKDIR /app`), `./data/hammer.db` tombe bien dans le volume `/app/data`.
- **B1** : le test vérifie maintenant que le message d'erreur ne contient pas de chemin absolu.
- **B2** : toute erreur après le passage à `processing` donne `failed` (test avec une synthèse
  incomplète).
- **B3** : `mkdir` est sorti du `try`, la fermeture de l'envoi précède `store.create`.
- **B4** : l'écriture, OpenCV et SQLite du `POST` passent par le pool de threads.
- **B5** : le logging est configuré au démarrage (`lifespan`), pas à l'import.
- **B6, nombre de trous** : il manque au log de fin ; l'écart est noté au cadrage §8.
- **B7, `.partial/`** : il peut rester après un `kill -9`. À effacer par `DELETE` (tâche 13),
  c'est noté au cadrage §7.2.
