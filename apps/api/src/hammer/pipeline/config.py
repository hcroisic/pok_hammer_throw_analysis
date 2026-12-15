# Seuil minimal de visibilité MediaPipe
# Source : docs/cadrage.md, section 5, étape 3 (à revalider en T09).
MIN_VISIBILITY: float = 0.5

# Vitesse maximale crédible d'une articulation en m/s
# Source : docs/cadrage.md, section 5, étape 3 (à revalider en T09).
MAX_LANDMARK_SPEED_MPS: float = 20.0

# Cadence de capture maximale supportée (en images/s)
# Contrainte MediaPipe : timestamp_ms entier strictement croissant (int(i * 1000 / fps)).
MAX_CAPTURE_FPS: float = 1000.0


# Correction des inversions gauche/droite (T05 — seuils à valider en T09)
SWAP_COLLAPSE_DIST_M: float = 0.16  # distance L-R sous laquelle la pose est effondrée (m)
# Distance 3D L-R (en mètres) au-delà de laquelle une image sert d'ancre de décision ;
# la bande grise [SWAP_COLLAPSE_DIST_M, SWAP_CLEAN_DIST_M[ est sautée comme borne (T05b).
SWAP_CLEAN_DIST_M: float = 0.25
SWAP_PENALTY_M: float = 0.10  # pénalité fixe par changement d'état et par paire valide (en mètres)
# Plafond d'interpolation par spline cubique de R2 (100 ms) : impose une cadence > 10 i/s
# (en pratique >= 25 i/s ; sous 10 i/s, aucune référence n'est assez fraîche pour voter).
# Réutilise INTERP_GAP_TOL_S pour la frontière float64 (dt > max_ref_age_s + tol)
SWAP_MAX_REF_AGE_S: float = 0.1

# Paires symétriques (gauche, droite) de la jambe dans MediaPipe Pose
LEG_LANDMARK_PAIRS: tuple[tuple[int, int], ...] = (
    (25, 26),  # genoux
    (27, 28),  # chevilles
    (29, 30),  # talons
    (31, 32),  # pointes de pieds
)
DEFAULT_SWAP_GROUPS: tuple[tuple[tuple[int, int], ...], ...] = (LEG_LANDMARK_PAIRS,)

# Interpolation des trous courts par spline cubique (T06 — R2)
MAX_INTERP_GAP_S: float = 0.1  # plafond de durée d'un trou (t_apres - t_avant) en secondes
INTERP_GAP_TOL_S: float = 1e-9  # tolérance flottante sur la frontière (ex. 12/120 s)
INTERP_MIN_SEGMENT_POINTS: int = 4  # minimum pour une vraie spline cubique not-a-knot

# Durée minimale (t[end] - t[start]) d'un îlot fiable strictement intérieur entre deux trous NaN :
# sous 30 ms (~1/10 de tour), une réapparition est trop brève pour garantir un raccrochage fiable
# et servir d'ancre à la spline cubique sans contourner la limite R2 de 100 ms.
INTERP_MIN_ISLAND_S: float = 0.03

# Détection des phases d'appui simple (T07a)
# Seuils normalisés en longueurs de tibia — réglés sur Hindelang (240 i/s),
# à valider en T09 sur une seconde vidéo.
SUPPORT_HIGH_THRESHOLD_TIBIA: float = 0.30
SUPPORT_LOW_THRESHOLD_TIBIA: float = 0.15
SUPPORT_MIN_DURATION_S: float = 0.10
SUPPORT_FLANK_SLOPE_THRESHOLD_TIBIA_PER_S: float = 2.5
SUPPORT_FLANK_LOOKAHEAD_S: float = 0.02  # fenêtre de patience (s) pour traverser une pause
SUPPORT_SAVGOL_WINDOW_S: float = 0.03  # ~7 images à 240 i/s (ordre 3)
SUPPORT_GROUND_THRESHOLD_TIBIA: float = 0.08  # hauteur max pour valider un retour au sol
SUPPORT_MIN_DOUBLE_SUPPORT_S: float = 0.08  # durée min d'un double appui entre deux bosses

