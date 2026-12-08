# T06b — Un îlot court au milieu d'un trou long contourne R2
- Mode : APPRENDRE (correctif dans `apps/api/src/hammer/pipeline/interpolation.py`, écrit par
  l'étudiant ; l'agent explique, questionne et relit — skill `tuteur`)
- Origine : relecture de T07a (2026-12-08). Le correctif des îlots courts dans `events.py`
  (pente NaN sous la fenêtre Savitzky-Golay) pose la question en amont : que devient un îlot
  au milieu d'un trou dans T06 ?
- Départ : `interpolate_short_gaps` (T06) découpe la trajectoire de chaque articulation aux écarts
  de plus de 100 ms **entre deux images fiables consécutives** (`interpolation.py:50-51`), puis
  ajuste une spline par segment de `INTERP_MIN_SEGMENT_POINTS` = 4 points fiables au moins.
  Ce minimum porte sur le **segment entier**, pas sur l'îlot.
- Constat (script hors pipeline, 2026-12-08) : cercle de 0,6 m à 2,5 tr/s, 240 i/s, trou de
  40 images (80 à 119, (40 + 1)/240 = 171 ms > 100 ms) coupé par un îlot fiable de 4 images
  (98 à 101) → deux demi-trous de 79 ms chacun, aucune coupure, **0 NaN restant, 36 points
  comblés**. Le trou de 171 ms disparaît : R2 est contourné et CA5 ne voit plus d'interruption.
- Règles et critères : R1, R2, R3 ; CA5 (masquage de 40 images : courbe interrompue, rien
  d'inventé, tour à faible confiance).
- Résultat attendu : un trou long coupé par un îlot trop court reste NaN (ou la décision prise
  ci-dessous), `interpolated` à False sur ces images ; les trous courts ordinaires (CA4) restent
  comblés comme avant.
- Vérification :
  - Corriger un bug = d'abord un test qui échoue : `tests/pipeline/test_interpolation.py`, même
    scénario que le constat, rouge sur le code actuel, avec sa mutation ;
  - `make test-one F=apps/api/tests/pipeline/test_interpolation.py`, puis `make check` vert ;
  - Hindelang : nombre d'images comblées avant / après (prédire l'écart **avant** de mesurer,
    comme pour le contrôle de T07a), et effet sur les 6 instants de T07a.
- Ordre : **après le commit de T07a**. Un test rouge dans l'arbre de travail ferait échouer
  `make check` pour T07a.
- Hors périmètre : la pente des îlots courts dans `events.py` (traitée dans T07a) ; le statut
  « faible confiance » par tour (R3, T07c) ; le seuil de visibilité et de saut (T09).
- Questions à trancher pendant la tâche :
  - Quelle est la longueur minimale d'îlot qui suffit, aujourd'hui, à contourner R2 ?
    (relire `interpolation.py:51`)
  - Que fait déjà `mark_missing` (saut de 20 m/s) d'un îlot de réacquisition MediaPipe ? La
    protection existe-t-elle en partie, ou par chance seulement ? Le vérifier sur Hindelang
    (îlots courts dans les pieds, avant et après `mark_missing`).
  - Critère d'îlot « trop court » : en images ou en secondes (R8) ? Quelle valeur, et d'où
    vient-elle (fenêtre Savitzky-Golay de T07a, `INTERP_MIN_SEGMENT_POINTS`, autre) ? Comment
    rester cohérent entre 25 et 240 i/s ?
  - Un îlot jugé trop court : ses images deviennent-elles NaN (non fiables, R2), ou restent-elles
    fiables sans servir de nœud à la spline ? Qu'en voit le détecteur de T07a ?
  - Une spline peut-elle encore traverser un trou long si l'îlot est rejeté ? Que dit la décision
    de T06 « la spline ne traverse jamais un trou non comblé » ?
- Décisions : (à remplir)
