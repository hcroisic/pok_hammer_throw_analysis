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

## Utiliser l'application

1. `make dev`, puis ouvrir http://localhost:5173.
2. Déposer une vidéo MP4 ou MOV et **déclarer la cadence de capture** (240 pour un ralenti
   exporté à 30 i/s : sinon toutes les durées sont fausses, règle R8).
3. La page suit l'analyse jusqu'à « Terminée », puis affiche le tableau par tour, les courbes et
   la vidéo avec le squelette (pas à pas par image ou par événement).

En secours, sans le front (même pipeline, écrit dans `data/<id>/`) :

```bash
cd apps/api && uv run python -m hammer analyze ../../data/videos/<video>.mp4 --capture-fps 240
```

Tests du navigateur, hors `make check` : `make e2e-setup` (une fois), `make e2e`,
`make screenshots`.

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

## Limites connues

- **Poignets** : souvent sous le seuil de visibilité (0,5) derrière le filet. Les images
  manquantes sont interpolées (hachures, orange sur la vidéo), ou laissées vides au-delà de
  100 ms, et le tour passe alors en « faible confiance ».
- **Levers du pied droit (H7)** : détectés 3 à 9 images après le repérage manuel ; le critère est
  en attente de l'avis de l'entraîneuse. Les poses et l'avance du pied droit sont tenues.
- **CA6 sans marge** : sur `reference-01`, dont la cadence n'est pas constante, le squelette a une
  image d'écart avec l'image affichée (au plus 1 image, comme le demande le critère).
- **Suppression d'une analyse (T13, CA7)** : non implémentée, coupée au sprint 2. Effacer à la main
  `data/<id>/` et la ligne de la base SQLite.
- **Navigateur** : les vidéos HEVC d'iPhone ne se lisent pas dans Chrome (message affiché, mesures
  valables) ; utiliser Safari ou exporter en H.264.

## Rétrospective

- **Ce qui a marché** : le spike MediaPipe de la 3e heure (go conditionnel) a évité de construire
  l'application sur une hypothèse fausse. Les tests sur données synthétiques à réponse connue
  (cercle, pied posé 40 ms avant) ont rendu les critères vérifiables.
- **Ce qui a coûté** : le pipeline a dépassé l'estimation (inversions à 120 i/s en T05b, décision
  de tour en T07d avec 4 relectures). Les relectures `code-reviewer` et `ui-reviewer` ont trouvé
  de vrais défauts (test CA6 instable, mise en page sur téléphone).
- **Vie privée tenue** : aucune vidéo dans le dépôt, des tests de bout en bout sur une vidéo de
  synthèse fabriquée à la volée.
- **À refaire autrement** : faire tôt un essai manuel sur une vraie vidéo ; filmer à cadence
  constante ; trancher plus tôt les questions métier avec l'entraîneuse.
