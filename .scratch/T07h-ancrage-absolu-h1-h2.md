# T07h — Contrôle d'ancrage absolu H1/H2 en aval de `detect_turns`
- Statut : **spécification (à ouvrir après T07d)**.
- Rôle : signaler (drapeau R1 / faible confiance) une incohérence globale entre `lifted_label`
  des tours détectés et la latéralité du lanceur (H1 : jambe d'appui gauche vs jambe levée
  droite chez un droitier ; H2 : sens de rotation selon la latéralité).
- Déclencheur : en aval de `detect_turns` (après refonte T07d), sans modifier les bornes
  ni les durées calculées.
- Cas de test prévus : tour avec `lifted_label` inversé par rapport à la latéralité configurée,
  et cas nominal `['right', 'right', 'right']` sans faux déclenchement.
