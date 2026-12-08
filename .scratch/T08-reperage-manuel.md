# T08 — Repérage manuel des appuis, image par image
- Mode : PRODUIRE pour l'outil (`hammer annotate`, hors pipeline) ; l'annotation elle-même est
  faite par l'étudiant (vérité terrain, `apps/api/tests/fixtures/reference/` en lecture seule pour
  l'agent).
- Départ : aucune vérité terrain. T07a (poses et levers du pied droit) a besoin de valeurs réelles
  pour mesurer |Δy| aux vrais instants (H9) et pour la validation (T09, cadrage section 5).
- Action : outil `uv run python -m hammer annotate <vidéo> --capture-fps N [--start I]` (depuis
  `apps/api`) ; repérage des poses et levers du pied droit sur Hindelang (240 i/s).
- Résultat attendu : `apps/api/tests/fixtures/reference/hindelang-240fps.json` au format du
  README du dossier, écrit par l'étudiant.
- Vérification : `make check` vert ; numéros d'image identiques à ceux du pipeline (2126 images
  lues sur Hindelang, comme `estimate_pose`).
- Hors périmètre : squelette MediaPipe affiché (biaiserait la vérité terrain), écriture
  automatique dans `fixtures/reference/`.
- Décisions :
  - Décodage séquentiel unique, images gardées en JPEG en mémoire (Hindelang : 2,1 s, 113 Mo) :
    même numérotation que `estimate_pose` ; `CAP_PROP_POS_FRAMES` est imprécis sur certains codecs.
  - L'outil n'écrit rien : il imprime le JSON à la fermeture ; un lever sans pose avant (vidéo qui
    commence pied posé) ou une pose sans lever après gardent l'autre champ à `null`.
  - Touches : `d`/`a` ±1, `w`/`s` ±10, `t` pose, `l` lever, `u` annuler, `p` numéro, `x`/Échap
    quitter ; temps affiché = numéro / cadence de capture (R8).
- Protocole d'annotation (à suivre par l'étudiant) :
  - « Posé » = premier contact du pied droit avec le sol, repéré sur la pointe (H7) ; « levé » =
    dernière image où le pied touche encore le sol.
  - Pied droit identifié par son comportement (celui qui se lève à chaque tour, H1), pas par la
    couleur ou le côté de l'image.
  - Deux passages à quelques heures d'écart : l'écart entre les deux donne la précision de
    l'annotateur (objectif ± 1 image), à comparer à celle du détecteur en T09.
  - Prérequis WSL (2026-12-06) : le module Qt `xcb` de `cv2` demande `libSM.so.6` et `libICE.so.6`
    (vérifié avec `ldd`) → `sudo apt-get install -y libsm6 libice6`, noté dans le README. Le Qt de
    `cv2` n'embarque pas de polices : avertissements `QFontDatabase` sans conséquence
    (`QT_QPA_FONTDIR` essayé, sans effet sur ce build, retiré).
- Résultat, 1er passage (2026-12-06, Hindelang, 240 i/s) : 3 tours (pas de 4e, vérifié depuis
  l'image 1200). Levers 1482, 1669, 1816 ; poses 1556, 1735, 1877.
  Appui simple 308 → 275 → 254 ms ; double appui 471 → 338 ms ; tour (lever → lever) 779 → 613 ms.
  Tout raccourcit d'un tour à l'autre, comme le décrit la littérature (H8 ; appui simple 310 →
  230 ms chez les lanceuses de Frontiers 2024). 2e passage à faire pour la précision de
  l'annotateur.
- Résultat, 2e passage (2026-12-06, à l'aveugle, même session de travail) : levers 1479, 1664,
  1811 ; poses 1555, 1734, 1878. Écart passage 2 − passage 1 : **poses −1, −1, +1 image**
  (± 4 ms) ; **levers −3, −5, −5 images** (12 à 21 ms), toujours dans le même sens. Le lever est
  intrinsèquement ambigu (la pointe se décharge progressivement) et la définition « dernière image
  où la pointe touche » glisse d'un passage à l'autre ; la pose (premier contact) est nette.
  Le KPI principal Δ_k n'utilise que les poses ; les levers ne servent qu'aux durées d'appui (6.2).
