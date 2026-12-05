# T01b — Docker Compose (tâche 1 du planning)
- Mode : PRODUIRE
- Départ : l'app se lance avec `make dev` (uv + npm en local) ; aucun fichier Docker. La tâche 1
  du planning reste « En cours : Docker Compose manquant ».
- Action : `compose.yaml` à la racine avec deux services, `api` (Python 3.12 + MediaPipe, :8000)
  et `front` (Vite en mode dev, :5173), plus `./data` monté dans l'API ; un `Dockerfile` et un
  `.dockerignore` par app ; cibles `make up` / `make down` ; section « Avec Docker » du README.
- Résultat attendu : `docker compose up --build` démarre les deux services ; `GET /health`
  répond `{"status": "ok", ...}` ; `api` passe « healthy » avant que `front` démarre ;
  `import mediapipe, cv2` réussit dans le conteneur `api`.
- Vérification : `make check` vert ; `docker compose up --build` puis
  `curl http://localhost:8000/health`, `docker compose ps`, import de mediapipe dans l'image ;
  temps du premier build mesuré (exigence de portabilité : moins de 5 min sur machine neuve).
- Hors périmètre : build de production du front (nginx), proxy ou CORS entre front et API (T10),
  téléchargement du modèle `.task` dans l'image, CI Docker.
- Décisions :
  - Front servi par Vite en mode dev, pas de nginx : suffit pour la démo, une brique de moins.
  - Base `python:3.12-slim` (Debian) : MediaPipe n'a pas de wheel pour Alpine.
  - `libgles2` et `libegl1` installées dans l'image (sinon `OSError: libGLESv2.so.2`, T03) ;
    `libgl1` et `libglib2.0-0` aussi : le `cv2` amené par mediapipe (opencv-contrib-python, non
    headless) lie `libGL.so.1` et `libgthread-2.0.so.0` (vérifié avec `ldd`).
  - API lancée sous `${HOST_UID:-1000}:${HOST_GID:-1000}`, passés par `make up` (bash n'exporte
    pas `UID`) : les fichiers de `./data` restent à l'utilisateur. `make up` crée `data/models`
    avant le montage (sinon Docker crée `data/` au nom de root).
  - Ports liés à `127.0.0.1` seulement : rien n'est exposé au réseau local (vie privée).
  - `.dockerignore` et `.gitignore` : extensions vidéo en majuscules aussi (`IMG_xxxx.MOV`).
  - `.env*` exclus des contextes de build ; `env_file` en forme longue → Compose ≥ 2.24.
  - uv épinglé (0.13.7, comme en local) ; dépendances installées avant le code pour le cache.
  - `./data` monté en bind, jamais copié dans une image ; `.dockerignore` exclut les vidéos.
  - `.env` chargé s'il existe (`required: false`) ; `DATA_DIR` forcé à `/app/data` dans le conteneur.
  - Healthcheck en Python (pas de curl dans l'image slim).
