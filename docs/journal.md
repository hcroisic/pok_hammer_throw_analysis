# Journal de séance

Une entrée par séance, la plus récente en haut. Trois lignes suffisent ; elles nourrissent la
rétrospective (tâche 16) et l'exposé.

## AAAA-MM-JJ — Sprint N, ticket T…
- Fait :
- Bloqué :
- Prochaine étape :
- Temps : … h (à reporter dans « Réel (h) » de la fiche)


## 2026-12-04 — Sprint 0, T03 spike MediaPipe
- Vidéo : tokyo2020-qualif.mp4 (25 i/s, 640×360)
- Visibilité ≥ 0,5 : chevilles …%, talons …%, pointes …%, poignets …%
- Temps : … ms/image
- Inversions G/D : … (à quels moments)
- Décision : go / no-go, et pourquoi


## T03 — Spike MediaPipe Pose Landmarker Heavy (`tokyo2020-qualif.mp4`)

- **Prérequis système Linux :** `sudo apt install libgles2 libegl1` (sinon `OSError: libGLESv2.so.2` au chargement natif de MediaPipe, même sur CPU).
- **Temps de calcul :** ~46 ms/image en médiane sur CPU (XNNPACK, `BGR->RGB` inclus) — suffisant pour une tâche de fond asynchrone (pire cas R7 : ~5 min 30 s pour 30 s à 240 i/s).
- **Visibilité poignets :** 19,3 % avec les deux poignets visibles, 71,4 % avec au moins un poignet visible (`< 80 %` → faible confiance R3).
- **Inversions gauche/droite :** observées sur les pieds entre les images `#085` et `#135` avec une visibilité restant à ~0,95 → le seuil `visibility < 0.5` ne les détecte pas, l'étape 3 (critères géométriques, cadrage l. 148) est indispensable.
- **Décision de spec (R1 / CA6) :** un point de $P_m$ reconstruit par substitution d'un seul poignet (cadrage l. 170) est marqué `interpolated: true` (signalé visuellement selon R1/CA6), afin de ne jamais masquer une estimation à l'utilisateur.