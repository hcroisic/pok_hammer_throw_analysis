# T07 — Poses et levers du pied droit, points bas, métriques par tour (M4)
- Mode : APPRENDRE (code dans `apps/api/src/hammer/pipeline/`, écrit par l'étudiant ; l'agent
  explique, questionne et relit — skill `tuteur`)
- Départ : T04 à T06 fournissent des positions monde et image (N, 33, 3) nettoyées
  (`fix_left_right_swaps` → `mark_missing` → `interpolate_short_gaps`), le masque `interpolated`
  et les temps R8. Limite connue (T05) : MediaPipe peut mettre tout le squelette en miroir
  face/dos sans saut ; l'étiquette « droit » n'est donc pas fiable.
- Action : étape 6 du pipeline (cadrage, section 5) et métriques 6.1, 6.2, 6.6 : instants de pose
  et de lever du pied droit, points bas des mains, découpage en tours, Δ_k, φ_k, durées d'appui.
- Règles et critères : CA9 (pied droit synthétique posé 40 ms avant le point bas, à 240 i/s →
  40 ms ± 1 image) ; R3 (tour à faible confiance si trop d'images non fiables) ; H1, H5, H6, H7 de
  `docs/hypotheses-metier.md`.
- Découpage proposé (budget 2,5 h, le plus gros du sprint) : T07a poses et levers du pied droit,
  T07b points bas des mains et découpage en tours, T07c métriques par tour. La tâche 8 (repérage
  manuel des appuis) fournit la vérité terrain pour valider T07a.
- Vérification : tests synthétiques (CA9) ; `make check` vert ; comparaison au repérage manuel
  (tâche 8) sur une vraie vidéo.
- Hors périmètre : lissage Savitzky-Golay et vitesse des mains (étape 5, 6.3), rayon (6.4),
  X-factor (C1), API et front.
- Questions à trancher pendant la tâche :
  - Repère vertical : coordonnées image (choix du cadrage 6.1) ou monde ? Hauteur relative à
    l'autre pied ?
  - Comment rendre la détection insensible au miroir face/dos (étiquettes G/D échangées) ?
  - Seuils de pose et de lever (double seuil, vitesse verticale nulle) : en quelle unité, et
    comment les rendre indépendants de la distance à la caméra ?
- Décisions :
  - Le mouvement vertical du bassin s'annule dans la différence de hauteur entre les deux pieds
    (monde comme image) ; suivre la pointe (`foot_index`) plutôt que la cheville seule, car le
    talon se soulève pendant le pivot (H1, H7).
  - Repère : **coordonnées image**, comme le cadrage (6.1) : position mesurée dans les pixels, sans
    la reconstruction 3D monoculaire (bruitée, source du miroir). Écart normalisé par une longueur
    de référence en image (tibia, hanche–cheville) pour un seuil sans dimension.
  - Insensible au miroir : écart vertical **non signé** entre les deux pieds |y_A − y_B| (≈ 0 en
    double appui, au-dessus d'un seuil en appui simple) ; pendant l'appui simple, le pied le plus
    haut est le pied droit par comportement (H1). Point bas de chaque pied = max(y image) du talon et
    de la pointe (le pied gauche se déroule talon → pointe).
  - Risque perspective à quantifier : caméra à ~1 m de haut et 3 m, deux pieds au sol à 2,75 et
    3,25 m de la caméra → ≈ 2,9° d'écart vertical, plus qu'un lever de 10 cm à 3 m (≈ 1,7°). Les
    deux pieds ne sont pas à la même distance pendant un tour (écart ~50 cm, H4).
  - Ordre : tâche 8 (repérage manuel, par l'étudiant, dans `tests/fixtures/reference/`) **avant**
    T07a, pour mesurer |Δy| aux vrais instants (H9). Seuils réglés sur une vidéo, vérifiés sur une
    autre (pas de surajustement).
  - Masque de fiabilité des points image : `mark_missing` n'a de sens qu'en mètres (20 m/s) ;
    sur des coordonnées normalisées, « 20 par seconde » = 20 largeurs d'image par seconde, critère
    inopérant. → `mark_missing` sur les positions monde, masque (N, K) appliqué aux positions image,
    puis `interpolate_short_gaps` sur les positions image.
  - Vitesses image en pixels : x × largeur, y × hauteur avant toute norme (Hindelang est en 432×320 :
    un mouvement vertical normalisé est gonflé d'un facteur 432/320 = 1,35) ; norme 2D sur (x, y).
  - Exploration Hindelang (2026-12-06, script hors pipeline, chaîne T04→T06, pointes 31/32 en px) :
    |Δy| en double appui : médiane 2,7 px, 95e centile 9,8, max 10,5 ; en appui simple : médiane
    22 px, max par tour 44 / 36 / 34 px, mais min 0,3 px (bords des appuis simples). Trois bosses
    nettes ; bosses d'environ 10 px en double appui juste avant chaque lever ; 15 % des images des
    pieds interpolées dans la zone.
  - Lecture du graphique (étudiant) : H9 nette sur Hindelang ; bosses de ~10 px en double appui =
    pointe gauche levée, talon gauche au sol (pivot sur le talon, H10), pas la perspective ; |Δy|
    ≈ 0 aux instants exacts de lever et de pose, donc un seuil fixe à 15 px retarde la détection de
    6 à 16 images (25 à 67 ms) → seuil haut pour **détecter** la bosse, puis remontée du flanc pour
    **dater** ; talon droit décollé 20 à 30 images avant le lever (confirme le repère pointe, H7) ;
    étiquette 32 = pied qui se lève sur les trois tours (pas de miroir sur Hindelang). Creux à
    ~11 px vers l'image 1520, dans une plage interpolée : à surveiller (T09).
  - Point le plus bas de chaque pied (max du y image talon / pointe), mesuré sur Hindelang : double
    appui médiane 2,7 → 1,8 px, max 10,5 → 8,8 px ; bosses du pivot 10,5 → 6,3 px (vers 1460) et
    8,0 → 3,5 px (vers 1645) : **réduites, pas supprimées**. Appui simple inchangé (médiane 22 px).
    Tibia médian en image : 47,5 px → double appui max 0,18 tibia, appui simple médiane 0,46 tibia.
  - Module `pipeline/events.py` (prévu par `apps/api/AGENTS.md`). Signature initiale (le plancher a
    été remplacé ensuite par la pente, voir « Datation finale ») :
    `detect_single_support_phases(image_positions, timestamps, interpolated, image_size, *,
    high_threshold_tibia, low_threshold_tibia, floor_threshold_tibia, min_duration_s)
    -> list[SingleSupportPhase]` ; seuils 0,30 / 0,15 / 0,06 tibia et 0,10 s dans `config.py`,
    réglés sur Hindelang, à valider sur une 2e vidéo en T09.
  - `lifted_label` = étiquette MediaPipe du pied levé (pas le pied anatomique) ; pied dominant par
    majorité, phases discordantes `label_consistent = False` ; égalité stricte → toutes à False.
  - Bosse interrompue par un NaN (trou long) : phase rejetée (esprit de R2/R3) ; bosse au bord de
    la vidéo : borne manquante, son temps et `duration_s` à `None` (comme `null` en T08) ; aucune
    bosse → `[]`.
  - [Abandonné, voir « Datation finale »] Biais du plancher (datation au passage sous 0,06 tibia, après le vrai lever) : à mesurer sur
    Hindelang (écart signé prédit − T08) avant toute correction.
  - [Abandonné, voir « Datation finale »] Datation par le plancher : franchir le plancher, puis fenêtre de patience (`SUPPORT_FLANK_LOOKAHEAD_S`
    = 0,02 s) vers tout point strictement plus bas ; dérive attendue dans le double appui
    (élargissement de l'appui simple) à mesurer.
  - Mesure sur Hindelang (2026-12-06, écart signé détecteur − T08) : 3 phases, toutes « right »,
    cohérentes, aucune en trop. Poses −3, 0, +3 images. **Levers −20, −18, −19 images** (≈ −80 ms),
    biais constant : les levers détectés (1462, 1651, 1797) tombent sur les bosses du pivot (H10).
  - **Diagnostic corrigé (mesure de h autour des levers T08)** : l'hypothèse « bosse du pivot
    au-dessus du plancher » n'explique que le tour 3 (h = 0,09 à 0,13 tibia de 1808 à 1816). Aux
    tours 1 et 2, h passe bien sous le plancher juste avant le lever (≈ 0,03 tibia de 1474 à 1480 ;
    0,03 à 0,06 de 1661 à 1668) ; c'est la **fenêtre de patience** qui dérive ensuite sur ce plateau
    bas et bruité jusqu'au minimum absolu (1462 ; 1651), 18 à 20 images plus tôt. Le lever T08 est
    le **début de la montée raide** de h (0,04 → 0,12 de 1480 à 1482), pas le minimum de h.
  - Pente lissée dh/dt (Savitzky-Golay ordre 3, 7 images ≈ 29 ms ; 11 images ≈ 46 ms) sur
    Hindelang : bruit en double appui médiane 0,6, 95e centile 2,6 à 2,9, max 7,5 à 8,5 tibia/s.
    Aux levers T08, la pente passe 2 à 3 tibia/s entre −3 et +1 image ; tour 1 : pause du flanc
    juste après le lever (6,7 → 2,2 → 0,1 → 0,5 → 1,6 de +0 à +4, h ≈ 0,12-0,14) ; tour 3 : pente
    faible au lever (2,7 à +0). Aux poses, la pente revient vers 0 entre −2 et +3 images.
  - Datation finale : pente dh/dt lissée (Savitzky-Golay ordre 3, `SUPPORT_SAVGOL_WINDOW_S` = 0,03 s),
    arrêt quand elle passe sous `SUPPORT_FLANK_SLOPE_THRESHOLD_TIBIA_PER_S` = 2,5 (≈ 95e centile du
    bruit en double appui), avec patience `SUPPORT_FLANK_LOOKAHEAD_S` = 0,02 s pour traverser une
    pause du flanc. Limite : une pause plus longue que la patience arrête la recherche au milieu du
    flanc (à vérifier en T09 sur une 2e vidéo).
  - **Mesure finale sur Hindelang (2026-12-06)** : 3 phases, aucune en trop, toutes cohérentes.
    Levers : −3, 0, −1 image par rapport au passage 1 ; 0, +5, +4 par rapport au passage 2 (le
    détecteur tombe entre les deux passages humains, qui diffèrent de 3 à 5 images). Poses : −2, +1,
    +3 (passage 1) ; −1, +2, +2 (passage 2), soit ± 3 images (± 12 ms) contre ± 1 entre les deux
    passages humains.
  - Correctifs de la relecture (creux en l'air, double appui minimal, 5 tests) : 110 tests verts,
    mais **régression sur Hindelang** : pose du tour 1 à 1573 au lieu de 1556 (+17 images, 71 ms).
    Après cette pose, les deux pieds au sol, h monte à 0,18 tibia (> `SUPPORT_GROUND_THRESHOLD_TIBIA`
    = 0,08) : le pied droit qui vient de se poser apparaît **6 à 7 px plus bas** que le gauche
    (perspective : plus près de la caméra). C'est le max 0,18 du double appui mesuré plus haut.
    En appui simple, le pied levé est au contraire plus **haut** : le signe de l'écart, rapporté
    au pied levé de la bosse (et non à l'étiquette MediaPipe), sépare les deux cas.
  - Correctif : deux plages au-dessus du seuil bas ne sont fusionnées que si l'écart **signé**,
    rapporté au pied levé de la bosse (pas à l'étiquette MediaPipe), garde le même signe ; un
    changement de signe = le pied a traversé le niveau du sol. Test rouge puis vert
    (`does_not_merge_post_touchdown_perspective_bump`), 111 tests. Hindelang (2026-12-07) :
    retour aux valeurs d'avant la régression : levers −3, 0, −1 (P1) ; poses −2, +1, +3 (P1).
  - Restent ouverts : phase rejetée pour NaN sans trace (CA5, à trancher avant T07b) ; NaN en
    début de vidéo → `[]` au lieu d'une borne `None` ; patience de 0,02 s à 50 i/s sans tolérance
    flottante ; ordre du polynôme et fenêtre minimale de 5 images en dur (à 25 i/s, fenêtre réelle
    200 ms) ; tibia introuvable → `[]`.
  - T07a et l'évolution CA5 (`SupportDetectionResult`, zones illisibles, phases tronquées)
    committés ensemble, le refactor n'ayant pas été isolé à temps.
  - Îlots courts (2026-12-08) : un segment fini de h plus court que la fenêtre Savitzky-Golay
    (< 7 images à 240 i/s) recevait une pente brute `np.gradient` ; elle coupait un trou NaN en
    deux zones illisibles et pouvait créer une phase fantôme `(None, None)`. Correctif : pente NaN
    sous la fenêtre, et `above_low` exige une pente finie. Test rouge puis vert
    (`short_island_stays_unreadable_without_phase`), vérifié par mutation pour les deux lignes.
    Le bruit d'un îlot n'y joue aucun rôle : c'est le saut au-dessus du seuil haut qui crée la
    phase, et la pente finie qui coupe la zone illisible.
  - Contrôle Hindelang (2026-12-08, HEAD contre correctif) : prédiction 0 îlot court donc 0 image
    de variation ; mesuré : h fini sur les 2126 images (aucun îlot, aucune zone illisible),
    6 instants identiques (levers 1479, 1669, 1815 ; poses 1554, 1736, 1880), 3 phases
    cohérentes. Le correctif n'est donc exercé que par le test synthétique, pas sur Hindelang.
  - Effet de bord repéré en amont : un îlot fiable au milieu d'un trou long contourne R2 dans
    T06 → fiche `T06b-ilots-contournent-r2.md`.
  - Entrée de T07b, poignets sur `reference-01` (2026-12-08, chaîne complète T04 → T06b) : au
    moins un poignet fiable **79,1 %** depuis le 1er lever (img 1086, 455/575) et **82,6 %**
    depuis le point bas d'entrée (img 971) ; les deux ensemble **33,4 % / 33,8 %**. Sur
    Hindelang (1479-1880) : 81,8 % et 21,1 %. → P_m depuis un seul poignet (R1, marqué
    interpolé) est le **cas nominal** (~2/3 des images des tours), pas l'exception ; le verdict
    des 80 % reste suspendu à la frontière moulinet / 1er tour (H6).
