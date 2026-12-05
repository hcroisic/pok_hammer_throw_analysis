# Image de l'API : FastAPI + MediaPipe. Construite par `docker compose` depuis la racine.
# Base Debian (glibc) : MediaPipe ne publie pas de wheel pour Alpine (musl).
FROM python:3.12-slim

# MediaPipe charge libGLESv2/libEGL même sur CPU (sinon OSError au chargement, journal T03) ;
# le cv2 qu'il installe (opencv-contrib-python, non headless) exige libGL et libgthread.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgles2 libegl1 libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# uv épinglé sur la version utilisée en local.
COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    DATA_DIR=/app/data

WORKDIR /app

# 1) Dépendances seules : cette couche reste en cache tant que uv.lock ne change pas.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project

# 2) Code du projet.
COPY src ./src
RUN uv sync --frozen --no-dev

# Exécution sous un UID sans compte (compose.yaml) : HOME inscriptible pour les caches
# (matplotlib, importé par mediapipe). Défini après les installations, faites en root.
ENV HOME=/tmp

EXPOSE 8000
CMD ["/app/.venv/bin/uvicorn", "hammer.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