# Fenêtre précédant le lever utilisée pour estimer le niveau de sol local (médiane signée).
SUPPORT_PRE_LIFTOFF_WINDOW_S: float = 0.10

# Nombre minimal d'images contiguës avant le lever pour estimer le plancher de pose par médiane
# (minimum statistique pour qu'un point bruité isolé ne dicte pas le plancher).
SUPPORT_MIN_PRE_LIFTOFF_SAMPLES: int = 3

# Seuil de retour au sol du talon (écart signé talon G - talon D, en tibia) pour valider un pont
# à travers un trou de la pointe : sur reference-01, le double appui s'étale de -0,31 à +0,28 tibia
# (H7 : le talon reste plus haut que la pointe), contre 0,54-0,86 en milieu d'appui simple.
SUPPORT_HEEL_GROUND_THRESHOLD_TIBIA: float = 0.30

# Amplitude minimale de remontée du talon après un passage sous le seuil sol pour caractériser un
# nouveau lever caché dans un trou de la pointe (aligné sur le seuil bas 0,15 tibia, au-dessus du
# bruit image-à-image mais bien sous la hauteur d'un second appui simple).
SUPPORT_HEEL_REBOUND_THRESHOLD_TIBIA: float = 0.15


# Détection des points bas des mains (T07b)
# Fenêtre de lissage Savitzky-Golay (ordre 3) sur le signal moyen des poignets (~10-15 % d'un tour ;
# fixe aussi la marge minimale d'une demi-fenêtre au bord d'un trou NaN).
LOW_POINT_SAVGOL_WINDOW_S: float = 0.10

# Proéminence minimale (en tibias) d'un point bas des mains : se place entre le bruit mesuré
# sur Hindelang (0,06 tibia) et le plus petit vrai point bas de reference-01 (0,22 tibia).
LOW_POINT_MIN_PROMINENCE_TIBIA: float = 0.15

# Écart minimal entre deux points bas consécutifs (en secondes) : borne biomécanique sous la
# durée minimale d'un tour de marteau élite (~0,40-0,45 s), contre les doubles pics.
LOW_POINT_MIN_DISTANCE_S: float = 0.35

# Durée de la fenêtre d'ancre (en secondes) où les deux poignets sont fiables pour calibrer
# le décalage vertical D - G avant/après une plage mono-poignet (minimum 1 image à basse cadence).
LOW_POINT_OFFSET_ANCHOR_S: float = 0.02

# Durée maximale (en secondes) d'extrapolation depuis une ancre unique `both_valid` :
# laisse visible le flanc d'un point bas (~0,20 s du creux au sommet) sans extrapoler
# indéfiniment ; les plages encadrées par deux ancres sont bornées par la dérive d'offset,
# et les plages sans ancre (sans marche d'offset) n'ont pas de plafond de durée.
LOW_POINT_MAX_SINGLE_WRIST_S: float = 0.25

# Dérive maximale tolérée (en tibias) du décalage D - G entre les deux bornes d'une plage
# mono-poignet : limite la demi-rampe ajoutée au signal moyen à <= 0,05 tibia.
LOW_POINT_MAX_OFFSET_DRIFT_TIBIA: float = 0.10

# Délai maximal (en secondes) entre le point bas d'entrée et le 1er lever du pied droit (H6/H8) :
# inférieur à un cycle complet (~0,75-1,00 s) pour ne pas confondre le moulinet précédent
# (~1,20 s avant le lever) avec le point bas d'entrée si celui-ci est masqué par un trou.
TURN_MAX_ENTRY_GAP_S: float = 0.75

# Durée maximale plausible (en secondes) d'un tour délimité par deux points bas consécutifs (H8) :
# au-delà (deux tours cumulés si un point bas intermédiaire est masqué), on ne fusionne pas
# en un super-tour unique (CA5).
TURN_MAX_DURATION_S: float = 1.30

