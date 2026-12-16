# apps/api — pipeline, CLI et API

## Commandes (depuis la racine)
- Un test : `make test-one F=apps/api/tests/test_health.py`
- CLI : `cd apps/api && uv run python -m hammer --help`

## Organisation prévue (à tenir à jour)
- `src/hammer/pipeline/` (mode APPRENDRE) : `pose.py` (MediaPipe), `cleaning.py` (occlusions,
  inversions), `interpolation.py` (spline, Savitzky-Golay), `events.py` (points bas, appuis),
  `metrics.py` (KPI par tour), `config.py` (seuils).
- `src/hammer/video.py` (mode PRODUIRE) : métadonnées vidéo via `cv2` (`hammer info`, T01).
- `src/hammer/annotate.py` (mode PRODUIRE) : lecteur image par image pour le repérage manuel
  (`hammer annotate`, T08) ; n'écrit rien, imprime le JSON à recopier dans `fixtures/reference/`.
- `src/hammer/analysis.py` (mode PRODUIRE) : enchaîne le pipeline et écrit `data/<id>/`
  (`hammer analyze`, T07g ; appelé par l'API, T10).
- `src/hammer/api/` (mode PRODUIRE, T10) : `main.py` (routes, `create_app`), `settings.py`
  (variables d'environnement), `store.py` (SQLite, sans ORM), `uploads.py` (R7, 413/415),
  `worker.py` (tâche de fond, une analyse à la fois).
- `tests/` en miroir de `src/hammer/` ; `tests/fixtures/reference/` en lecture seule.
  `tests/synthetic_pose.py` et `tests/synthetic_mp4.py` sont partagés (`pythonpath = ["tests"]`) ;
  `tests/synthetic_video.py` (T12) fabrique la WebM des tests Playwright du front.

## Conventions
- Typage complet (mypy) ; numpy et scipy pour le calcul.
- Seuils (visibilité 0,5 ; saut 20 m/s ; trou max 100 ms) dans `pipeline/config.py`, jamais en dur.
- Tests du pipeline sur trajectoires synthétiques à réponse connue (cercle de 0,6 m à 2,5 tr/s),
  avec tolérances explicites (`pytest.approx`) ; jamais de vraie vidéo dans les tests unitaires.
