# T04 — Pose 3D et détection des occlusions (M2)
- Mode : APPRENDRE (code dans `apps/api/src/hammer/pipeline/`, écrit par l'étudiant ; l'agent
  explique, questionne et relit — skill `tuteur`)
- Départ : `hammer.video` lit une vidéo (T01) ; `apps/api/scripts/spike_pose.py` (T03) appelle le
  Pose Landmarker Heavy en mode VIDEO, mais c'est un script jetable, sans test. `pipeline/` est vide.
- Action : étape 2 et première phrase de l'étape 3 du pipeline (cadrage, section 5 ; l'échange
  gauche/droite de l'étape 3 relève de T05), en Python pur sans FastAPI :
  1. estimer la pose image par image (Heavy, VIDEO, une personne) et garder les coordonnées
     monde (m), les coordonnées image (pour le squelette, S2) et la `visibility` ;
  2. marquer « manquant » un point de visibilité < 0,5 ou dont le déplacement implique plus de
     20 m/s d'une image à l'autre ; un point manquant vaut NaN, jamais 0 ;
  3. horodater chaque image avec numéro / `capture_fps` (R8), pas la cadence du fichier.
- Résultat attendu : pour une vidéo de N images, des séries de forme (N, 33, 3) en mètres
  avec NaN aux points manquants, un masque de fiabilité (N, 33) et un vecteur de temps (N,) en s.
  Sur `tokyo2020-qualif.mp4` : pieds fiables sur ~100 % des images, poignet D sur ~25 % (spike T03).
- Vérification : `make test-one F=apps/api/tests/pipeline/test_cleaning.py` sur des trajectoires
  synthétiques (aucune vraie vidéo dans les tests) ; `make check` vert.
  Critères liés : prépare CA4/CA5 (R1, R2) et CA10 (R8).
- Hors périmètre : correction des inversions G/D (T05, S1), interpolation (T06, M3),
  lissage et dérivées, API, front.
- Questions à trancher pendant la tâche :
  - Séparer l'appel à MediaPipe (lent, non testable sans vidéo) du marquage (pur, testable) ?
  - Le seuil de 20 m/s se calcule-t-il par rapport à l'image précédente ou au dernier point fiable ?
  - Format de sortie : tableaux NumPy en mémoire, puis `landmarks.json` dans `data/<id>/` ?
  - Que faire d'une image où MediaPipe ne détecte personne ?
