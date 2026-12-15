# Journal de séance

Une entrée par séance, la plus récente en haut. Trois lignes suffisent ; elles nourrissent la
rétrospective (tâche 16) et l'exposé.

## AAAA-MM-JJ — Sprint N, ticket T…
- Fait :
- Bloqué :
- Prochaine étape :
- Temps : … h (à reporter dans « Réel (h) » de la fiche)


## 2026-12-08 — Sprint 1, T07a (îlots courts) et T06b
- Fait : T07a, un segment fini de h plus court que la fenêtre Savitzky-Golay garde une pente NaN
  (Hindelang inchangé). T06b, un îlot fiable intérieur de moins de 30 ms ne coupe plus un trou
  long (1 seule image suffisait à contourner R2). CI réparée (libEGL/GLES pour mediapipe).
- Poignets sur `reference-01`, chaîne complète T04 → T06b (pose MediaPipe relancée) : au moins un
  poignet **79,1 %** depuis le 1er lever (img 1086 ; 455/575, il manque 5 images pour 80 %) et
  **82,6 %** depuis le point bas d'entrée (img 971) ; deux poignets 33,4 % / 33,8 %. La mesure du
  8/12 (visibilité seule, 79,7 %) est reproduite ; la chaîne complète coûte −0,6 point, dont
  2 images pour T06b (trous de poignets surtout longs ici). Sur Hindelang, T06b coûte 3 points
  (84,8 → 81,8 %).
- ⚠️ Go conditionnel : toujours suspendu à la frontière moulinet / 1er tour (H6) ; P_m depuis un
  seul poignet sur environ deux tiers des images des tours → cas nominal à concevoir en T07b.
- Prochaine étape : T07b (points bas des mains, P_m).
- Temps : … h (à reporter dans « Réel (h) » de la fiche)


## 2026-12-08 — Sprint 1, tâche 2 : vidéos de Luminy et vidéo de référence
- Fait : deux lancers filmés le 7 décembre 2026 à Luminy (Pixel 10a). Ralenti **1/8x = 240 i/s**
  (métadonnée `com.android.capture.fps` = 240 ; export Google Photos à ~30 i/s, ralenti uniforme
  sur tout le clip). V1 `…113512880~2` : 1 764 images, 7,35 s ; V2 `…113652293~2` : 1 661 images,
  6,92 s. Trois tours complets chacune ; le lâcher n'est dans aucun clip (fin pendant la sortie).
