# T07h — Contrôle d'ancrage absolu H1/H2 en aval de `detect_turns`
- Statut : **terminé** (2026-12-15, mode PRODUIRE à la demande de l'étudiant) pour H1 ;
  H2 mesuré, sans drapeau (voir Décisions).
- Rôle : signaler (drapeau R1 / faible confiance) une incohérence globale entre `lifted_label`
  des tours détectés et la latéralité du lanceur (H1 : jambe d'appui gauche vs jambe levée
  droite chez un droitier ; H2 : sens de rotation selon la latéralité).
- Déclencheur : en aval de `detect_turns` (après refonte T07d), sans modifier les bornes
  ni les durées calculées.
- Cas de test prévus : tour avec `lifted_label` inversé par rapport à la latéralité configurée,
  et cas nominal `['right', 'right', 'right']` sans faux déclenchement.

## Décisions (2026-12-15)

- **Fonction** : `check_handedness_anchoring(turns, handedness) -> HandednessCheck` dans
  `events.py`, en aval de `detect_turns`, en lecture seule (aucune borne, durée ni tour modifié).
  - Pied levé attendu : `right` pour un droitier, `left` pour un gaucher (H1, H2).
  - `mismatched_turns` : `turn_index` des tours dont `support_phase.lifted_label` contredit H1.
    Les tours vides (appui raté, T07d) ne comptent ni pour ni contre.
  - `global_inversion` : strictement plus de la moitié des tours avec appui en désaccord
    (`ANCHORING_MAX_MISMATCH_RATIO = 0,5`, `config.py`) → échange miroir gauche/droite global
    laissé par T05 ; toute l'analyse passe en confiance `low` (T07g).
  - Un tour en désaccord est « faible confiance » dans `summary.json` (`flags.anchoringMismatch`).
- **Pourquoi en aval et pas dans T07a** : `lifted_label` est voté par comportement (pied le plus
  haut) ; le corriger d'office masquerait une vraie inversion de T05. On signale, on ne corrige
  pas.
- **H2 (sens de rotation) : mesuré, pas de drapeau.** Signe de l'angle atan2(z, x) de Pₘ autour
  du milieu des épaules (coordonnées monde) pendant les tours : **croissant** sur les 3 vidéos et
  aux deux cadences (+892° à +895° sur Luminy et reference-01, +160° sur Hindelang, peu lisible).
  Cohérent, mais la chiralité du repère monde de MediaPipe n'est pas vérifiée et nos 3 lanceurs
  sont droitiers : impossible de savoir si « croissant » veut dire antihoraire vu de dessus. Le
  drapeau H2 attend un lancer de gaucher ou une rotation de sens connu filmée.
- **Tests** (`test_events.py`, `test_t07h_*`, écrits d'abord, rouges à l'import) : nominal
  `right ×3`, un tour inversé, tous inversés, moitié inversée (seuil strict), gaucher, tours
  vides, liste vide, absence de modification des tours.
- **Rejeu** : `right, right, right` sur les 3 vidéos à 240 et 120 i/s, aucun drapeau.