# Durée maximale plausible (en secondes) d'une phase d'appui simple (H1/H8, ~0,27–0,36 s
# observés) : empêche de fusionner deux fragments d'appui appartenant à des tours différents.
TURN_MAX_SINGLE_SUPPORT_S: float = 0.65

# T07d (décisions du 2026-12-15, fiche .scratch/T07d-decision-unique-tour.md) : chaînage
# rythmique des appuis. Écart minimal entre deux levers (s) : en dessous, deux appuis sont un même
# appui découpé (un tour dure au moins ~0,45 s, H8).
TURN_MIN_SUPPORT_SPACING_S: float = 0.35
# Rapport écart / écart précédent pour rester dans la chaîne (sans unité). Large : les tours
# raccourcissent (Hindelang 0,77, jusqu'à ~0,72 toléré), le lever glisse d'un tour à l'autre (CA9 à
# 1,22) et ±1 image à 60 i/s fait déjà ±15 % ; le pas de récupération (1,68) reste dehors et le
# pas court du scénario C est retiré par Q3 (durée), pas par cette bande. Relecture T07d.
TURN_CHAIN_RATIO_MIN: float = 0.70
TURN_CHAIN_RATIO_MAX: float = 1.40
# Rapport pour un appui raté par T07a (un tour vide inséré) : A1 à 2,00 ; le pas de récupération
# à 1,68 (constat 4) en sort. Au-delà de 2,30, la chaîne est coupée (Q2 : moulinets, pas isolé).
TURN_MISSED_RATIO_MIN: float = 1.80
TURN_MISSED_RATIO_MAX: float = 2.30
# Q3 : le dernier appui d'une chaîne est un pas de récupération s'il dure moins de cette fraction
# de la médiane des autres appuis (pas de 40-60 img contre 80 ; Hindelang 65/71 = 0,92 gardé).
# Réutilisé par `_is_full_support` (events.py) : un appui d'au moins cette fraction de la médiane
# est « complet de durée normale » et n'est pas regroupé avec un autre à ≥ 0,35 s (T07d, H3).
TURN_LAST_SUPPORT_MIN_RATIO: float = 0.8
# Dernier appui arrivé tard (écart > 1,15 × le précédent) : gardé seulement avec un point bas de
# clôture (pas de récupération de durée normale à 1,3-1,4 × ; 2e relecture T07d). CA9 (1,22) a
# son point bas de clôture et reste un tour.
TURN_LATE_STEP_RATIO: float = 1.15

# T07h (ancrage H1) : au-delà de cette part des tours avec appui dont le pied levé contredit la
# latéralité déclarée, la séquence entière est signalée comme inversée gauche/droite (sans unité).
ANCHORING_MAX_MISMATCH_RATIO: float = 0.5

# Seuil minimal de proportion d'images finies sur le support temporel propre à chaque métrique
# (R3) : en dessous, le drapeau de faible confiance de la métrique passe à True.
TURN_MIN_RELIABLE_RATIO: float = 0.80

TURN_UNREADABLE_RATIO_TOL: float = 1e-9

HAND_SPEED_WINDOW_S = 0.10
HAND_SPEED_POLYORDER = 3
# v_max (T07f, relecture) : les images « both » ne sont privilégiées que si elles couvrent au moins
# cette part des images finies du tour ; sinon v_max serait pris loin du pic (sans unité).
HAND_SPEED_MIN_BOTH_RATIO: float = 0.5
# Lissage de R_bras avant la perte de rayon (T07f, Q3) : même fenêtre que la vitesse (s), ordre 3.
# Plancher de bruit mesuré : 1 cm de bruit sur Pₘ → perte « fantôme » de 0,9 à 1,7 cm
# (test_radius_loss_noise_floor_with_1cm_noise : ≤ 3 cm).
RADIUS_SMOOTH_WINDOW_S: float = 0.10