- Spike (Heavy) : 100 % de poses ; pieds 94,0-100 % (V1) et 94,2-100 % (V2) ; au moins un poignet
  58,4 % (V1) et 65,1 % (V2) sur toute la vidéo, 81,8 % et 83,3 % sur les tours, **100 % à ± 0,1 s
  des points bas** (points bas approchés : main la plus basse dans l'image) → condition du go
  conditionnel tenue. Temps : médiane ~50 ms/image, p95 58,6 ms (V2) et 64,8 ms (V1, 2e passage),
  soit ~100 s en moyenne pour 8 s à 240 i/s (1 920 images) ; cible < 2 min tenue, marge faible
  (1er passage de V1 : 57,9 ms/image en moyenne → ~111 s, bruit machine).
- Inversions : aucun échange brutal ; pied en vol toujours étiqueté D dans les tours ; V1 : jambes
  inversées images 310-324 (moulinets, pieds immobiles), V2 : aucune vue.
- Netteté : chaussure nette aux poses du pied droit (V2 img ~1156, ~1351, ~1544 ; V1 ~1246, ~1438).
- Cadrage : caméra fixe (≤ 2 px), cercle entier, mais **caméra au ras du sol, inclinée vers le
  haut, dans l'axe du lancer** (pas de côté, pas à hauteur de hanche). V1 : tête et mains hors
  cadre en haut sur 474 images (moulinets). Aucun filet visible entre la caméra et l'athlète :
  la visibilité à travers le filet reste non testée.
- Décision : V2 retenue → `data/videos/reference-01.mp4` (corps entier, pas d'inversion, poignets
  meilleurs). Réserve : poignets < 80 % sur toute la vidéo (perdus pendant les moulinets).
- Réponses de l'entraîneuse (transmises le 8 décembre) : la vue dans l'axe convient et le
  placement est sûr ; seuls comptent pieds et poignets **à partir du premier tour** (moulinets
  hors critère). Recalcul sur V2 à partir du 1er tour : pieds (6 points ensemble) 83,3 % depuis
  l'img 1086 comme depuis l'img 971 ; au moins un poignet 79,7 % depuis le 1er lever du pied droit
  (img 1086, il manque 2 images sur 575 pour 80 %) ou 83,0 % depuis le point bas d'entrée
  (img 971) ; deux poignets ensemble 34,6 % / 34,8 %. V1 : au moins un poignet 78,1 / 81,2 %,
  deux poignets 39,9 / 42,2 %. Le comblement des trous ≤ 100 ms (T06) n'y change rien : les trous
  des poignets sont plus longs.
- ⚠️ Approximation P_m depuis un seul poignet : le « ≥ 80 % » ne tient que grâce à elle ; les
  deux poignets ensemble ne sont visibles qu'un tiers du temps dans les tours.
- Décision : V2 reste la référence ; le verdict poignets dépend de la frontière moulinet /
  premier tour (question de H6 ; le « lever » dépend aussi de H7).
- Prochaine étape : faire fixer cette frontière par l'entraîneuse ; reporter ses réponses dans
  `docs/hypotheses-metier.md` ; reporter dans le cadrage (sections 2, 9, 11) la vue dans l'axe et
  le placement sans filet.
- Temps : … h (à reporter dans « Réel (h) » de la fiche)


## 2026-12-06 — Sprint 1, T05 inversions gauche/droite
- Fait : `fix_left_right_swaps` (coût direct vs croisé par groupe jambe, rapport 0,5 + gain
  > 5 cm par paire, référence corrigée datée ≤ 100 ms, avant `mark_missing`) ; 4 tests, 49 au total.
- Constat sur vraie vidéo : 0 échange sur Tokyo et Hindelang. L'« inversion » du spike n'est pas
  un échange brutal mais un **miroir face/dos** de tout le squelette, sans saut (cheville G
  0,566 → 0,566 entre les images 84 et 85). Repère visage écarté : nez à 1,0 de dos.
- Décision : pied droit identifié par son rôle (pivot G au sol, D qui se lève et se repose),
  avec le repérage des appuis en T07 ; risque ajouté au cadrage (section 11).
- Prochaine étape : T06, interpolation par spline et marquage (M3).
- T06 fait : `interpolate_short_gaps` (trou = t_après − t_avant ≤ 100 ms + tolérance flottante,
  une spline not-a-knot par segment, 4 points min., pas d'extrapolation) ; 66 tests. Sur vidéo :
  pieds 97,3 → 99,8 % à 240 i/s, rien à 25 i/s (1 seule image comblable) ; au moins un poignet
  77,2 → 80,3 % à 240 i/s (seuil de 80 % du go conditionnel atteint de justesse), 78,3 % à 25 i/s.
  CA4 et CA5 reformulés en durée de trou. Registre `docs/hypotheses-metier.md` créé.
- Prochaine étape : T07, poses et levers du pied droit, points bas (H1, H5, H6, H7).
- Temps : … h (à reporter dans « Réel (h) » de la fiche)


## 2026-12-05 — Sprint 0 → 1, T01b Docker Compose et T04 pose + occlusions
- Fait : sprint 0 clos (go conditionnel noté, Docker Compose vérifié, PR #2 fusionnée).
  T04 : `estimate_pose` (MediaPipe injecté, R8, `PoseSequence`) et `mark_missing` (visibilité
  ≥ 0,5, sauts > 20 m/s avec confirmation par le point suivant) ; 45 tests, sans vraie vidéo.
- Bloqué : rien. Pièges trouvés en route : `np.nan < 0.5` vaut False ; Δt réel après un trou ;
  empoisonnement de la référence ; `CAP_PROP_FRAME_COUNT` n'est qu'une estimation.
- T04 sur les vidéos de référence (vrai MediaPipe Heavy) :
  - Tokyo 2020 (25 i/s, 161 images, 6,40 s) : 51 ms/image ; pieds 100 % ; poignets G 65,8 % /
    D 24,8 % ; aucun saut rejeté (à 25 i/s, 20 m/s = 80 cm par image) ; inversion des pieds
    (images 85-135) non détectée, comme prévu (T05).
  - Hindelang (240 i/s exportée à 29,97 : 2 126 images, 8,85 s réelles au lieu de 71 s, R8) :
    98 s de calcul (46 ms/image, cible < 2 min tenue sur un passage) ; pieds 96,9-97,8 %
    après T04, 37 à 55 sauts rejetés par groupe, plus long trou 100 ms (interpolable, R2) ;
    poignets G 34,4 % / D 67,5 %, trous jusqu'à 1,8 s.
  - ⚠️ Au moins un poignet fiable : 77,6 % (Tokyo) et 77,2 % (Hindelang), sous les 80 % du go
    conditionnel (mesuré sur toute la vidéo, pas à ± 0,1 s des points bas : à refaire en T07).
- Prochaine étape : T05, correction des inversions gauche/droite (S1) ; tournage (tâche 2).
- Temps : … h (à reporter dans « Réel (h) » de la fiche)


## 2026-12-04 — Sprint 0, T03 spike MediaPipe
- Vidéo : tokyo2020-qualif.mp4 (25 i/s, 640×360)
- Visibilité ≥ 0,5 : chevilles 100 %, talons 100 %, pointes 100 %, poignets G 65,8 % / D 24,8 %
- Temps : environ 46 ms/image (médiane), p95 de 53 ms
- Inversions G/D : pieds inversés entre les images 85 et 135 (3,4 à 5,4 s), au dos à la caméra
- Décision : **go conditionnel** (condition sur les poignets ci-dessous). MediaPipe suit l'athlète sur 100 % des images. S1 passe en Must. Nouvelle
  cible de temps : un lancer de 8 s à 240 i/s analysé en moins de 2 min (p95) avec Heavy ; Full
  ne sera testé que si la cible n'est pas tenue sur les vidéos à 240 i/s.
- Go **conditionnel** : signal d'alerte franchi sur les poignets (G 65,8 %, D 24,8 % < 70 %).
  On continue : le flou d'une captation à 25 i/s explique une grande part de l'écart, et P_m se
  reconstruit depuis un seul poignet (71,4 % des images en ont au moins un). **Condition** : sur
  nos vidéos à 240 i/s (tâche 2), au moins un poignet visible sur ≥ 80 % des images autour des
  points bas (± 0,1 s). Sinon, plan B : autre angle de caméra, puis points des doigts ou modèle 2D.
- Non testé (la vidéo ne le permet pas) : visibilité **à travers le filet** et **niveau de la
  caméra** (cadrage, section 6.5). À vérifier au tournage (tâche 2).


## T03 — Spike MediaPipe Pose Landmarker Heavy (`tokyo2020-qualif.mp4`)

- **Prérequis système Linux :** `sudo apt install libgles2 libegl1` (sinon `OSError: libGLESv2.so.2` au chargement natif de MediaPipe, même sur CPU).
- **Temps de calcul :** ~46 ms/image en médiane sur CPU (XNNPACK, `BGR->RGB` inclus) — suffisant pour une tâche de fond asynchrone (pire cas R7 : ~5 min 30 s pour 30 s à 240 i/s).
- **Visibilité poignets :** 19,3 % avec les deux poignets visibles, 71,4 % avec au moins un poignet visible (`< 80 %` → faible confiance R3).
- **Inversions gauche/droite :** observées sur les pieds entre les images `#085` et `#135` avec une visibilité restant à ~0,95 → le seuil `visibility < 0.5` ne les détecte pas, l'étape 3 (critères géométriques, cadrage section 5, étape 3) est indispensable.
- **Décision de spec (R1 / CA6) :** un point de $P_m$ reconstruit par substitution d'un seul poignet (cadrage section 6, notations) est marqué `interpolated: true` (signalé visuellement selon R1/CA6), afin de ne jamais masquer une estimation à l'utilisateur.