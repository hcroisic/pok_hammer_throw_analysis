# Seuil minimal de visibilité MediaPipe
# Source : docs/cadrage.md, section 5, étape 3 (à revalider en T09).
MIN_VISIBILITY: float = 0.5

# Vitesse maximale crédible d'une articulation en m/s
# Source : docs/cadrage.md, section 5, étape 3 (à revalider en T09).
MAX_LANDMARK_SPEED_MPS: float = 20.0

# Cadence de capture maximale supportée (en images/s)
# Contrainte MediaPipe : timestamp_ms entier strictement croissant (int(i * 1000 / fps)).
MAX_CAPTURE_FPS: float = 1000.0
