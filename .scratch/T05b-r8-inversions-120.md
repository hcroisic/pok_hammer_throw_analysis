# T05b — R8 sur la correction des inversions gauche/droite (120 vs 240 i/s)
- Mode : APPRENDRE (code dans `apps/api/src/hammer/pipeline/cleaning.py`, écrit par l'étudiant ;
  l'agent explique, questionne et relit — skill `tuteur`). D'abord un test qui échoue, puis le
  correctif (AGENTS.md).
- Départ : diagnostic de T07e partie A (2026-12-11) : sur la validation, la phase d'appui du
  tour 1 est perdue à 120 i/s parce que `fix_left_right_swaps` ne se comporte pas comme à 240 i/s,
  pas à cause de T07a.
- Action : rendre la décision d'échange invariante en cadence (R8) : un même mouvement, décrit en
  secondes, doit donner les mêmes échanges à 120 et à 240 i/s (à une image de la cadence la plus
  basse près).
- Résultat attendu :
  - test synthétique paramétré par la cadence (`@pytest.mark.parametrize("fps", [120.0, 240.0])`),
    rouge à 120 i/s avant le correctif ;
  - rejeu `--decimate 2` de la validation : plus de bascule en mode inversé autour de 602..620 ;
    tour 1 complet avec sa pose (≈ 626, à ± 1 image) ; drapeaux R3 de T07e retrouvés
    (validation à 120 i/s : F/F/F sur les trois tours) ;
  - résultats à 240 i/s inchangés (tableaux de T09) ; Tokyo 85–135 toujours corrigé (T05).
- Vérification : `make test-one F=apps/api/tests/pipeline/test_cleaning.py`, `make check`, rejeu
  des trois vidéos à 240 et 120 i/s (`scripts/t09_rejeu.py rejeu … [--decimate 2]`), relecture
  `code-reviewer`.
- Hors périmètre : le seuil de trou de T06 (0,10 s) et son déplacement d'une image à 120 i/s
  (jugé acceptable, voir T07e) ; T07a.
- Ordre : après T07e partie B, avant la clôture de T07e partie A (dont A1 suppose une entrée
  propre).

## Faits mesurés (validation, tour 1)

| Cadence | Échanges T05 | Trous après T06 | Effet sur T07a |
|---|---|---|---|
| 240 i/s | aucun | RF manquant 1192..1243 (0,2208 s) | fusion (talon 0,168..0,897), phase (1170, 1255) |
| 120 i/s | inversion sur une grande plage, retour bref à « non inversé » sur 616..620 | trou transféré sur LF 602..615 (0,125 s) ; trou court RH/RF 616..620 (0,05 s, interpolé) | `ground_contact=True` bloque la fusion ; fragment (622, 625) à 0,256 < 0,30 éliminé → (585, None) |

## Questions de diagnostic

1. Dans `fix_left_right_swaps`, quelles grandeurs sont comparées à un seuil : un coût, un gain,
   un âge de la référence ? Pour chacune : est-elle exprimée **en images**, **en secondes** ou
   **en mètres entre deux images successives** ?
2. Entre deux images successives, un pied qui bouge à vitesse v parcourt v·dt. Que devient ce
   déplacement à 120 i/s par rapport à 240 i/s ? Quels termes de la décision en dépendent
   (`SWAP_COST_RATIO`, `SWAP_MIN_GAIN_M`) ?
3. Pendant un trou de pied (RF manquant), sur quelles paires la décision repose-t-elle ? Est-ce
   que « gain moyen par paire valide » change de sens quand il ne reste qu'un point d'un pied ?
4. `SWAP_MAX_REF_AGE_S` est en secondes : la référence vieillit-elle pareil aux deux cadences ?
   Que se passe-t-il quand la référence est trop vieille, juste au milieu d'un trou ?
5. Pourquoi la bascule revient-elle à « non inversé » seulement sur 616..620 ? Qu'est-ce qui
   change à ce moment dans les points disponibles ?

## Tests à écrire d'abord (spécification)

- Trajectoire synthétique des jambes décrite en secondes, échantillonnée à 120 puis 240 i/s ;
  un pied qui manque ~ 0,12 à 0,22 s pendant qu'il bouge (cas de la validation).
- Attendu : aucun échange aux deux cadences (ou le même, en secondes, si le scénario contient une
  vraie inversion).
- Garde-fou : une vraie inversion (cas Tokyo) reste corrigée aux deux cadences.

## Décisions

- (à remplir pendant la tâche)
