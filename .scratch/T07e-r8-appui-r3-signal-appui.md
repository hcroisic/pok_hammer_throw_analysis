# T07e — R8 sur les phases d'appui à 120 i/s ; R3 sur le signal d'appui
- Mode : APPRENDRE (code dans `apps/api/src/hammer/pipeline/events.py`, écrit par l'étudiant ;
  l'agent explique, questionne et relit — skill `tuteur`). Pour chaque partie : d'abord un test
  qui échoue, puis le correctif (AGENTS.md).
- Départ : `ec5e6f8` (T07a–T07c), constats de T09 (`.scratch/T09-validation-seuils.md`, sections
  « R8 à 120 i/s » et « Décisions »).
- Action :
  - **A (R8)** : une même phase d'appui doit être détectée entière à 120 comme à 240 i/s ;
  - **B (R3)** : `support_low_confidence` doit tenir compte des intervalles illisibles du signal
    d'appui.
- Résultat attendu :
  - A : rejeu `--decimate 2` de la validation, tour 1 avec sa pose (≈ 626, à ± 1 image) ; 1er appui
    de Hindelang en une seule phase ; résultats à 240 i/s inchangés (tableaux de T09) ;
  - B : règle écrite ici, puis testée ; valeurs attendues sur les trois vidéos recopiées ici avant
    le code.
- Vérification : `make test-one F=apps/api/tests/pipeline/test_events.py`, `make check`, rejeu des
  trois vidéos à 240 et 120 i/s (`scripts/t09_rejeu.py rejeu … [--decimate 2]`), relecture
  `code-reviewer`.
- Hors périmètre : la décision « est-ce un tour ? » (T07d) ; le retard des levers sur Luminy
  (attend H7) ; les seuils de T07a (gelés par T09).
- Ordre : **avant T07d**. B touche `detect_turns`, que T07d réécrit : le test de B protégera la
  refonte. Indice pour T07d : séparer la décision « quelles phases sont des tours » du calcul des
  métriques et des drapeaux, pour que le code de B survive.

## A — Phase d'appui scindée ou tronquée à 120 i/s (R8)

### Faits (T09, corrigés le 2026-12-11)

| Vidéo | Cadence | Zone illisible du signal d'appui | Phases détectées | Manuel |
|---|---|---|---|---|
| validation | 240 i/s | `(1191, 1244)` | `(1170, 1255)` | lever 1165, pose 1251–1253 |
| validation | 120 i/s | `(601, 616)` | `(585, None)`, puis rien jusqu'au lever suivant | pose ≈ 626 |
| Hindelang | 240 i/s | aucune dans le 1er appui | `(1479, 1554)` | lever 1482, pose 1555–1556 |
| Hindelang | 120 i/s | `(757, 770)` | `(739, None)` + `(None, 777)` | pose ≈ 778 |

- Les zones sont en convention T06 : bornes = dernière image fiable avant, première après.
- La zone de la validation tombe **au milieu** de l'appui aux deux cadences et se termine
  ~ 11 images avant la pose (≈ 45 ms à 240 i/s, ≈ 92 ms à 120 i/s).
- À 240 i/s, la phase traverse la zone ; à 120 i/s, elle s'arrête dessus. Sur la validation,
  aucune phase ne reprend après la zone ; sur Hindelang, une phase `(None, 777)` reprend.
- Attention : la liste « zones illisibles » imprimée par le rejeu réunit les zones du signal
  d'appui et celles des poignets. `(1176, 1252)` et `(588, 626)` sont des zones des **poignets** :
  elles ne touchent pas T07a.

### Ton hypothèse, à revoir

Tu as relevé que le plancher de 5 images de `_savgol_window_len` (`max(5, …)` ; il n'y a pas de
constante `_SAVGOL_MIN_LEN` dans le code committé) vaut 20,8 ms à 240 i/s et 41,7 ms à 120 i/s.
C'est juste, et c'est bien un écart à R8. Mais l'explication « il consomme les images valides
juste après la zone » reposait sur la zone des poignets. Avec la vraie zone, il reste ~ 92 ms
d'images valides entre la fin de la zone et la pose à 120 i/s : plus que la fenêtre.

Questions pour remonter à la cause :
1. Qu'est-ce qui, dans T07a, **termine** une phase quand une zone illisible apparaît en plein
   appui ? Pourquoi la même zone ne termine-t-elle pas la phase à 240 i/s ? Compare la longueur
   de la zone en secondes aux deux cadences, et les longueurs (en images ou en secondes) que le
   code compare à cette zone.
2. Sur la validation à 120 i/s, la partie après la zone dure ~ 11 images (≈ 92 ms) jusqu'à la
   pose. Quelle durée minimale une phase doit-elle avoir pour être gardée
   (`SUPPORT_MIN_DURATION_S`) ? Que deviendrait-elle si elle commençait sans lever ?
3. Pourquoi Hindelang garde-t-il `(None, 777)`, et pas la validation ?
4. D'où vient le plancher de 5 images ? Combien de points faut-il au minimum dans une fenêtre
   de Savitzky-Golay d'ordre 3, et pourquoi la fenêtre doit-elle avoir une longueur impaire ?
   À 120 i/s, 0,03 s fait 3,6 images : que faut-il céder, et que deviennent 60 et 30 i/s (R9 :
   « imprécis » sous 120 i/s) ?

### Tests à écrire d'abord (spécification)

Durées réelles des zones (convention T06) : validation 221 ms à 240 i/s et 125 ms à 120 i/s ;
Hindelang 108 ms à 120 i/s. Toutes dépassent `SUPPORT_MIN_DURATION_S` (0,10 s), et la phase de
la validation traverse pourtant entière la zone de 221 ms à 240 i/s.

- **A1** (cas de la validation) : trajectoire synthétique du pied droit, une phase d'appui
  simple de ~ 0,35 s ; zone illisible de ~ 0,12 à 0,22 s au milieu, qui se termine ~ 90 ms avant
  la pose ; échantillonnée à 240 puis à 120 i/s sur **la même chronologie en secondes**.
  Attendu : une seule phase, avec lever et pose, aux deux cadences ; instants égaux à une image
  (de la cadence la plus basse) près.
- **A2** (cas de Hindelang) : zone de ~ 0,11 s au milieu de l'appui, plus près de la pose ; même
  attendu.
- **A3** (garde-fou) : le pied **reposé** pendant une zone illisible doit rester une vraie fin de
  phase. La durée de la zone ne suffit pas à distinguer les deux cas (voir les durées
  ci-dessus). Question : qu'est-ce que le signal montre **de part et d'autre** de la zone, dans
  un cas et dans l'autre ? Écrire A3 une fois ce critère trouvé.
- Paramétrer les tests par la cadence (`@pytest.mark.parametrize("fps", [120.0, 240.0])`) et
  exprimer toutes les durées en secondes (R8).

## B — R3 sur le signal d'appui

### Ta proposition

> Si plus de 20 % du cycle d'appui tombe dans un intervalle illisible du signal d'appui, lever
> `support_low_confidence`, car `both_feet_tracked` seul ne détecte pas la perte d'un repère
> nécessaire au calcul de l'élévation relative.

### Ce que donnerait cette règle sur les vraies vidéos

Part de l'appui simple (images strictement intérieures entre lever et pose) en zone illisible du
signal d'appui :

| Vidéo | 240 i/s | 120 i/s |
|---|---|---|
| validation | 62 / 48 / 39 % | — / 48 / 39 % |
| `reference-01` | 40 / 38 / 61 % | 40 / 38 / 43 % |
| Hindelang | 0 / 0 / 0 % | 32 / 0 / 0 % |

Avec un seuil de 20 % sur l'intérieur de l'appui simple, **les six tours de Luminy passeraient
en « faible confiance »**, alors que T09 date leurs poses à ± 2 images.

### Questions à trancher avant le test

1. **Sur quelles images t_simple est-il « calculé » au sens de R3 ?** t_simple est la différence
   de deux instants. Quelles images servent réellement à le produire ?
2. **Quelle fenêtre ?** « Cycle d'appui » : l'appui simple [lever, pose], tout le cycle [lever,
   lever suivant], ou un voisinage de chaque événement ? Un seul drapeau couvre t_simple et
   t_double : la fenêtre doit convenir aux deux.
3. **Δ_k** (pose → point bas) : une zone illisible du signal d'appui juste avant la pose doit-elle
   aussi lever `delta_low_confidence` ?
4. **Compte** : en images (strictement intérieures, convention T06) ou en secondes (R8) ? Les deux
   coïncident-ils à 120 et 240 i/s ?
5. **Seuil** : R3 dit « moins de 80 % d'images fiables ». Exactement 20 % illisibles : faible
   confiance ou non ?

### Tests à écrire une fois les questions tranchées

- **B1** : zone qui couvre une grande part de la fenêtre retenue → drapeau levé.
- **B2** : zone hors de la fenêtre → drapeau baissé.
- **B3** : deux zones qui, cumulées, dépassent le seuil, chacune restant en dessous → drapeau levé.
- **B4** : exactement au seuil → valeur décidée à la question 5.
- **B5** : mêmes résultats à 120 et 240 i/s (même chronologie en secondes).
- Recopier ici, avant le code, les drapeaux attendus sur les trois vidéos (tableau ci-dessus
  rejoué avec la règle retenue) ; le rejeu final doit les retrouver.

## Décisions

- (à remplir pendant la tâche)
