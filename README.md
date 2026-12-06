# POK — Analyse vidéo du lancer de marteau

Une vidéo de lancer → des KPI par tour : avance du pied droit sur le point bas, durées d'appui,
vitesse des mains, rayon. Projet de 20 h, parcours Do-IT, Centrale Méditerranée.

## Démarrer

```bash
cp .env.example .env
make setup      # une fois : dépendances de l'API (uv) et du front (npm)
make dev        # API http://localhost:8000/health · front http://localhost:5173
make check      # lint + typage + tests, comme la CI
make help       # toutes les commandes
```

Prérequis : git, make, uv, Node 22, jq (utilisé par les hooks de l'agent).

## Avec Docker

```bash
make up         # docker compose up --build : API http://localhost:8000/health · front http://localhost:5173
make down       # arrête les conteneurs
```

Prérequis : Docker avec Compose ≥ 2.24. Passer par `make up` : il crée `data/` (sinon Docker le
crée au nom de root) et lance l'API sous ton utilisateur ; un `docker compose up` direct la lance
sous 1000:1000 (ou `HOST_UID`/`HOST_GID` exportés). Les ports ne sont ouverts que sur
`127.0.0.1`. Sous WSL, activer l'intégration de la distribution dans
Docker Desktop (*Settings → Resources → WSL integration*). Le dossier `data/` est monté dans le
conteneur de l'API, jamais copié dans l'image : les vidéos restent sur la machine. Le modèle
MediaPipe (`pose_landmarker_heavy.task`) y est attendu dans `data/models/`.

## Repérage manuel des appuis (tâche 8)

```bash
cd apps/api && uv run python -m hammer annotate ../../data/videos/<video>.mp4 --capture-fps 240
```

Lecteur image par image, en local seulement (pas dans Docker : il ouvre une fenêtre). Sous WSL,
la fenêtre Qt de `cv2` demande deux bibliothèques système absentes d'une Ubuntu minimale :
`sudo apt-get install -y libsm6 libice6` (dans un vrai terminal, pour le mot de passe).

## Où trouver quoi

- Cadrage (besoins, règles, critères) : `docs/cadrage.md`
- Journal de séance : `docs/journal.md`
- Tickets : `.scratch/` · prompts de départ : `prompts/`
- Instructions pour les agents : `AGENTS.md` (+ `CLAUDE.md` pour Claude Code)
