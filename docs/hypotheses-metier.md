# Hypothèses métier

Ce que le code et les fiches supposent du lancer de marteau, et qui doit être confirmé par
l'entraîneuse ou une source publiée. Ni l'étudiant ni l'agent ne sont experts : une hypothèse
non validée n'est jamais présentée comme un fait. Mise à jour à chaque ticket (skill
`hypotheses-metier`). Les réponses de l'entraîneuse vont aussi dans `docs/cadrage.md`, section 12.

Statuts : **à valider** · **validée** (entraîneuse) · **invalidée** (ce qui a changé) ·
**publiée** (source écrite, à faire confirmer pour notre athlète) · **à mesurer** (sur nos vidéos,
l'entraîneuse ne peut pas la chiffrer).

Sources ajoutées le 2026-12-06 par une recherche bibliographique : les références sont notées
telles qu'elles ont été citées ; **lien exact à ajouter** pour celles qui n'en ont pas encore.

| # | Hypothèse | Utilisée dans | Source | Statut | Question à poser à l'entraîneuse |
| --- | --- | --- | --- | --- | --- |
| H1 | Chez un droitier, le pied gauche reste au sol pendant tous les tours (transferts talon → pointe) ; le pied droit se lève (appui simple) et se repose (double appui) à chaque tour. Exception connue : le pas de rattrapage après le lâcher | T05 (identifier le pied droit malgré le miroir face/dos), T07 (KPI principal) | Castaldi et al. 2022 (revue, lien à ajouter) ; [Frontiers, 2024](https://www.frontiersin.org/journals/bioengineering-and-biotechnology/articles/10.3389/fbioe.2024.1449465/full). Observé sur la vidéo de validation (lancer de l'étudiant, droitier, T05b, 2026-12-12) : seule la jambe droite se lève aux tours 1 à 3 (vidéo, et étiquettes brutes de MediaPipe à 240 i/s) | **publiée, critique** | « Chez moi, le pied gauche décolle-t-il à un moment avant le lâcher ? » |
| H2 | Droitier : rotation antihoraire vue de dessus ; gaucher : horaire, rôles des pieds inversés. Le sens est un paramètre | Cadrage section 1 ; pistes de T05 | Source publiée citée (lien à ajouter). Vidéo de validation (lancer de l'étudiant, 2026-12-12) : droitier, rotation antihoraire. Mesuré (T07h, 2026-12-15) : sur les 3 vidéos (droitiers, pied levé `right` à chaque tour), l'angle atan2(z, x) de Pₘ autour du milieu des épaules, en coordonnées monde MediaPipe, **croît** pendant les tours (+892° à +895° sur Luminy et reference-01, +160° sur la partie lisible d'Hindelang), aux deux cadences. Signe cohérent, mais la chiralité du repère monde de MediaPipe n'est pas vérifiée : pas de drapeau H2 tant qu'un lancer de gaucher (ou une rotation de sens connu filmée) ne l'a pas confirmé | publiée ; contrôle automatique H2 **en attente** | « Vos athlètes sont-ils tous droitiers ? » |
| H3 | Aucune articulation ne dépasse 20 m/s par rapport au bassin | T04 (`MAX_LANDMARK_SPEED_MPS`) | Boule ≈ 27,9 m/s au lâcher chez les finalistes hommes ([Brian Mac](https://brianmac.co.uk/hammer/index.htm)). Estimation pour notre niveau (lancer ≈ 37 m) : boule ≈ 19 m/s, ≈ 10 rad/s, mains à 0,5-0,7 m de l'axe → 5-7 m/s | à mesurer (T09) | Aucune : à mesurer. Piste : seuil plus serré pour les mains (~12 m/s), à décider sur données |
| H4 | Pendant un tour, les pieds sont écartés d'environ 50 cm, et se rapprochent à moins de 10 cm au croisement | T05 / T05b (dimensionnement de `SWAP_COLLAPSE_DIST_M = 0,16 m`, `SWAP_CLEAN_DIST_M = 0,25 m` et `SWAP_PENALTY_M = 0,10 m` : garantit $d_{\perp,\min}(0,25) = 0,150\text{ m} < 0,16\text{ m}$ au croisement) | Supposé. Mesuré sur la validation (étudiant, T05b, 2026-12-14, 3 tours f=1062..1668, 240 i/s, visibilité ≥ 0,5, distance 3D L − R en coordonnées monde) : pointes médiane 52,3 cm (≈ 50 cm confirmé), mais minimum 17,3 cm (@1392), chevilles 19,3 cm, genoux 21,7 cm, p05 ≈ 23–25 cm : en appui simple, la jambe droite contourne la gauche en profondeur et en hauteur. Pendant la bascule miroir de MediaPipe (309..324), les paires tombent à 2,8–3,2 cm (genoux 9,3 cm) | **invalidée** pour le croisement (« moins de 10 cm » faux sur la validation : ≥ 17 cm en 3D) ; écart médian ≈ 50 cm confirmé ; à recouper sur une 2e vidéo | Les centimètres se mesurent (l'entraîneuse raisonne en repères). Question qualitative : « Pendant l'appui simple, à quel moment du tour le pied droit passe-t-il le plus près du pied gauche ? » |
| H5 | Le point bas des mains est le point bas du marteau (mains, câble et boule alignés) | Cadrage 6.6, T07 (découpage en tours, avance du pied droit) | Littérature : en double appui, axe des pieds devant les hanches, devant les épaules, devant le câble ([Frontiers](https://www.frontiersin.org/journals/bioengineering-and-biotechnology/articles/10.3389/fbioe.2024.1449465/full), étude Konstanz, lien à ajouter). **Attention** : ce retard est mesuré entre les épaules et le câble ; les mains sont au bout des bras, sur la ligne du câble. Il ne prouve donc pas un décalage mains → boule | à mesurer | « Le point bas de la boule arrive-t-il en même temps que celui des mains ? » (qualitatif). Le décalage en ms se mesure : boule repérée à la main sur ~10 points bas, comparée aux mains. Ordre de grandeur si décalage : 10° à 10 rad/s ≈ 17 ms |
| H6 | Un cycle est un moulinet si la ligne des hanches tourne de moins de 180°, un tour sinon | Cadrage 6.6, T07 | Cadrage | à valider + **risque technique** : la rotation des hanches subit le miroir face/dos (T05). Piste (littérature : les deux pieds restent au sol pendant les moulinets, lien à ajouter) : un cycle est un tour s'il contient une phase où **un** pied quitte le sol, quel que soit son étiquette → insensible au miroir | « Comment distinguez-vous à l'œil le dernier moulinet du premier tour ? » |
| H7 | Pied droit « posé » = premier contact avec le sol après l'appui simple ; « levé » = dernier contact. Le pied se pose d'abord sur l'avant (supposé) : suivre la pointe plutôt que le talon | T07 (instants t_PD, appuis) | Convention des études sur l'instant de pose du pied droit (Hay, 1978 ; Frontiers 2024) ; « pose sur l'avant » : supposé | publiée (convention) ; pose sur l'avant à vérifier sur vidéo | « Votre "posé", c'est le premier contact ? » |
| H8 | Durée de tour de référence | T07, T09 (vraisemblance des durées) | 0,49-0,65 s au 4e tour chez des lanceuses à ~62 m ([Frontiers, 2024](https://www.frontiersin.org/journals/bioengineering-and-biotechnology/articles/10.3389/fbioe.2024.1449465/full)). Notre athlète : 3 tours, niveau plus bas, ≈ 0,65 s par tour estimé sur une vidéo à 6 i/s (imprécis). Critère robuste : l'appui simple raccourcit d'un tour à l'autre, les durées de tour baissent | publiée ; valeurs de notre athlète à mesurer | « Ces durées correspondent-elles au niveau de vos athlètes ? » |

| H9 | En appui simple, le pied droit s'élève nettement (ordre de grandeur supposé : 10 cm ou plus) au-dessus du pied gauche, assez pour être distingué du bruit de MediaPipe et du déroulé talon → pointe du pied gauche | T07a (seuils de pose et de lever) | Supposé | à mesurer + **critique** (porte t_PD) | « En appui simple, le pied droit reste-t-il bas, en rasant le sol, ou se lève-t-il nettement ? Cela change-t-il d'un tour à l'autre ? » |

| H10 | À l'entrée de chaque tour, en double appui, le lanceur pivote sur le **talon gauche**, pointe gauche levée, juste avant le lever du pied droit | T07a (fausse bosse de \|Δy\| entre pointes en double appui ; choix du point de contact de chaque pied) | Observé sur Hindelang (pointe 31 +10 px, talon 29 au sol, vers les images 1460, 1645, 1800) ; cohérent avec les transferts talon → pointe de H1 | à valider | « À l'entrée de chaque tour, le pied gauche pivote-t-il sur le talon, pointe levée, avant que le droit décolle ? Est-ce le cas chez tous vos athlètes ? » |

| H11 | Les deux mains tiennent la poignée ensemble et bougent comme un seul point pendant les tours ; **avant les moulinets**, elles peuvent bouger indépendamment (une main saisit la poignée pendant que l'autre la tient ?) | T07b (`detect_hand_low_points` : reconstruction du signal des mains quand un seul poignet est fiable, décalage G/D) ; porte le point bas d'entrée, mesuré sur un seul poignet sur reference-01 (982) | Mesuré sur reference-01 (2026-12-10, image, chaîne T04 → T06b) : écart vertical D − G de 0,016 ± 0,033 tibia pendant les tours (max 0,088), mais jusqu'à ± 0,5 tibia avant le lancer (images ~300-450, changement de signe, sans inversion G/D décelée) ; cet écart a créé 3 faux points bas (382, 798, 425). Mains jointes pendant les tours : supposé | à valider + **critique** (découpage en tours, point bas d'entrée) | « Avant les moulinets, l'athlète tient-il la poignée d'une seule main, ou les deux mains bougent-elles séparément ? À partir de quel moment les deux mains sont-elles jointes sur la poignée ? » |

| H12 | L'avance du pied droit Δ_k se mesure par rapport au point bas **qui clôt le tour** où le pied se pose (le point bas qui suit la pose), et non au point bas le plus proche ; le 1er tour s'ouvre au dernier point bas des mains avant le 1er lever du pied droit, les cycles précédents sans appui simple étant des moulinets | T07c (`detect_turns` : association pose → point bas, Δ_k et φ_k ; découpage moulinets / tours, piste de H6) | Supposé (choix de T07c, 2026-12-10, pour éviter un saut de ± T_k sur une pose tardive) ; cadrage 6.1 dit « le point bas le plus proche » | à valider + **critique** (KPI principal) | « Quand vous dites que le pied droit se pose avant le point bas, c'est toujours le point bas qui suit la pose dans le même tour ? Et le premier tour commence-t-il au point bas qui précède le premier décollement du pied droit ? » ; « Pendant les moulinets, l'athlète fait-il parfois un pas d'ajustement (pied qui décolle) avant le premier vrai tour ? » ; « Après le lâcher, y a-t-il presque toujours un pas de récupération du pied droit ? » |

| H13 | Pendant les tours, le segment poignet gauche → poignet droit est surtout **tangentiel** à la trajectoire des mains (perpendiculaire au rayon épaules → Pₘ). Un seul poignet donne alors une vitesse proche de celle de Pₘ (écart ≪ ω·d/2) | T07f (Q1 : vitesse calculée sur un seul poignet quand l'autre manque) | Mesuré sur les 3 séquences T09 (`w`, 2026-12-15, angle φ 0°=radial / 90°=orthogonal) : médiane 71,0–73,6° (cos φ ≈ 0,30 → erreur vitesse ≈ 6–8 %) ; 10 % moins favorables 38,4–41,1° (cos φ ≈ 0,77 → erreur vitesse ≈ 15–21 %) pour d/2 = 8,5–11,5 cm et R_bras mesuré ≈ 0,43 m (rejeu T07f, 2026-12-15 ; avec r = 0,60 m on trouvait 4–6 % et 11–15 %) | **partiellement confirmée** (3 séquences T09 ; jamais fiable au sens CA8 ±1 %) | Question d'affichage associée : point 8 ci-dessous |

| H14 | D'un tour à l'autre, l'écart entre deux levers du pied droit varie peu : entre 0,70 et 1,40 fois l'écart précédent (les tours raccourcissent ; le lever glisse selon la fin du double appui). Un écart de 1,8 à 2,3 fois signale un appui raté par la détection. Après le lâcher, le pas de récupération du pied droit est soit plus court qu'un appui de tour (< 0,8 × la médiane), soit sans point bas des mains pour clore un tour | T07d (`_build_support_chains` : bandes `TURN_CHAIN_RATIO_*` et `TURN_MISSED_RATIO_*` ; `_drop_short_trailing_step`, `_drop_unclosed_late_step` ; décisions du 2026-12-15 et 4 relectures) | Mesuré : Hindelang 0,77 (tours qui raccourcissent) ; scénario CA9 à 1,22 ; pas de récupération du constat 4 à 1,68 × la cadence ; pas courts de 40 à 60 images contre 80 pour un appui de tour (240 i/s). Bornes 0,70 / 1,40 / 1,80 / 2,30 : choisies (mode PRODUIRE), pas mesurées sur plusieurs athlètes | à valider + **critique** (nombre de tours, donc tous les KPI par tour) | « D'un tour à l'autre, un tour peut-il durer nettement plus longtemps que le précédent (plus de 1,4 fois), ou nettement moins (moins de 0,7 fois) ? » ; « Après le lâcher, combien de temps après la dernière pose vient le pas de récupération ? Peut-il venir aussi tard qu'un ou deux tours complets ? » |

## Questions en attente pour le prochain échange

Regroupées pour le tournage (tâche 2), avec les points ouverts de la section 12 du cadrage :

1. H1 : le pied gauche décolle-t-il avant le lâcher ? (critique pour le KPI principal)
2. H7 : son « posé » = premier contact ? Et son « levé » : talon qui décolle, pointe qui ne porte
   plus, ou dernière image de contact ? (2e passage T08 : levers à 3-5 images d'écart, poses à ± 1)
3. H5 : point bas de la boule simultané à celui des mains ? (qualitatif ; le décalage se mesure)
4. H6 : son repère à l'œil pour le premier tour.
5. H11 : avant les moulinets, une seule main sur la poignée, ou deux mains qui bougent séparément ?
   À partir de quand sont-elles jointes ? (critique : point bas d'entrée)
6. H12 : Δ_k mesuré par rapport au point bas qui suit la pose dans le même tour ? 1er tour ouvert
   au point bas qui précède le 1er décollement du pied droit ? (critique : KPI principal ; complète H6)
   Pendant les moulinets, un pas d'ajustement (pied qui décolle) avant le 1er vrai tour est-il
   courant ? Après le lâcher, le pied droit fait-il presque toujours un pas de récupération ?
   (T07c : un tel pas ne doit ouvrir ni ajouter de tour)
   T07d : ce pas d'ajustement peut-il venir 1 à 2,5 s avant le 1er vrai tour ? Un pas pendant les
   moulinets, au même rythme que les tours, est-il possible ? (aujourd'hui il compte comme 1er tour)
7. H4 : pendant l'appui simple, à quel moment du tour le pied droit passe-t-il le plus près du
   pied gauche ? (qualitatif ; T05b : c'est là qu'un faux échange gauche/droite est le plus facile)
   En appui simple, le pied droit passe-t-il au-dessus et derrière le pied gauche, ou rase-t-il
   le sol près de lui ? (validation : jamais à moins de 17 cm en 3D ; propre à ce geste ou général ?)
   La position de départ et celle des moulinets sont-elles toujours pieds écartés, à environ la
   largeur des épaules ? (T05b : un arrêt prolongé pieds joints masquerait les jambes en début de vidéo)
8. T07f (Q1) : sur un tour où un seul poignet est visible sur une partie du tour, vaut-il mieux
   afficher une vitesse approximative, marquée comme telle, ou ne pas afficher de vitesse du tout
   sur ce tour ? (décision provisoire : vitesse approximative marquée ; « pas du tout » → `None`)
9. H14 (T07d, critique : nombre de tours) : d'un tour à l'autre, un tour peut-il durer plus de
   1,4 fois le précédent, ou moins de 0,7 fois ? Après le lâcher, combien de temps après la
   dernière pose vient le pas de récupération : peut-il venir 1,8 à 2,3 tours plus tard ? Est-il
   en général plus court qu'un appui de tour ?
10. T07d : au lâcher, les pieds sont-ils souvent masqués brièvement (par la boule, le filet ou le
    corps) ? (une zone illisible des pieds en fin de lancer peut cacher un dernier appui)
11. Toujours en suspens : disponibilité pour tester l'app à la fin, consentement des athlètes filmés.

## À mesurer sur nos vidéos (T07, T09)

- H3 : vitesse maximale des mains et des pieds par rapport au bassin → seuil de `mark_missing`.
  Première mesure (validation, T05b, 2026-12-12) : pointe du pied droit (32), images 1150..1260
  à 240 i/s, positions monde à visibilité ≥ 0,5, différences finies entre images : médiane
  4,88 m/s, p90 8,33 m/s, max 28,05 m/s. Le max dépasse 20 m/s : sauts aberrants de MediaPipe ou
  bruit amplifié par les différences finies non lissées, à recouper ; statut inchangé.
- H9 : mesuré sur Hindelang (T07a, 2026-12-06) : |Δy| entre pointes, médiane 22 px en appui simple
  (pics 44 / 36 / 34 px, décroissants) contre 2,7 px en double appui (max 10,5 px) : lever net
  chez cet athlète d'élite ; statut inchangé tant que la coach et une 2e vidéo n'ont pas confirmé.
- H4 : écart des pieds en double appui et au croisement → `SWAP_COLLAPSE_DIST_M`, `SWAP_CLEAN_DIST_M` et `SWAP_PENALTY_M`.
  Première mesure (validation, T05b, 2026-12-14, voir le tableau) : séparation 3D minimale
  17,3 cm aux pointes, 5 à 6 fois l'écrasement de la bulle miroir (2,8–3,2 cm). Repères
  cinématiques associés (pointes 31/32, Savitzky-Golay ordre 3, fenêtre 80 ms) : v p90 ≈ 4,6–4,9 m/s,
  a p90 ≈ 117–130 m/s² (fenêtre 50 ms : 190–203 m/s²), quasi identiques à 120 et 240 i/s.
- H5 : décalage point bas mains / boule (boule repérée à la main, hors
  `apps/api/tests/fixtures/reference/`).
- H8 : durées de tour et d'appui de notre athlète, à 120-240 i/s.
  Premier repère (Hindelang, 3 tours, repérage manuel T08) : appui simple 308 → 275 → 254 ms,
  double appui 471 → 338 ms, tours 779 → 613 ms : décroissance conforme à H8.
