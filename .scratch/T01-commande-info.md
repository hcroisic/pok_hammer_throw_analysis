# T01 — Commande `hammer info`
- Mode : PRODUIRE (premier cycle complet avec l'agent)
- Départ : `uv run python -m hammer` n'a aucune sous-commande.
- Action : `uv run python -m hammer info <video> [--capture-fps N]` lit la vidéo avec le `cv2`
  fourni par mediapipe (à ajouter avec la skill `add-dependency`).
- Résultat attendu : nombre d'images, cadence du fichier, durée du fichier ; avec `--capture-fps`,
  durée réelle = images / cadence de capture (règle R8).
- Vérification : test sur une courte vidéo synthétique générée par le test (aucune vraie vidéo) ;
  `make check` vert.
- Hors périmètre : détection de pose, API, front.
- Décisions :
  - `mediapipe` 1.2.2 ajouté (apporte `opencv-contrib-python`, donc `cv2`) ; accord donné.
  - Lecture dans `hammer/video.py`, hors `pipeline/` (mode PRODUIRE), réutilisable par l'API.
  - Cadence fichier nulle ou absente → durée fichier NaN (point manquant = NaN).
  - `--capture-fps` doit être fini et > 0 (NaN et inf refusés) ; erreur argparse, code 2.
  - Nombre d'images NaN/inf/≤ 0 → `VideoError`. Pour MP4/MOV c'est une estimation du conteneur :
    les durées du pipeline (CA10) devront compter les images réellement lues.
  - `numpy` est importé par les tests mais arrive via mediapipe (non déclaré en direct).
  - Vidéo absente ou illisible → message sur stderr, code 1.
  - Vidéo de test : MJPG en `.avi` générée dans `tmp_path` (fixture `synthetic_video`, `tests/conftest.py`).
