# Journal de séance

Une entrée par séance, la plus récente en haut. Trois lignes suffisent ; elles nourrissent la
rétrospective (tâche 16) et l'exposé.

## AAAA-MM-JJ — Sprint N, ticket T…
- Fait :
- Bloqué :
- Prochaine étape :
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