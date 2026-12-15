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
  - **Alerte reference-01 (2026-12-08, chaîne T04 → T06b)** : T07a détecte 3 phases cohérentes
    (levers 1083, 1286, 1476) mais **aucune pose datée** (`touchdown_frame = None` ×3). La pointe
    droite (32) est NaN au cœur de chaque appui simple (1118-1151, 1322-1350, 1490-1535 : 140 à
    190 ms, > 100 ms donc non comblés ; visibilité ≥ 0,5 sur 71 à 75 % des images de ces plages),
    tandis que talon D et pied G restent fiables. La bosse s'arrête au trou, le flanc de pose
    part d'un NaN → phase tronquée. t_PD, le KPI principal, n'est donc pas mesurable sur la vidéo
    de référence en l'état. À traiter avant T07c (vue dans l'axe : pointe droite cachée par la
    jambe ? repli sur le talon quand la pointe manque ? H7).
  - Exploration T07b (2026-12-08, hors pipeline, hauteur des poignets lissée ~0,1 s, chaîne
    T04 → T06b) :
    - reference-01 : points bas G / D en image 983/990, 1213/1216, 1416/1411, 1591/1592 (écart
      ≤ 7 images) ; en monde (relatif aux hanches) 965/990, 1195/1210, 1419/1404, 1593/1596
      (jusqu'à 25 images) : fond **en V net en image, plat en monde**. Cycles 990 → 1215 → 1413 →
      1592 : 0,94, 0,83, 0,75 s (les tours accélèrent).
    - Hindelang : poignets très lacunaires ; minimums du D en 1592, 1765, 1904, soit 36, 30 et 27
      images après les poses T08 (Δ > 0 attendu) ; plusieurs « minimums » tombent au bord d'un
      trou (un bord de NaN n'est pas un minimum).
    - Écart D − G (monde) quand les deux sont visibles : vertical 1,3 ± 5,0 cm (Hindelang),
      0,6 ± 2,1 cm (reference-01) ; norme 29 ± 9 / 21 ± 9 cm ; azimut horizontal balayant 200° /
      120° → l'écart horizontal **tourne**, un vecteur moyen constant n'a pas de sens ; le
      vertical est quasi nul.
  - Exploration T07b, bascule 2 → 1 poignet (2026-12-10, hors pipeline, chaîne T04 → T06b) :
    signal `nanmean(y_G, y_D)` en image / tibia_px (moyenne si 2 poignets, repli sur 1, NaN si
    aucun), Savitzky-Golay ordre 3 par segment fini, fenêtre 0,10 s (25 images), point bas =
    maximum local de y, intérieur avec marge d'une demi-fenêtre ; G seul et D seul datés de la
    même façon pour comparaison.
    - reference-01 (tibia 187 px, 930-1642) : 2 poignets 32,7 %, ≥ 1 81,5 %, aucun 18,5 % ;
      marche D − G (2 poignets fiables) +0,016 ± 0,033 tibia, |max| 0,088.

      | Point bas (moy.) | 2 poignets / fenêtre | G seul | D seul | Proéminence | Marge au trou |
      |---|---|---|---|---|---|
      | 982 | 20 % | +1 | — (D dès 990) | 0,22 | 40 img |
      | 1215 | 80 % | −2 | — (D dès 1208) | 0,34 | 44 img |
      | 1413 | 100 % | +3 | −2 | 0,60 | 49 img |
      | 1592 | 100 % | −1 | 0 | 0,82 | 54 img |

      Les deux vraies bascules (982, 1215) déplacent la date de 1 à 2 images ; le seul écart de
      3 images (1413) a 100 % de deux poignets : désaccord propre G / D (1416 / 1411), pas la
      bascule. Aucun poignet interpolé dans les fenêtres (R1 non déclenché). La proéminence
      croît avec les tours (0,22 → 0,82) : avec un seuil de 0,5 tibia, 982 et 1215 étaient perdus.
    - Hindelang (tibia 47,6 px, 1338-1973) : 2 poignets 19,2 %, ≥ 1 75,1 %, aucun 24,9 % ;
      marche D − G +0,007 ± 0,111 tibia, |max| 0,22 (tibia court : 1 px ≈ 0,02 tibia).
      **0 tour sur 3 daté** : le signal moyen est coupé par des trous des deux poignets à la fois
      (1402-1462 = 250 ms, 1604-1645 = 170 ms, 1765-1799 = 140 ms, 1904-1931 = 110 ms, tous
      > 100 ms) ; les bords droits 1462, 1645, 1799, 1904 sont des bords montants censurés (le
      point bas est dans le trou). Seul pic intérieur : 1597, proéminence 0,06 tibia à 7 images
      d'un bord (bruit).
    - Scripts et cache des poses hors dépôt (scratchpad de la séance), non versionnés.
  - Diagnostic des trous de la pointe D sur reference-01 (2026-12-08) : **visibilité brute**
    (0,2 à 0,4 au creux, sans interruption) ; la règle des 20 m/s n'y est pour rien. T06b n'ajoute
    que 13 images devant le 3e trou (1490-1502, comblées avant via un îlot court) ; ce trou
    (1503-1535, 138 ms) dépassait déjà 100 ms. Les « 71-75 % » portaient sur des fenêtres plus
    larges que les trous. La pointe **réapparaît pied encore en l'air** : h = 0,28 / 0,14 / 0,26
    tibia à la fin des trous (1152, 1351, 1536), puis descend vers ~0,04 en une douzaine
    d'images → le flanc de pose est lisible sur des données finies, c'est la règle « bosse
    interrompue par un NaN » de T07a qui le refuse. Le talon D reste fiable pendant les trous.
  - Repérage manuel reference-01, passage 1 (étudiant, 2026-12-08) : levers 1074, 1272, 1463 ;
    poses 1158, 1355, 1546 (toutes après la fin des trous de la pointe D). T07a : levers +9,
    +14, +13 images (38 à 58 ms de retard).
  - Diagnostics (2026-12-08, hors pipeline) :
    - Retard des levers : avant le lever, h n'est pas à 0 mais sur un plateau de 0,09 à 0,11
      tibia (pied D plus **bas** en image que le G : perspective de la vue dans l'axe), puis creuse
      jusqu'à 0,00-0,03 avant de monter. L'écart signé change de signe : |·| fabrique un V, et la
      descente de flanc s'arrête au fond du V (passage du pied D au niveau du pied G), pas au
      début de la montée. Même famille que la bosse de perspective après la pose (correctif du
      signe dans la fusion).
    - Talon D pendant les trous de la pointe : talon G − talon D reste à 0,5-0,86 tibia et ne
      redescend qu'à l'approche de la pose (0,20 en fin de trou 1, 0,04 puis −0,09 à la pose) ; en
      double appui il vaut 0 ± 0,3 (min −0,31, max 0,28). Il prouve la continuité de l'appui
      simple, mais son niveau de fin de trou recoupe la plage du double appui.
    - Ablation Hindelang (pointe D masquée 30 images au milieu de chaque appui simple) : chaque
      phase est coupée en deux, `(lever, None)` + `(None, pose)`, avec les **mêmes** 6 instants
      que sans masque (h = 0,49 à 0,65 en sortie de masque, le fragment repasse le seuil haut). Sur
      reference-01, le fragment après le trou plafonne à 0,28 / 0,14 / 0,26 < seuil haut 0,30 :
      il est écarté, d'où les poses manquantes. Le blocage est dans la fusion
      (`_merge_non_ground_gaps` refuse de fusionner à travers un NaN), pas dans la descente.
  - Correctif 1, première version (pente sur l'écart signé orienté, retour au sol sur `s`),
    contrôle du 2026-12-08 (détecteur HEAD → version signée, écart au passage 1) :
    - Hindelang : levers inchangés (1479, 1669, 1815) ; poses 1554 → **1564**, 1736 → **1742**,
      1880 = (P1 : 1556, 1735, 1877 → écarts −2, +1, +3 deviennent **+8, +7, +3**). Prédiction
      (0, au plus 1-2 images) démentie : la descente suit désormais la bosse de perspective
      d'après la pose (pied D qui « s'enfonce » à −0,18 tibia), ce que le V de |h| arrêtait au
      passage par zéro. Le test `does_not_merge_post_touchdown_perspective_bump` (130 → 140)
      le signalait.
    - reference-01 : levers 1083/1286/1476 → 1077/1280/1471 (P1 : 1074, 1272, 1463 → +3, +8,
      +8 au lieu de +9, +14, +13) ; poses toujours `None` (correctif 2).
    - Conclusion : la pente signée seule ne sait pas où est le sol ; le passage par zéro de |h|
      est juste quand le sol est à 0 (Hindelang, côté pose) et faux quand il est décalé
      (reference-01, côté lever). Reste aussi un retard de 3 à 8 images sur les levers de
      reference-01 (montée lente au décollage, pente < 2,5 tibia/s, seuil réglé en vue de côté).
  - Correctif 1, version finale (2026-12-08) : lever daté par la pente orientée seule ; niveau de
    sol `s_pre` = médiane du signal orienté sur les images finies hors `above_low` dans les 100 ms
    avant le lever (arrêt au premier NaN, repli 0,0) ; pose datée au premier de « pente sous le
    seuil après patience » ou « signal orienté lissé (Savitzky-Golay, même fenêtre) ≤ s_pre ».
    Mesures avant codage : s_pre = +0,02 / +0,02 / +0,06 (Hindelang), −0,09 / −0,11 / −0,08
    (reference-01) ; après les poses de reference-01, l'écart signé se stabilise à +0,04 / 0,00 /
    −0,03, pas à s_pre (rotation de ~180° pendant l'appui simple) : la condition de plancher ne
    s'y déclenche pas, c'est la pente qui arrête (limite connue). Contrôle : Hindelang identique
    à HEAD (6 instants) ; levers reference-01 1077 / 1280 / 1471 (P1 +3, +8, +8), conformes à la
    prédiction ; poses reference-01 toujours `None` (correctif 2).
  - Suites de la relecture du correctif 1 : piège du test du plateau bruité armé (creux de 6 px
    en 217, assertion intermédiaire ; la mutation « signal brut » donne une pose en 217) ;
    repli de `s_pre` à 0,0 conservé, avec au moins 3 images contiguës avant le lever
    (`_MIN_PRE_LIFTOFF_SAMPLES`) ; contrôle inchangé (Hindelang = HEAD, levers reference-01
    1077 / 1280 / 1471). À reprendre en T09 : dans ce test bruité (±0,03 tibia), le lever est daté
    en 95 pour une bosse qui commence en 100 (dérive de 5 images côté lever).
  - Correctif 2 (recollage à travers un trou de la pointe D), prédictions **avant codage**
    (étudiant, 2026-12-08) :
    - reference-01 : poses datées par la pente (s_pre ≈ −0,10 jamais atteint après la rotation),
      pente locale passant sous 2,5 tibia/s juste après chaque pose manuelle → ~1161-1163 (+3 à
      +5 sur 1158), ~1356-1358 (+1 à +3 sur 1355), ~1547-1549 (+1 à +3 sur 1546) ; levers
      inchangés (1077, 1280, 1471) ; `has_internal_gap = True` ×3 ; zones illisibles des trous
      conservées (CA5).
    - Hindelang sans masque : 6 instants inchangés, `has_internal_gap = False` ×3, aucune zone
      illisible (recollage jamais sollicité).
    - Ablation Hindelang (pointe D masquée 30 images au milieu de chaque appui) : 3 phases
      recollées au lieu de 6 demi-phases, `has_internal_gap = True`, mêmes 6 instants, 3 zones
      illisibles (le masque reste loin des fenêtres Savitzky-Golay des flancs).

#### Contrôle après implémentation (correctif 2)

- **Tests :** `make check` vert (`ruff`, `mypy`, 140 tests API dont 42 dans `test_events.py`, 2 tests front).
- **`reference-01` :**
  - Poses : `1162 / 1357 / 1547` (prédit : `1161–1163 / 1356–1358 / 1547–1549` ; écart au repérage manuel P1 : `+4, +2, +1` images).
  - Levers : `1077 / 1280 / 1471` (inchangés).
  - `has_internal_gap = True` sur les 3 phases ; les 4 `unreadable_intervals` (CA5) sont conservés.
- **Hindelang sans masque :** 6 instants strictement inchangés (`1479/1554`, `1669/1736`, `1815/1880`), `has_internal_gap = False` × 3, aucune zone illisible.
- **Ablation Hindelang (pointe D masquée 30 images / 125 ms au milieu de chaque appui) :** 3 phases recollées avec les 6 mêmes instants exacts (`1479/1554`, `1669/1736`, `1815/1880`), `has_internal_gap = True` × 3, 3 zones illisibles CA5 conservées (contre 5 morceaux et perte du lever `1669` sur `HEAD`).

#### Suites pour T09 (relectures du correctif 2, 2026-12-09)

- **Docstring de `_heel_proves_continuity` :** préciser que la vérification par sous-trou
  (absence de NaN et preuve positive > `heel_ground_threshold` sur chaque sous-trou illisible)
  est assurée par l'appelant (`_merge_non_ground_gaps`), tandis que `_heel_proves_continuity`
  contrôle l'absence de NaN et la présence d'au moins une valeur > `heel_ground_threshold` sur
  l'écart passé en argument.
- **Trou de la pointe juste après le lever (lever tronqué à `None`) :** ajouter un test dédié.
  Avec `post_gap_max` étendu jusqu'au segment suivant, la fusion est désormais refusée et le
  lever laissé à `None` dès que le talon redescend sous 0,30 puis remonte vers le tour suivant.
- **Points déjà reportés :** convention N − 1 / N + 1 intervalles ; signalement R1 si le talon
  ponté a été interpolé ; seuil talon 0,30 tibia ; question à l'entraîneuse sur le décollement
  du talon droit pendant le pivot en double appui.
- **Limite physique :** un contact au sol masqué à la fois sur la pointe et sur le talon reste
  indétectable.

#### Décisions T07b (avant implémentation, 2026-12-10)

Mesures correspondantes : « Exploration T07b, bascule 2 → 1 poignet (2026-12-10) », plus haut
dans la liste des décisions.

- **Signal :** `nanmean(y_left_wrist, y_right_wrist)` en coordonnées image (maximum local de `y`), normalisé par `tibia_px`, lissé par Savitzky-Golay d'ordre 3 par segment fini. Aucun recalage d'offset sur la bascule 2 → 1 poignet (les deux bascules réelles restent à 1–2 images) ; l'incertitude propre de la mesure MediaPipe sur un extremum plat est documentée à `± 2–3 images` (`~10 ms` à 240 i/s, cas `1413`).
- **Constantes dédiées dans `config.py` :**
  - `LOW_POINT_SAVGOL_WINDOW_S = 0.10` (~10–15 % d'un tour ; marge au trou `NaN` = demi-fenêtre `0,05 s`, garantissant une fenêtre symétrique sans `mode="interp"`).
  - `LOW_POINT_MIN_PROMINENCE_TIBIA = 0.15` (constante distincte de `SUPPORT_LOW_THRESHOLD_TIBIA` : se place entre le bruit mesuré `0,06` sur Hindelang et le plus petit vrai point bas `0,22` sur `reference-01`, avec ~1,5× de marge de chaque côté ; à revoir en T09).
  - `LOW_POINT_MIN_DISTANCE_S = 0.35` (borne biomécanique contre les doubles pics, sous la durée minimale d'un tour élite).
- **Censure par les trous `NaN` (CA5) :** un extremum à moins d'une demi-fenêtre d'un trou est rejeté, et la proéminence est calculée strictement à l'intérieur du segment fini (biais conservateur assumé).
- **Traçabilité (R1 et source) :** `has_interpolated_window` est vrai si au moins un poignet effectivement utilisé dans `[idx - half_win, idx + half_win]` est interpolé ; `wrist_source` vaut `"both"` si les deux poignets sont fiables sur toute la fenêtre, `"single"` sinon.
- **Hors périmètre T07b :** le comportement de `max(5, ...)` à basse cadence (25 i/s, qui porte la fenêtre à `0,20 s`) reste explicitement hors périmètre (déjà suivi dans les points ouverts pour T09) ; on vérifie R8 sur 120 vs 240 i/s.

#### Suites pour T09 : dérive de l'offset entre poignets (mesure du 2026-12-10)

Dérive `|offset_après − offset_avant|` (médiane des ancres sur 0,02 s, en tibia) sur toutes les
plages mono-poignet encadrées par deux ancres `both_valid` (chaîne T04 → T06b, 240 i/s) :

| Vidéo | Plage (D seul) | Durée | Dérive | Avec 0,10 tibia | Contexte |
|---|---|---|---|---|---|
| reference-01 | 374–442 | 69 img | 0,621 | illisible | avant le lancer (ex-faux point bas 425) |
| reference-01 | 1260–1305 | 46 img | 0,112 | illisible | pendant les tours (entre 1215 et 1413) |
| Hindelang | 1544–1579 | 36 img | 0,268 | illisible | pendant les tours |
| Hindelang | 1702–1743 | 42 img | 0,097 | gardée | pendant les tours |
| Hindelang | 1849–1879 | 31 img | 0,004 | gardée | pendant les tours |
- **Plage `1260–1305` et seuil de dérive provisoire :** réévaluer `LOW_POINT_MAX_OFFSET_DRIFT_TIBIA = 0.10` sur davantage de vidéos (la plage D seul `1260–1305` pendant les tours de `reference-01` est rejetée à `0,112 tibia`, et `1544–1579` sur `Hindelang` à `0,268 tibia`).
- **Mutations T07b non couvertes individuellement :** `offset` entier au lieu de `0.5 * offset` sur une plage à deux ancres (`offset_full_2anchors`), vérification R8 (`120` vs `240 i/s`) ciblée sur `LOW_POINT_OFFSET_ANCHOR_S` et `LOW_POINT_MAX_SINGLE_WRIST_S`, et bornes strictes `<`/`<=` ou moyenne vs médiane d'ancre.

- **5 plages ne font pas une distribution :** `LOW_POINT_MAX_OFFSET_DRIFT_TIBIA = 0.10` est un
  choix provisoire, non justifié statistiquement ; à revoir en T09 sur davantage de vidéos.
- **Pendant les tours, la dérive va de 0,004 à 0,27 tibia,** alors que l'écart D − G mesuré sur
  les images à deux poignets vaut 0,016 ± 0,033 tibia (reference-01). Deux explications à
  départager en T09 : bruit de l'estimateur (tibia de 48 px sur Hindelang, écart D − G ± 0,11
  tibia) ou vrai mouvement relatif des mains.
- **Conséquence du seuil :** 2 des 4 plages pendant les tours passent en illisible. Un point bas
  qui y tomberait serait perdu, mais tracé dans `unreadable_intervals` (CA5), pas silencieusement.

#### Décisions T07b (version finale committée — `5df4766`)

- **Signal et compensation d'offset (`events.py`) :** hauteur verticale image des poignets normalisée par `tibia_px`, lissée par Savitzky-Golay d'ordre 3 par segment fini, construite sans `np.nanmean` (`RuntimeWarning` évité). Sur les plages où un seul poignet est fiable, le poignet manquant est reconstruit par `y_présent + 0.5 * offset` avec `offset = y_manquant - y_présent` estimé par médiane sur les images contiguës adjacentes `both_valid` (`LOW_POINT_OFFSET_ANCHOR_S = 0.02 s`, minimum 1 image à basse cadence), selon trois cas :
  - **deux ancres `both_valid` :** interpolation linéaire entre `offset_before` et `offset_after` uniquement si `|offset_after - offset_before| <= LOW_POINT_MAX_OFFSET_DRIFT_TIBIA (0.10 tibia)` (sans plafond de durée, car le décalage est borné aux deux extrémités) ;
  - **une seule ancre `both_valid` :** décalage constant prolongé jusqu'à `LOW_POINT_MAX_SINGLE_WRIST_S = 0.25 s` à partir de l'ancre, puis `NaN` au-delà ;
  - **aucune ancre `both_valid` :** conservation du poignet présent sans plafond (aucune marche d'offset).
- **Coupure des ponts aveugles (`G seul <-> D seul`) :** lorsqu'une plage mono-poignet touche directement l'autre poignet seul sans image commune `both_valid`, les deux images frontières sont mises à `NaN` pour couper le segment Savitzky-Golay et empêcher le lissage à travers la marche.
- **Constantes dédiées dans `config.py` :**
  - `LOW_POINT_SAVGOL_WINDOW_S = 0.10` (~10–15 % d'un tour ; fixe aussi la marge minimale d'une demi-fenêtre `0,05 s` au bord d'un trou `NaN` pour éviter `mode="interp"`).
  - `LOW_POINT_MIN_PROMINENCE_TIBIA = 0.15` (constante distincte de `SUPPORT_LOW_THRESHOLD_TIBIA`, placée entre le bruit `0,06` sur Hindelang et `0,22` sur `reference-01` ; à revoir en T09).
  - `LOW_POINT_MIN_DISTANCE_S = 0.35` (suppression non-maximale gloutonne globale en secondes par proéminence décroissante, départage des égalités exactes par image la plus précoce).
  - `LOW_POINT_OFFSET_ANCHOR_S = 0.02` (fenêtre d'ancre `both_valid`, minimum 1 image à basse cadence).
  - `LOW_POINT_MAX_SINGLE_WRIST_S = 0.25` (extrapolation depuis une ancre unique : un plafond à `0,10 s` tronquait le flanc gauche de `982` et `1215` — proéminence chutant de `0,22` à `0,011` et de `0,34` à `0,136` — alors que `0,25 s` préserve les 4 points bas des tours).
  - `LOW_POINT_MAX_OFFSET_DRIFT_TIBIA = 0.10` (seuil provisoire ; limite la demi-rampe ajoutée au signal moyen à `<= 0,05 tibia`, laissant `0,10 tibia` de marge face au bruit de `0,06–0,07 tibia`).
- **Zones illisibles (`unreadable_intervals`, CA5) :** regroupent les trous initiaux des deux poignets, les segments finis plus courts que la fenêtre Savitzky-Golay (restés `NaN`), les plages encadrées rejetées pour dérive `> 0,10 tibia`, la partie au-delà de `0,25 s` sur ancre unique, les coupures de ponts aveugles et le cas dégénéré d'une vidéo d'une seule image (`[0, 0]`).
- **Traçabilité R1 et source :** `has_interpolated_window` est vrai si au moins un poignet fini utilisé dans `[frame - half_win, frame + half_win]` **ou** une image d'ancre `both_valid` utilisée pour reconstruire une plage présente dans la fenêtre est interpolé ; `wrist_source` vaut `"both"` si les deux poignets sont fiables sur toute la fenêtre, `"single"` sinon.
- **Résultats du rejeu (`5df4766`) et hypothèse H11 :**
  - `reference-01` : `982, 1215, 1413, 1592` (`0` faux positif ; les artefacts de bascule `382`, `798` et `425` avant le lancer sont éliminés) ; incertitude propre MediaPipe sur extremum plat documentée à `± 2–3 images` (`~10 ms` à 240 i/s, cas `1413`).
  - `Hindelang` : `659, 1048` (avant les tours, `has_interpolated_window=True`), `0` point bas dans les 3 tours (`1338–1973`) avec trous tracés en CA5.
  - Renvoi à **H11** dans `docs/hypotheses-metier.md` (statut « à valider », critique : porte le point bas d'entrée `982` mesuré en `single`, question n° 5 à l'entraîneuse sur le mouvement séparé des mains avant les moulinets).

#### Découpage en tours et métriques T07c (spec finale alignée sur le code)

1. **Identification des tours vs pas parasites (H6, H8, constats 1–4, A–D) :**
   - **Fusion des fragments d'un même appui (constat 2 / 8) :** deux fragments consécutifs `(lever, None)` puis `(None, pose)` sont regroupés en un événement unique uniquement s'ils portent le même `lifted_label`, durent `<= TURN_MAX_SINGLE_SUPPORT_S (0.65 s)` et ne sont séparés par aucun point bas des mains.
   - **Décision « cette phase est-elle un tour ? » (règles de `ec5e6f8`, refondues en T07d) :**
     - **Sans aucun point bas :** les phases forment une chaîne tant que l'écart entre ancres (lever, ou pic en repli) consécutives reste `<= TURN_MAX_DURATION_S (1,30 s)` ; la chaîne s'arrête au premier écart plus grand (les phases suivantes sont ignorées).
     - **Cycle actif :** un cycle `[lp_i, lp_{i+1}]` est actif s'il contient une ancre de phase **ou** chevauche un intervalle illisible des pieds.
     - **Coupure de moulinets (`first_cycle_idx`) :** la **dernière** occurrence du motif de cycles `[vide, vide, actif, actif]` fixe le premier cycle des tours ; les cycles qui précèdent sont ignorés.
     - **Phases avant `first_lp` (B, D) :** retenues seulement si `first_cycle_idx = 0` et si le premier cycle `[first_lp, lp_1]` est actif **ou** qu'aucun cycle ultérieur n'est actif. Chaînage arrière depuis `first_lp` : un écart `<= 1,30 s` garde la phase (la plus proche de `first_lp` s'y ferme) ; un écart `<= 2 × 1,30 s` (hors phase adjacente) insère **un** tour vide (appui raté par T07a) puis garde la phase ; au-delà, la chaîne s'arrête.
     - **Cycle vide après le début des tours (A, b) :** conservé (`support_phase = None`) seulement s'il chevauche un intervalle illisible des pieds **ou** s'il est suivi d'une activité (cycle actif ou phase après `lp_{i+1}`) ; sinon il est ignoré comme post-lâcher.
     - **Phases après `last_lp` (C, c) :** chaîne contiguë (`<= 1,30 s` entre ancres). Si des tours fermés (deux bornes) existent déjà et qu'aucun intervalle illisible des poignets ne couvre `[last_lp, pose de la 1ʳᵉ phase de la chaîne]`, **toute la chaîne** est écartée comme récupération post-lâcher ; sinon elle produit des tours (le premier s'accroche à `last_lp` si `<= 0,75 s`).
     - **Rôle de `TURN_MAX_ENTRY_GAP_S = 0.75 s` :** décide uniquement si un point bas d'entrée (`lp_start` ou `last_lp`) s'accroche comme `start_low_point` (`<= 0,75 s` avant le lever), jamais si la phase est un tour (sur Hindelang, les 3 appuis enchaînés `1,80 s` après `1048` produisent bien 3 tours avec `start_low_point = None`).
   - **Invariant « au plus un lever par tour » :** si un intervalle `[lp_i, lp_{i+1}]` contient `>= 2` levers ou vérifie `span_s > 1.30 s`, il est découpé en autant de tours sans super-tour (`duration_s = None`, `duration_low_confidence = True`), en testant la compatibilité des bornes (`<= 0,75 s` en entrée, `<= 1,30 s`) avant la proximité.
   - **Cycle vide entre deux points bas :** quand il est conservé (règle ci-dessus, quelle que soit sa durée), il porte `support_phase = None` (`support_low_confidence = True`, `delta_low_confidence = True`) ; au-delà de `1,30 s`, ses deux bornes passent à `None`.
   - **Limites connues de `ec5e6f8` (relecture 4, scénarios synthétiques ; les vraies vidéos ne les déclenchent pas) → T07d :** le nombre de tours n'est pas monotone quand on ajoute un point bas ou qu'un appui est raté, et plusieurs pertes ou ajouts de tours se font **sans drapeau**. Détail et tests en `xfail` : `.scratch/T07d-decision-unique-tour.md`.
     - A1 : points bas `508/700/892`, levers `160/352/736` (544 raté) → 1 tour au lieu de 4.
     - A2 : un seul point bas (`100`), levers `160/352` puis un pas court en `620` → 3 tours et `t_double = 0,783 s` sans drapeau (attendu : 2 tours).
     - A3 : deux appuis ratés de suite en plein lancer → le motif de moulinets coupe le lancer (2 tours au lieu de 5) ; ajouter le point bas de clôture fait passer de 4 à 2 tours.
     - N1 : dernier point bas non détecté, poignets lisibles → le dernier tour, pourtant au rythme du lancer, est écarté comme récupération ; points bas `100/292` et levers `160/352/620` → 1 tour (contre 3 avec le seul point bas `100`).
     - N2 : un pas écarté comme récupération compte quand même comme « activité » et fait garder un cycle vide fantôme (`duration_low_confidence = False`).
     - N3 : un pas d'ajustement **dans** le dernier cycle de moulinets devient le tour 1 avec R3 `F/F/F`.
     - N4 : deux appuis ratés de suite avant `first_lp` → un seul tour vide inséré (compte faux de 1).

2. **Point bas retenu pour $\Delta_k$ (H12) :**
   - $\Delta_k = t_{PB, k} - t_{PD, k}$ utilise systématiquement **le point bas de clôture $t_{PB, k}$** du tour $k$ auquel est rattaché le lever (évite tout saut de $\pm T_k$ sur une pose tardive, où $\Delta_k < 0$).

3. **Durée $T_k$, unité de $\phi_k$ (`phi_ratio`) et durées d'appui :**
   - $T_k = t_{PB, k} - t_{PB, k-1}$ et **`phi_ratio` $= \Delta_k / T_k$** (grandeur sans dimension dans le code selon `AGENTS.md`, convertie en degrés $\phi_{\text{deg}} = 360^\circ \times \text{phi\_ratio}$ à l'affichage front selon le cadrage 6.1).
   - $t_{\text{simple}, k} = t_{PD, k} - t_{LD, k}$ et $t_{\text{double}, k} = t_{LD, k+1} - t_{PD, k}$ (de la pose du tour $k$ au lever du tour $k + 1$), calculé uniquement si les deux tours sont contigus (`end_lp == next_start_lp`), `t_simple + t_double <= 1.30 s` et sans intervalle illisible des pieds intercalé (`None` au dernier tour $n$).

4. **Confiance par métrique (R3, `TURN_MIN_RELIABLE_RATIO = 0.80`) et conformité CA5 :**
   - `TurnMetrics.low_confidence` vaut `True` dès qu'au moins un des trois drapeaux R3 est levé :
     - `duration_low_confidence` ($T_k$) : `>= 1` poignet fini sur les fenêtres `LOW_POINT_SAVGOL_WINDOW_S` (`0,10 s`) autour de `start_low_point` et `end_low_point`.
     - `support_low_confidence` ($t_{\text{simple}, k}$, $t_{\text{double}, k}$) : 4 repères des pieds finis sur les fenêtres `SUPPORT_SAVGOL_WINDOW_S` (`0,03 s`) des bornes datées **et** `>= 1` repère visible par pied sur le cycle d'appui et l'ensemble du tour (y compris le double appui du dernier tour sans point bas ; CA5 fixé en durée `~342 ms`, R8).
     - `delta_low_confidence` ($\Delta_k$, `phi_ratio`) : évalué séparément sur les fenêtres locales autour de $t_{PD, k}$ (`0,03 s`, pieds) et de $t_{PB, k}$ (`0,10 s`, poignets).

5. **Valeurs attendues et vérifiées sur `reference-01` et `Hindelang` (240 i/s, chaîne T04 → T07c) :**
   - **`reference-01` :**
     - **Tour 1 (`982 -> 1215`, appui `1077..1162`) :** $T_1 = 0,971\text{ s}$, $t_{\text{simple},1} = 0,354\text{ s}$, $t_{\text{double},1} = 0,492\text{ s}$, $\Delta_1 = 0,221\text{ s}$, $\text{phi\_ratio}_1 = 0,227$ (`81,8°`), R3 `F / F / F`.
     - **Tour 2 (`1215 -> 1413`, appui `1280..1357`) :** $T_2 = 0,825\text{ s}$, $t_{\text{simple},2} = 0,321\text{ s}$, $t_{\text{double},2} = 0,475\text{ s}$, $\Delta_2 = 0,233\text{ s}$, $\text{phi\_ratio}_2 = 0,283$ (`101,8°`), R3 `F / F / F`.
     - **Tour 3 (`1413 -> 1592`, appui `1471..1547`) :** $T_3 = 0,746\text{ s}$, $t_{\text{simple},3} = 0,317\text{ s}$, $t_{\text{double},3} = \text{None}$, $\Delta_3 = 0,188\text{ s}$, $\text{phi\_ratio}_3 = 0,251$ (`90,5°`), R3 `F / F / F`.
   - **`Hindelang` :** point bas `1048` (`1,80 s > 0,75 s` avant le 1ᵉʳ lever `1479`) non accroché ; **3 tours** émis avec `start_low_point = None`, `end_low_point = None`, $T_k = \Delta_k = \text{phi\_ratio} = \text{None}$, $t_{\text{simple}} = 0,312 / 0,279 / 0,271\text{ s}$, $t_{\text{double}} = 0,479 / 0,329 / \text{None}\text{ s}$, R3 `T / F / T`.
   - **Suite pour T09 :** sur `reference-01`, les levers des tours 2 et 3 sont détectés `+8` images (`~33 ms`) après le repérage manuel (`1280` vs `1272`, `1471` vs `1463`), sous-estimant $t_{\text{simple}}$ et surestimant $t_{\text{double}}$ d'environ `30 ms` sans affecter $\Delta_k$.