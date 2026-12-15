# T05b — R8 sur la correction des inversions gauche/droite (120 vs 240 i/s)
- Mode : APPRENDRE (code dans `apps/api/src/hammer/pipeline/cleaning.py`, écrit par l'étudiant ;
  l'agent explique, questionne et relit — skill `tuteur`). D'abord un test qui échoue, puis le
  correctif (AGENTS.md).
- Statut : **terminé** (2026-12-15).
- Départ : diagnostic de T07e partie A (2026-12-11) : sur la validation, la phase d'appui du
  tour 1 est perdue à 120 i/s parce que `fix_left_right_swaps` ne se comporte pas comme à 240 i/s,
  pas à cause de T07a.
  **Diagnostic corrigé (2026-12-12, voir « Faits mesurés »)** : le déclencheur n'est pas le trou du
  pied droit au tour 1 mais la **sortie d'un miroir face/dos transitoire de MediaPipe** vers
  1,33 s (images 317..324 à 240 i/s). Cette bascule progressive (~29 ms) est coupée en deux
  demi-pas à 240 i/s (l'image 319 tombe à mi-chemin) et franchie en un seul pas à 120 i/s
  (318 → 320) : seule la version à 120 i/s la détecte, puis la continuité verrouille l'erreur
  initiale de MediaPipe jusqu'aux tours. La version à 240 i/s a les bonnes étiquettes aux tours
  parce qu'elle rate aussi l'entrée du miroir : ses deux erreurs s'annulent.
- Action : rendre `fix_left_right_swaps` invariant en cadence (R8) dans son rôle de continuité
  temporelle : un même mouvement, décrit en secondes, doit donner les mêmes échanges à 120 et à
  240 i/s (à une image de la cadence la plus basse près). Trois volets :
  1. ne plus faire dépendre la décision du pas `t - 1` (qui change avec dt) : comparer à une
     référence temporelle ;
  2. tolérance flottante sur `max_ref_age_s` (même problème que `INTERP_GAP_TOL_S` en T06) ;
  3. comportement quand `n_valid == 0` au milieu d'une plage inversée (aujourd'hui : l'état est
     relâché, les étiquettes brutes reviennent).
- Résultat attendu :
  - tests synthétiques paramétrés par la cadence (`@pytest.mark.parametrize("fps", [120.0, 240.0])`),
    rouges avant le correctif (voir « Tests à écrire d'abord ») ;
  - rejeu `--decimate 2` de la validation : mêmes échanges aux deux cadences (à ± 1 image de
    120 i/s) ; plus de coupure d'état sur 616..620 et 707..710 ;
  - **mesurés et consignés, pas présumés** : l'entrée du miroir (300..316) est-elle détectée ?
    effet sur T07a (tour 1 à 120 i/s, pose ≈ 626 à ± 1 image, drapeaux R3) et sur les tableaux de
    T09 à 240 i/s ;
  - Tokyo 85–135 toujours corrigé, aux deux cadences.
- Vérification : `make test-one F=apps/api/tests/pipeline/test_cleaning.py`, `make check`, rejeu
  des trois vidéos à 240 et 120 i/s (`apps/api/scripts/t09_rejeu.py rejeu … [--decimate 2]`),
  relecture `code-reviewer`.
- Hors périmètre :
  - le seuil de trou de T06 (0,10 s) et son déplacement d'une image à 120 i/s (jugé acceptable,
    voir T07e) ; T07a ;
  - l'**ancrage absolu** des étiquettes (H1, H2) : fiche dédiée si le rejeu montre qu'un miroir
    initial reste verrouillé jusqu'aux tours (voir « Décisions »).
- Ordre : après T07e partie B, avant la clôture de T07e partie A (dont A1 suppose une entrée
  propre) ; puis, si besoin, la fiche d'ancrage absolu.

## Faits mesurés (validation, tour 1)

| Cadence | Échanges T05 | Trous après T06 | Effet sur T07a |
|---|---|---|---|
| 240 i/s | aucun | RF manquant 1192..1243 (0,2208 s) | fusion (talon 0,168..0,897), phase (1170, 1255) |
| 120 i/s | inversion sur une grande plage, retour bref à « non inversé » sur 616..620 | trou transféré sur LF 602..615 (0,125 s) ; trou court RH/RF 616..620 (0,05 s, interpolé) | `ground_contact=True` bloque la fusion ; fragment (622, 625) à 0,256 < 0,30 éliminé → (585, None) |

Correspondance des images : `--decimate 2` garde les images paires **après** MediaPipe
(`slice(None, None, 2)`) : l'image k à 120 i/s est l'image 2k à 240 i/s (160 ↔ 320, 159 ↔ 318 ;
319 n'existe pas à 120 i/s). `fix_left_right_swaps` tourne avant `mark_missing` dans le rejeu :
il reçoit la sortie brute de MediaPipe, sauts aberrants compris.

## Faits mesurés (2026-12-12, étudiant)

**Plages `swapped`** : 240 i/s : aucune. 120 i/s : (160, 615) (1,333..5,125 s), (621, 706)
(5,175..5,883 s), (711, 881) (5,925..7,342 s). La divergence démarre bien avant le tour 1.

**Origine : miroir face/dos transitoire de MediaPipe.** Visage : `nose_z` passe de −0,242
(f=180) à +0,146 (f=310) puis revient à −0,103 (f=350) ; épaules, hanches et chevilles passent
toutes en « − » (305..316) puis reviennent en « + » (318..340). Jambes : bulle d'environ 60 ms
(~1,29..1,35 s), entrée sur 309..315, sortie sur 317..324.
- Entrée (mesure du 2026-12-12, corrige l'hypothèse « les genoux bloquent ») : jambes quasi
  immobiles jusqu'à f=309 (d ≤ 0,01 m) ; l'entrée dure 25 ms (1,2875..1,3125 s) et bascule les
  quatre paires, genoux compris. Coûts cumulés 300 → 316 (cd / cc, rapport) : genoux
  0,353 / 0,212 (0,60) ; chevilles 0,594 / 0,264 (0,44) ; talons 0,616 / 0,237 (0,38) ; pointes
  0,712 / 0,220 (0,31) ; total cd = 2,275 m, cc = 0,933 m, rapport 0,410 < 0,50,
  gain moyen +0,336 m. Comparée à l'avant-bascule, l'entrée serait détectée ; elle est ratée aux
  deux cadences parce que chaque pas découpe la transition (f=311 : 0,659 ; f=315 : 0,571) et que
  la référence est écrasée en cours de bascule.
- Sortie (317..324) : v26 tombe à 0,48 < 0,50 à f=320 : les genoux ne votent plus (n_valid 4 → 3).

**Coordonnées brutes (240 i/s)** : hauteurs quasi constantes (27L ≈ 0,73, 28R ≈ 0,71), mais 27L
et 28R échangent symétriquement leur position horizontale en 7 images (29 ms) :

| Image | 27L x monde (x image) | 28R x monde (x image) |
|---|---|---|
| 317 | −0,091 (0,471) | +0,135 (0,584) |
| 319 (mi-chemin) | +0,066 (0,517) | +0,038 (0,537) |
| 324 | +0,189 (0,560) | −0,124 (0,492) |

**Trace des coûts** (cd = c_direct, cc = c_crossed, seuils : ratio < 0,5 et gain > 0,05 m) :

| Cadence | Image (n° à 240 i/s) | Pas | n_valid | cd | cc | cc / cd | gain | Échange |
|---|---|---|---|---|---|---|---|---|
| 240 | 318 | 317 → 318 | 4 | 0,6184 | 1,4141 | 2,287 | −0,1989 | non |
| 240 | 319 | 318 → 319 | 3 | 0,3093 | 0,3232 | 1,045 | −0,0046 | non ; 319 devient la référence |
| 240 | 320 | 319 → 320 | 3 | 0,3036 | 0,3955 | 1,303 | −0,0306 | non |
| 240 | 321 | 320 → 321 | 3 | 0,2642 | 0,9415 | 3,564 | — | non |
| 120 | 159 (318) | 316 → 318 | 4 | 0,4268 | 1,2249 | 2,870 | — | non |
| 120 | 160 (320) | 318 → 320 | 3 | 0,6026 | 0,2741 | 0,455 | +0,1095 | **oui** |
| 120 | 161 (322) | 320 → 322 | 2 | — | — | 0,406 | +0,2149 | oui ; verrouillé jusqu'à 615 |

**Aller-retour sur 316 → 317 → 318** (pourquoi cd(317→318) = 0,618 > cd(316→318) = 0,427) : les
quatre paires reculent puis repartent vers le croisement, visibilités toutes ≥ 0,51. Coût direct
par paire (316→317 / 317→318 / 316→318) : genoux 0,028 / 0,061 / 0,033 ; chevilles
0,053 / 0,179 / 0,128 ; talons 0,055 / 0,194 / 0,142 ; pointes 0,063 / 0,185 / 0,124.

**Retours brefs à `swapped=False` sur 616..620 et 707..710 (120 i/s)** : pas des désinversions.
Ce sont des images où v28 < 0,5 et v30 < 0,5, avec `n_valid == 0` : aucun échange n'est appliqué,
les étiquettes brutes reviennent au milieu d'une plage inversée, puis `swapped=True` reprend à 621
et 711. Cette coupure d'état sur 616..620 casse `signed_h` en plein appui simple dans T07a.

**Bonnes étiquettes aux tours** : brut MediaPipe à 240 i/s (y image plus petit = plus haut), le
pied étiqueté droit est le plus haut sur les trois tours : T1 @1188 0,587 contre 0,728 ;
T2 @1405 0,576 contre 0,691 ; T3 @1585 0,554 contre 0,677. À 120 i/s (inversé), le pied levé
devient le gauche. Confirmé par l'étudiant (2026-12-12) : la validation est son propre lancer,
droitier, rotation antihoraire, seule la jambe droite se lève à T1–T3 (H1, H2). Images 316 et 324
pas encore examinées à l'œil ; un aller-retour de 180° en quelques dizaines de ms, pieds au sol,
pendant la mise en place, est physiquement exclu.

**Vitesse de la pointe du pied droit (32), images 1150..1260, visibilité ≥ 0,5** : 240 i/s
(n = 68) médiane 4,88 m/s, p90 8,33, max 28,05 ; 120 i/s (n = 34) médiane 4,84 m/s, p90 9,33,
max 17,57. La médiane ne baisse pas : le mouvement réel domine le bruit ; le pic à 28 m/s est un
saut isolé.

## Questions de diagnostic

1. ~~Grandeurs comparées et unités~~ (2026-12-12) : âge de la référence en secondes ; visibilité
   sans unité, image par image ; `cost_ratio` sans unité mais pas invariant (cd croît avec v·dt,
   cc reste dominé par l'écart entre les jambes) ; `mean_gain` en mètres entre deux images.
2. ~~Déplacement v·dt~~ (2026-12-12) : doublé à 120 i/s. Dans le cas limite (cc ≈ 0, une paire),
   le gain dépasse 0,05 m dès que (v_L + v_R) > 12 m/s à 240 i/s, contre 6 m/s à 120 i/s
   (repère monde centré sur le milieu des hanches : v_L ≠ 0). Le glissement de MediaPipe sur
   317..324 se comporte comme un mouvement continu : l'analyse s'y applique telle quelle.
3. Pendant un trou de pied (RF manquant), sur quelles paires la décision repose-t-elle ? Est-ce
   que « gain moyen par paire valide » change de sens quand il ne reste qu'un point d'un pied ?
   ~~Que doit décider le groupe quand ses paires ne sont pas d'accord ?~~ (2026-12-12) : à
   l'entrée, les genoux basculent aussi ; décision unique au niveau du groupe (voir « Décisions »).
4. `SWAP_MAX_REF_AGE_S` est en secondes : la référence vieillit-elle pareil aux deux cadences ?
   Que se passe-t-il quand la référence est trop vieille, juste au milieu d'un trou ? (Piste :
   comparaison `>` sans tolérance à exactement 12 images à 120 i/s ou 24 à 240 i/s.)
5. ~~Retour à « non inversé » sur 616..620~~ (2026-12-12) : `n_valid == 0`, l'état est relâché.
6. Si l'état est maintenu quand `n_valid == 0` : jusqu'à quand ? Que fait-on quand toutes les
   références ont expiré (limite connue de la docstring : retour d'occlusion > `max_ref_age_s`) ?

## Conception (2026-12-12, finalisée le 2026-12-15)

**Écarté : référence EMA sur les positions** (constante de temps τ, α = 1 − e^(−Δt/τ)). L'oubli
est bien invariant en cadence, mais le retard v·τ en mouvement réel rend τ impossible à choisir :
- borne basse (rampe 1D de durée T, détection à la fin de la rampe) : r_L(T) = 1 − k(1 − e^(−1/k)),
  k = τ/T, condition r_L(T) < 1/3 ⇔ k > 1,144 : τ > 28,6 ms (T = 25 ms), τ > 34,3 ms (T = 30 ms) ;
- borne haute (pieds qui se croisent en sens opposé à v, séparation minimale d⊥) : pas de faux
  échange si τ ≤ 2·d⊥/v : τ ≤ 24 ms (v = 8,3 m/s, d⊥ = 10 cm), τ ≤ 12 ms (d⊥ = 5 cm) ;
- les deux bornes sont incompatibles **si d⊥ ≤ 10 cm (H4, supposé, à mesurer)** ;
- un demi-tour rigide ne pose pas de problème : rapport cc/cd = √(4 + (ωτ)²)/(ωτ) > 1 pour tout τ.
  Le cas dangereux est le croisement rapproché, pas la rotation.
- Repères : demi-tour réel sur la validation 360 à 495 ms (tours de 0,987 / 0,817 / 0,721 s,
  T09), contre 25 à 29 ms pour la bascule de MediaPipe ; à mi-bascule (f=319), y constant,
  Δz ≈ 2,4 cm : les chevilles se traversent presque en ligne droite.

**Images à mi-bascule** : ni A ni B. En 1D (référence tenue à A), le déclenchement a lieu à
f > 2/3 de la bascule ; la sortie corrigée saute alors d'environ D/3 (≈ 9,3 cm pour D = 0,28 m) :
22,4 m/s à 240 i/s (retiré par `mark_missing`) contre 11,2 m/s à 120 i/s (conservé), donc un
nouvel écart R8 en aval. Piste retenue : traiter ces images comme manquantes (« plutôt manquant
que faux », dans l'esprit de R2) ; une bulle de moins de 100 ms est ensuite interpolée par T06 et
signalée (R1). Le test 1 doit fixer explicitement leur statut.

**Pistes à évaluer** : (a) prédiction cinématique (position + vitesse) ; (b) orientation du
vecteur L − R. Même banc d'essai pour chacune : bascule de 25 à 30 ms, croisement rapproché au
p90, vrai demi-tour de 360 à 495 ms.

**Mesures (2026-12-14, étudiant, validation, 3 tours f=1062..1668, visibilité ≥ 0,5)** :
- d⊥ (distance 3D L − R, 240 i/s), min sur les tours : pointes 0,173 m (@1392), talons 0,192,
  chevilles 0,193, genoux 0,217 ; p05 ≈ 0,23–0,25 m ; dans la bulle 309..324 : 0,028–0,032 m
  (genoux 0,093). H4 « moins de 10 cm » invalidée sur cette vidéo (voir `docs/hypotheses-metier.md`).
- Pointes, Savitzky-Golay ordre 3 : fenêtre 50 ms, v p90 5,61 / 5,69 m/s, a p90 203 / 190 m/s²
  (240 / 120 i/s) ; fenêtre 80 ms, v p90 4,87 / 4,63 m/s, a p90 130 / 117 m/s². Invariant en
  cadence ; la dérivée seconde garde du bruit à 50 ms.

**Banc d'essai (2026-12-14)** :
- EMA relue avec d⊥ mesuré : 28,6–34,3 ms < τ ≤ 41,7 ms (pointes, v = 8,3 m/s brut) : compatible
  mais marge étroite ; dépend de d⊥ et de la durée de bascule d'une autre vidéo. Reste écartée.
- (a) prédiction à vitesse constante, ΔT = 30 ms : erreur ½·a·ΔT² = 5,9 cm (a = 130) à 9,1 cm
  (a = 203) au croisement, cc/cd ≥ 1,9 ; demi-tour réel 0,5–0,9 cm. Pièges : la vitesse ne doit
  pas être estimée sur les images de la bascule (sinon elle prédit l'inversion) ; sensibilité aux
  sauts isolés (T05 avant `mark_missing`) et au redémarrage après un trou.
- (b) orientation de L − R : bascule 108–126 rad/s ; croisement au p90 43–48 rad/s avec d⊥
  mesuré (166 / 83 rad/s si d⊥ = 5 / 10 cm) ; demi-tour 6,3–8,7 rad/s. Singularité quand
  ‖L − R‖ → 0, justement au milieu de la bascule (3 cm, bruit ≈ 1 cm).
- Zone à mi-bascule (proposition de l'étudiant) : entrée quand cc/cd est dans une bande grise
  autour de 1 (ou ‖L − R‖ s'effondre), référence figée à l'entrée, sortie à la première image
  tranchée (A ou B). `fix_left_right_swaps` invalide lui-même le groupe sur ces images (forme à
  trancher : positions NaN ou visibilité 0) sans changer la signature `(pose, swapped)` ;
  `mark_missing` puis T06 (≤ 0,10 s) et R1 font le reste.

## Tests à écrire d'abord (spécification)

Audit des tests existants (`apps/api/tests/pipeline/test_cleaning.py`) :
- **Gardés tels quels (4)** : `recovers_block_inversion_and_stops_cleanly` (écart 0,50 m),
  `ignores_expired_reference_after_long_gap` (trou 0,20 s > 0,10 s),
  `unreliable_pair_neither_votes_nor_sets_reference`, `requires_both_sides_visible`.
- **Modifié pour ne pas dépendre de `config.py` (1)** : `averages_gain_over_valid_pairs_only`
  utilise un écart de 0,40 m (`±0,20 m`) avec `penalty_m=0.50` explicite (`0,80/1 > 0,50` passe,
  `0,80/4 = 0,20 <= 0,50` échouerait).
- **Transformé (1)** : `blocks_noisy_crossing_below_min_gain` devient
  `masks_collapsed_pair_without_swapping` (pieds à 3 cm < 0,16 m → groupe à `NaN`, `swapped`
  conserve l'état d'avant, aucun changement d'état après réouverture).
- **Enrichi (1)** : `ignores_nan_position_even_with_high_visibility` vérifie en plus que le repère
  isolé restant à l'image 1 (`n_valid == 0` entre `state(0)=False` et `state(2)=True`) est mis à `NaN` (R2).

Nouveaux tests paramétrés (`@pytest.mark.parametrize("fps", [120.0, 240.0])`, trajectoires en secondes) :
1. Bascule progressive de 30 ms d'un état A vers B avec perte de visibilité des genoux :
   échange aux deux cadences (maintien de A), images effondrées à `NaN`, `swapped` sans dip à `False`
   (tolérance ±1 image de 120 i/s sur les bornes).
2. Même bascule progressive de 30 ms en partant d'un état initial déjà inversé : maintien de l'état
   de départ aux deux cadences.
3. Images à `n_valid == 0` (40 ms, un seul pied visible) au milieu d'une plage inversée : `swapped`
   reste `True` et le pied visible reste corrigé.
4. Frontière exacte `max_ref_age_s` (`0,10 s`, 12 images à 120 i/s / 24 à 240 i/s) avec arrondi
   flottant (`0.11 - 0.01 = 0.10000000000000002`) : maintenu à `0,10 s` grâce à `INTERP_GAP_TOL_S`,
   réinitialisé à `False` un pas plus loin.
5. Garde-fous sans aucun échange aux deux cadences : croisement rapproché en 3D (`d⊥ = 0,18 m`),
   vrai demi-tour de 180° en 0,40 s, et trou d'un pied de 0,16 s pendant un appui sain (état initial `False`).

## Décisions

- 2026-12-12 — **Rôle de `fix_left_right_swaps` : continuité temporelle pure.** Il maintient
  l'état de départ, juste ou inversé, aux deux cadences. Aucune hypothèse droitier/gaucher dans
  T05.
- 2026-12-12 — **Périmètre de T05b** : invariance en cadence (référence temporelle plutôt que
  `t - 1`), tolérance flottante sur `max_ref_age_s`, comportement à `n_valid == 0`. On mesure
  ensuite l'effet sur la validation aux deux cadences.
- 2026-12-12 — **Ancrage absolu hors T05b.** Le seul indice absolu repéré (le pied qui se lève
  pendant les tours, H1/H2) n'existe qu'en T07a, en aval de T05 ; épaules, hanches et nez basculent
  avec les jambes sur 300..330 et ne suffisent pas. Si le rejeu montre qu'un miroir initial reste
  verrouillé jusqu'aux tours, fiche dédiée en aval de T07a, plutôt que de mélanger continuité
  cinématique et hypothèse droitier/gaucher dans T05.
- 2026-12-12 — **« Résultats à 240 i/s inchangés » n'est plus un critère d'acceptation** : si la
  sortie du miroir est détectée sans l'entrée, 240 i/s basculera lui aussi en mode inversé sur
  320..1230. L'effet est mesuré et consigné.
- 2026-12-14 — **Piste retenue (provisoire, conditions ci-dessous)** : masquage des images où
  ‖L − R‖ (moyenne des paires fiables du groupe) s'effondre, positions monde et image du groupe à
  NaN (visibilité 0), puis décision non causale sur les images nettes (Viterbi à 2 états, O(n)),
  pénalité fixe par changement d'état en mètres. Mesures de l'étudiant : saut net → net
  308 → 316 cc/cd = 0,402 aux deux cadences, 316 → 325 / 316 → 324 0,388 / 0,378.
  Profil ‖L − R‖ validation : net 0,376 (306..309), effondré 0,061..0,154 (310..315), palier
  miroir 0,199 / 0,247 (316..317), effondré 0,057..0,109 (318..320), net dès 0,174 (321).
  Plancher hors bulle : reference-01 0,220, validation p01 0,238, Hindelang min 0,116 (à
  expliquer). Conditions avant les tests rouges : seuil qui sépare 0,154 (effondré) de 0,116
  (Hindelang) ou explication de ce dernier ; état initial de chaque segment (symétrie de
  Viterbi) ; normalisation des coûts quand n_valid varie ; cohérence du retour à `False` après
  une coupure > `max_ref_age_s` avec la décision « continuité pure ».
- 2026-12-14 — **Spécification validée avant tests rouges** (mesures : 0 image masquée dans les
  tours des 3 vidéos jusqu'à 0,16 m ; Hindelang : deux bulles miroir avant T1 (573..584 avec min 0,116 m à f=573, puis 758..774 avec 0,153 m à f=774) ;
  plancher des tours 0,180 m, genoux seuls, Hindelang 1524..1528 ; décision identique aux deux
  cadences pour un seuil de 0,12 à 0,16 m) :
  - **Repérage à deux seuils (révisé après rejeu Hindelang et relecture)** : si `n_valid > 0` et
    moyenne de `‖L − R‖ < SWAP_COLLAPSE_DIST_M` (`0,16 m`), pose effondrée invalidée à `NaN`
    (`visibilities = 0.0`, R2) ; dans la bande grise `[0,16 ; 0,25 m[`, conservée valide comme
    observation mais exclue des ancres de décision (et invalidée à `NaN` si incohérente avec
    l'orientation du segment) ; au-delà de `SWAP_CLEAN_DIST_M` (`0,25 m`), ancre nette.
  - **Décision par segment** : segments découpés dès qu'une coupure sans observation valide non
    effondrée dépasse `max_ref_age_s + INTERP_GAP_TOL_S` (`1e-9` réutilisé de T06) ou que deux
    ancres nettes consécutives n'ont aucune paire fiable en commun (`n_pair == 0`, R2). Chaque segment
    démarre ancré sur les étiquettes brutes (`state = False`), puis bascule transition par
    transition (`state ^= should_swap`, équivalent exact à Viterbi sans terme unaire) dès que
    `(cd - cc) / n_valid > penalty_m` (`SWAP_PENALTY_M = 0,10 m`, `cost_ratio` retiré).
  - **Sens de `swapped` et images intermédiaires (`n_valid == 0` ou masquées)** : `swapped[t, g]`
    désigne l'état d'orientation courant du segment (`True` = inversé, `False` = direct), documenté
    dans la docstring. Entre deux images nettes `a` et `b` : si `state(a) == state(b)`, les images
    `n_valid == 0` conservent leurs points visibles corrigés selon `state(a)` ; si
    `state(a) != state(b)`, elles sont invalidées à `NaN` (R2). Les images masquées propagent
    `swapped` de l'image nette précédente (ou démarrent à `False` en tête de séquence).
  - **Limites connues consignées** :
    1. *Marge du seuil* : la moyenne `‖L − R‖` change d'échelle selon les paires visibles
       (genoux seuls 0,180 m contre 0,16 m, marge de 2 cm).
    2. *Bascule progressive en profondeur* : si MediaPipe inverse les jambes en profondeur sans
       que `‖L − R‖` descende sous 0,16 m, chaque pas reste sous `λ` et la bascule passe inaperçue
       (limite assumée de la continuité seule ; renvoie à la fiche d'ancrage absolu).
    3. *Effondrement long* : si l'athlète reste immobile pieds joints (`‖L − R‖ < 0,16 m`) plus de
       `max_ref_age_s` (ex. position de départ), les jambes sont mises à `NaN` (non interpolées
       par T06 car `> 0,10 s`) et le segment suivant repart des étiquettes brutes.
- 2026-12-12 — **Décision unique par groupe (Q3)** : les jambes forment un bloc anatomique
  solidaire ; on n'échange jamais les pieds sans les genoux.

## Critères d'acceptation (complément)

- **Rejeu Hindelang à `240` et `120 i/s` :** `lifted_label == 'right'` sur les 3 tours (non-régression vérifiée par `t09_rejeu.py`, les tests unitaires n'ayant pas accès aux vraies vidéos).

- **Calibrage analytique du seuil haut `SWAP_CLEAN_DIST_M = 0,25 m` et cas limite `> max_ref_age_s` :**
  - Sur un croisement symétrique de séparation minimale $d_\perp$ borné par $\|L - R\| = T$, $c_d(a,b) = 2\sqrt{T^2 - d_\perp^2}$ et $c_c(a,b) = 2\,d_\perp$ (indépendant de la vitesse de croisement). La condition $\text{gain}(d_\perp, T) < \lambda$ ($\lambda = 0,10\text{ m}$) donne $d_{\perp,\min}(0,25) = 0,150\text{ m}$ et, pour le plancher mesuré dans les tours ($d_\perp = 0,173\text{ m}$), $T_{\max} = 0,282\text{ m}$. Avec les images à mi-bascule non effondrées de Hindelang ($0,215$ et $0,221\text{ m}$), la fenêtre admissible est $T \in \,]0,221\,;\,0,282[\text{ m}$, centrée en $0,2515\text{ m}$ ($T = 0,25\text{ m}$).
  - *Limite liée à H4* : un vrai croisement assez serré pour descendre sous $d_\perp < 0,150\text{ m}$ (donc sous `collapse_dist_m = 0,16 m`) serait sauté quelle que soit la variante. Cette borne dépend de la réfutation empirique de H4 dans les tours ($d_\perp \ge 0,173\text{ m}$ sur les 3 vidéos).
  - *Cas limite `t[b] - t[a] > max_ref_age_s` across a grey band* : une bande grise continue sans occlusion ni effondrement ne rompt pas le segment (l'état `swapped` courant est maintenu sans comparaison géométrique au-delà de `max_ref_age_s`) ; seule une coupure par occlusion (`n_valid == 0`) ou effondrement (`< collapse_dist_m`) dépassant `max_ref_age_s` ouvre un nouveau segment (`state = False`).
  - *Argument pour rouvrir la fiche d'ancrage absolu (H1/H2) juste après T05b* : le rejeu Hindelang montre qu'un suivi relatif seul peut rester inversé pendant les 3 tours (`lifted_label` basculant de `'right'` à `'left'`, $96,8\,\%$ vs $3,2\,\%$) sans modifier les bornes ni les durées d'appui (`T_k`, `t_simple`, `t_double`). Un contrôle post-T07a/T07c sous H1/H2 est donc nécessaire en aval plutôt que laissé en réserve.

## Bilan d'implémentation et rejeu (2026-12-15)

- **Code (`config.py`, `cleaning.py`, `test_cleaning.py`) :** ajout de `SWAP_CLEAN_DIST_M = 0.25` (avec `SWAP_COLLAPSE_DIST_M = 0.16`), filtrage à deux seuils dans `fix_left_right_swaps` (ancres nettes `>= clean_dist_m`, bandes grises `[collapse_dist_m, clean_dist_m[` conservées valides mais sautées comme bornes d'ancrage, maintien de l'état courant sur une bande grise continue `> max_ref_age_s`), et 35 tests unitaires dans `test_cleaning.py`.
- **`make check` :** `ruff check` (0 erreur), `mypy` (21 fichiers OK), `pytest` (`236 passed, 5 xfailed`), front `lint` / `typecheck` / `vitest` (`2 passed`).
- **Rejeu des 3 vidéos à `240` et `120 i/s` :**
  - **`validation` :** `plages swapped = []` aux deux cadences (`316` à `0,199 m` et `317` à `0,247 m` restent sous `0,25 m`, donc toute la bulle `310..320` est sautée d'un pas de `<= 309` à `>= 322` ; palier miroir `310..320` masqué à `NaN` aux deux cadences, tour 1 retrouvé à `585..628` à `120 i/s` vs `1170..1255` à `240 i/s`, `lifted_label == 'right'` et `R3 = F/F/F` sur les 3 tours aux deux cadences).
  - **`hindelang` :** deux bulles miroir détectées à l'identique (`574..585` et `760..775` à `240 i/s` ; `574..584` et `760..774` en 240eq à `120 i/s`), `lifted_label == 'right'` sur les 3 tours aux deux cadences.
  - **`reference-01` :** `plages swapped = []`, `lifted_label == 'right'` sur les 3 tours et métriques T09 inchangées aux deux cadences.

## Décisions complémentaires après relecture `code-reviewer` (2026-12-15)

- **Cohérence des images grises `[collapse_dist_m, clean_dist_m[` (R2, R8) :** une image grise hérite de l'état `swapped` du segment uniquement si ses positions corrigées sont cohérentes avec l'ancre nette voisine (gain croisé `<= penalty_m`). Si le gain croisé par paire dépasse `penalty_m` (cas du palier miroir `316..317` sur la validation, à `0,199` et `0,247 m` avec un gain de `+0,336` à `+0,422 m` face à `309` et `322`), le groupe est invalidé à `NaN` (`visibilities = 0.0`, R2) plutôt que de laisser passer des étiquettes miroir brutes.
- **Bande grise continue au-delà de `max_ref_age_s` (`> 0,10 s`) :** tant que les jambes restent observées et non effondrées (`>= collapse_dist_m`) sans trou d'observation `> max_ref_age_s + INTERP_GAP_TOL_S`, on **compare quand même** les deux ancres nettes encadrantes (le calcul $c_d(a,b) = 2\sqrt{T^2 - d_\perp^2}$ et $c_c(a,b) = 2\,d_\perp$ étant indépendant de la vitesse). *Limite connue :* un vrai demi-tour de 180° effectué entièrement pieds serrés dans `[0,16 ; 0,25 m[` pendant plus de `0,10 s` pourrait déclencher un faux échange.
- **Ancres nettes sans paire fiable en commun (`n_pair == 0`) :** coupure de segment (`state = False`, R2), afin de ne jamais propager un échange non vérifiable entre des articulations disjointes.

- **Portée du rejeu face au gel T09 :** le rejeu des 3 vidéos aux deux cadences suffit pour clôturer T05b sans refaire tout T09 : les seuils de détection d'événements (`SUPPORT_*`, `LOW_POINT_*`, `TURN_*`) restent intacts, et `SWAP_CLEAN_DIST_M = 0,25 m` est borné analytiquement par $\text{gain}(d_\perp, T) < \lambda$ ($T \in \,]0,221\,;\,0,282[\text{ m}$) plutôt que réglé sur les scores d'appuis. *Limite assumée :* `validation` et `hindelang` ayant servi à diagnostiquer les bulles miroir, ce rejeu vaut comme non-régression (seule `reference-01` est témoin) et ne remplace pas un test hors-échantillon sur une vidéo vierge.