- Décisions :
  - Deux fonctions : l'estimation de pose (MediaPipe, a besoin d'une vraie vidéo) est séparée du
    marquage des points manquants (calcul pur). Le marquage se teste sur un petit jeu de données
    synthétique construit en mémoire (ex. poignet à visibility = 0,3) : test instantané et
    déterministe, sans vidéo ni MediaPipe.
  - Entrées du marquage : positions monde en mètres (`pose_world_landmarks`, pour que le seuil
    de 20 m/s soit homogène), `visibility`, et la cadence de capture déclarée (R8), jamais celle
    du fichier : sur un ralenti 240 i/s exporté à 30 i/s, Δt serait 8 fois trop grand, les
    vitesses 8 fois trop petites, et des sauts aberrants passeraient le filtre.
  - Saut (20 m/s) mesuré par rapport au dernier point valide, avec le Δt réel entre les deux
    images (ex. images 10 → 12 à 240 i/s : Δt = 2/240 s, pas 1/240, sinon la vitesse est doublée
    et un point valide est rejeté à tort juste après un trou). D'où une entrée `timestamps` (s),
    calculée une fois en amont selon R8 (t_i = i / capture_fps), plutôt que `capture_fps` seul.
  - Contre l'empoisonnement de la référence (un point faux à visibility élevée qui fait rejeter
    en cascade les bons points suivants) : un point ne devient référence que s'il est confirmé
    par le point valide suivant (< 20 m/s). Aucun hyperparamètre nouveau (réutilise 20 m/s),
    simple à coder et à tester, règle aussi le démarrage. Médiane locale gardée comme piste
    d'amélioration. Limite connue : une erreur qui dure (inversion G/D) passe → T05.
    Deux états par point : « recherche de référence » (candidat écarté s'il n'est pas confirmé
    par le suivant) et « référence confirmée » (c'est le point courant qui est écarté s'il saute,
    la référence reste).
  - Signature : `(positions (N, 33, 3) m, visibilities (N, 33), timestamps (N,) s, *,
    min_visibility, max_speed_mps)` avec défauts lus dans `pipeline/config.py` ; renvoie une
    nouvelle copie `(N, 33, 3)` avec NaN sur les 3 coordonnées des points rejetés, sans masque :
    il se recalcule par `np.isnan` et ne peut pas se désynchroniser.
  - Candidate non confirmée à la dernière image valide → rejetée (NaN) : dans l'esprit de R2,
    mieux vaut un NaN de trop qu'une valeur isolée et invérifiable qui fausse les métriques.
  - Une image sans pose (NaN partout, visibility comprise) est rejetée par la règle 1 :
    condition écrite en positif (`visibilities >= min_visibility`), car `np.nan < 0.5` vaut False.
  - `timestamp_ms` donné à MediaPipe (mode VIDEO) = `int(i * 1000 / capture_fps)` (R8), pas la
    cadence du fichier : sinon le filtre temporel de MediaPipe voit un mouvement 8× trop lent
    (hypothèse cohérente, non mesurée). Strictement croissant tant que capture_fps ≤ 1000 i/s ;
    au-delà, garde-fou avec message clair (à placer dans pose.py et/ou à l'envoi : T10).
  - Test d'`estimate_pose` sans vraie vidéo : fixture `synthetic_video` (aucune personne) →
    pas de plantage, sorties aux bonnes formes entièrement NaN, compatibles avec `mark_missing`.
  - Le test d'`estimate_pose` appelle `capture_fps=240` sur la vidéo de synthèse à 30 i/s :
    un code qui lirait la cadence du fichier donnerait des timestamps 8× trop grands → échec.
  - Sortie d'`estimate_pose` : une `@dataclass(frozen=True)` (positions monde (N, 33, 3) m,
    positions image normalisées pour S2, visibilities (N, 33), timestamps (N,) s) plutôt qu'un
    tuple de 4 tableaux facile à déballer dans le mauvais ordre.
  - Modèle `.task` hors dépôt (`data/` ignoré) : absent en CI → le test du vrai MediaPipe ne
    doit pas casser la CI (skipif sur la présence du modèle, ou faux détecteur injecté).
  - `pose.py` ne cherche jamais le modèle : il le reçoit (l'appelant — CLI, API, tests — résout
    `DATA_DIR`). Pour la CI : faux détecteur injecté (MediaPipe par défaut), donc le test tourne
    vraiment (lecture vidéo, R8, détection vide → NaN, formes) sans modèle ni réseau ; test local
    optionnel avec le vrai MediaPipe, `skipif` si le modèle est absent.
  - Découpage B : `create_detector(model_path)` (vérifie le `.task`, crée MediaPipe, utilisé en
    `with`) et `estimate_pose(video_path, capture_fps, detector)` qui reçoit toujours un
    détecteur, décrit par un `Protocol` (`detect_for_video(image, timestamp_ms)` → résultat avec
    `pose_world_landmarks` et `pose_landmarks`). Pas de `model_path` factice en test.
  - Le faux détecteur enregistre les `timestamp_ms` reçus : R8 vérifiée dans la sortie (s) et
    dans ce qui est envoyé à MediaPipe (0, 4, 8, 12… à 240 i/s).
  - `DEFAULT_MODEL_PATH` (chemin local du modèle) vit dans les tests, pas dans `pose.py` ni
    `config.py` (constantes métier).
  - Branche « aucune image lisible » (`n_frames == 0`) gardée comme filet de sécurité, non testée
    (le test sur un faux fichier s'arrête à `isOpened()`).
  - Garde-fou `0 < capture_fps <= MAX_CAPTURE_FPS` (1000) en tête d'`estimate_pose` : fail-fast
    dans la brique, messages utilisateur dans la CLI et l'API ; rejette aussi NaN et inf.
  - Préconditions de `mark_missing` validées en entrée (formes (N, 33, 3), (N, 33), (N,) ;
    timestamps finis et strictement croissants) : sinon division par zéro, ou saut conservé en
    silence avec des temps NaN/décroissants, ou visibilities diffusées par NumPy.
  - Limite : série bon, faux, bon, bon → NaN, NaN, gardé, gardé (une candidate est écartée dès
    que le suivant est incohérent, sans savoir lequel des deux est faux). Acceptable (R2).
  - Test du Δt après un trou rendu discriminant : pas de 6 cm/image, image 3 → 5 = 14,4 m/s
    avec Δt = 2/240 s (gardé) contre 28,8 m/s si Δt = 1/240 s (rejeté).
  - À reprendre en T10 : lecture interrompue au milieu (série tronquée sans avertissement,
    comparer au nombre annoncé), `release()` non appelé si `isOpened()` échoue, `video_path`
    non vérifié (`cv2` accepte des URL) : l'API ne doit pas construire ce chemin depuis un id brut.
  - Limite à citer à l'exposé : deux erreurs consécutives cohérentes entre elles (ex. images 0 et 1
    à +50 cm) se confirment mutuellement. Bilan à 240 i/s : 2 fausses conservées sans signalement
    (le plus grave : elles faussent les métriques en silence et la pente de l'interpolation T06,
    −19,2 m/s au lieu de +4,8 m/s) et 4 bonnes rejetées (trou de 16,7 ms, interpolé et signalé, R1).
    Sur un écart constant de 0,50 m, le filtre se « répare » après 0,50 / 20 = 25 ms (6 images).
- Résultats sur les vidéos de référence (2026-12-05, Heavy, CPU, script jetable hors dépôt) :

  | | Tokyo 2020 (25 i/s) | Hindelang (240 i/s, fichier à 29,97) |
  | --- | --- | --- |
  | Durée réelle (R8) | 6,40 s | 8,85 s (71 s selon le fichier) |
  | Calcul | 8,2 s (51 ms/image) | 98 s (46 ms/image) |
  | Pieds fiables après T04 | 100 % | 96,9 à 97,8 % |
  | Sauts rejetés (pieds) | 0 | 37 à 55 par groupe |
  | Plus long trou (pieds) | — | 100 ms |
  | Poignets G / D | 65,8 % / 24,8 % | 34,4 % / 67,5 % |
  | Au moins un poignet | 77,6 % | 77,2 % (< 80 % du go conditionnel) |

  À 25 i/s, le filtre des sauts est quasi inopérant (20 m/s = 80 cm par image). Les rejets à
  240 i/s restent à confirmer (vraies erreurs ou mouvements rapides ?) : validation T09.
  Question ouverte : `pose_world_landmarks` est centré sur le milieu des hanches, donc les
  vitesses filtrées sont relatives au bassin.
