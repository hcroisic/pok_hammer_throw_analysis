# T05 — Correction des inversions gauche/droite (S1)
- Mode : APPRENDRE (code dans `apps/api/src/hammer/pipeline/`, écrit par l'étudiant ; l'agent
  explique, questionne et relit — skill `tuteur`)
- Départ : T04 fournit `PoseSequence` (positions monde (N, 33, 3) m, visibilités, temps R8) et
  `mark_missing` (visibilité < 0,5, sauts > 20 m/s). Le spike T03 montre des pieds inversés entre
  les images 85 et 135 de `tokyo2020-qualif.mp4`, avec une visibilité d'environ 0,95 : aucune des
  deux règles de T04 ne les détecte (vérifié sur la vidéo, 2026-12-05).
- Action : étape 3 du pipeline, dernière phrase (cadrage, section 5) : « si échanger les côtés
  gauche et droit rapproche nettement la pose de la précédente, on les échange ». S1 est passée en
  Must après le spike : sans elle, l'app suit le mauvais pied.
- Résultat attendu : sur une trajectoire synthétique dont les côtés sont échangés pendant un bloc
  d'images, la fonction rétablit les bons côtés ; une pose sans inversion reste inchangée.
- Vérification : `make test-one F=apps/api/tests/pipeline/test_cleaning.py` (ou un fichier dédié)
  sur données synthétiques ; `make check` vert ; contrôle visuel sur Tokyo (images 85 à 135).
- Hors périmètre : interpolation (T06), lissage, repérage des appuis (T07).
- Questions à trancher pendant la tâche :
  - Pourquoi la règle des 20 m/s ne voit-elle pas l'inversion ? Quelle grandeur l'échange modifie-t-il ?
  - Échanger tous les couples G/D d'un coup, ou membre par membre (bras, jambes) ?
  - Que veut dire « nettement » : quel critère, quel seuil, et comment le justifier ?
  - Comparer à l'image précédente ou au dernier point fiable ? Avant ou après `mark_missing` ?
  - Coordonnées monde (centrées sur les hanches) ou coordonnées image ?
- Décisions :
  - Pourquoi T04 ne suffit pas : à 25 i/s, un échange des pieds écartés de 0,50 m fait 12,5 m/s
    (< 20) ; à 240 i/s il fait 120 m/s, détecté, mais l'inversion dure : `mark_missing` rejette
    ~25 ms (6 images) puis accepte le mauvais pied comme nouvelle référence. Pieds croisés
    (≤ 8 cm) : sous 20 m/s même à 240 i/s.
  - Critère : pour une paire symétrique (G, D), comparer le coût direct
    ‖G_t − G_t−1‖ + ‖D_t − D_t−1‖ au coût croisé ‖D_t − G_t−1‖ + ‖G_t − D_t−1‖ ; inversion
    si le coût croisé est nettement plus petit. Géométrique, sans division par Δt.
  - « Nettement » = rapport `C_croisé < k × C_direct` (s'adapte à la cadence : sans inversion,
    C_croisé / C_direct ≈ 25 à 240 i/s mais ≈ 2,5 à 25 i/s) + plancher en mètres
    `C_direct − C_croisé > ε` (pas d'échange sur du bruit quand les pieds se croisent, écart
    ~5 cm). k et ε dans `pipeline/config.py`, à valider en T09. Marge fine à 25 i/s : une vraie
    inversion y donne un rapport ≈ 0,4, proche de k = 0,5.
  - Comparer l'image brute t à l'image t − 1 **déjà corrigée** : comparer brut à brut ne
    corrigerait que la première image d'une inversion qui dure (85), pas 86 à 135. Avec la
    version corrigée, l'échange se répète tant que MediaPipe est inversé et s'arrête seul au
    retour à l'endroit (136).
  - Revers : un faux échange (bruit au croisement des pieds) se verrouille jusqu'à la fin du
    lancer. D'où un ε conservateur (mieux vaut détecter une vraie inversion 1-2 images plus tard)
    et un masque des images échangées en sortie : une inversion qui court jusqu'à la dernière
    image, ou un taux d'échange anormal, est un signal d'alerte.
  - Ordre : correction des inversions **avant** `mark_missing` (sinon, à 240 i/s, l'inversion
    fait 120 m/s, l'image 85 et ~5 suivantes deviennent NaN et la correction n'a plus rien à
    comparer). La correction applique quand même la règle 1 : coûts calculés seulement si les
    deux points de la paire sont fiables (visibilité ≥ 0,5, finis) ; un point non fiable ne
    déclenche pas d'échange et ne devient pas la référence.
  - Un échange porte sur les trois tableaux indexés par articulation : positions monde, positions
    image et visibilités (sinon le squelette S2 reste inversé et `mark_missing` applique à chaque
    pied la visibilité de l'autre).
  - Décision par groupe anatomique (coûts sommés sur les paires fiables du groupe, échange du
    groupe d'un bloc) : un pied reste d'un seul tenant, et la somme moyenne le bruit. Groupe
    minimal pour S1 : jambe/pied (genoux 25/26, chevilles 27/28, talons 29/30, pointes 31/32),
    observé inversé au spike et support du KPI principal. Fonction générique (liste de groupes)
    pour ajouter les bras plus tard.
  - Signature : `fix_left_right_swaps(pose: PoseSequence, *, groups=DEFAULT_SWAP_GROUPS,
    cost_ratio=SWAP_COST_RATIO, min_gain_m=SWAP_MIN_GAIN_M, min_visibility=MIN_VISIBILITY,
    max_ref_age_s=SWAP_MAX_REF_AGE_S)
    -> tuple[PoseSequence, NDArray[np.bool_]]` dans `pipeline/cleaning.py` (prévu par
    `apps/api/AGENTS.md` : « occlusions, inversions »). Nouvelle `PoseSequence`, entrée non mutée ;
    masque `swapped` de forme (N, nombre de groupes).
  - Plancher exprimé en **gain moyen par paire valide** ((C_direct − C_croisé) / n_paires_valides
    > min_gain_m) : même sens physique quand un talon masqué réduit le groupe à 3 paires.
  - Constantes dans `config.py` : `SWAP_COST_RATIO = 0.5`, `SWAP_MIN_GAIN_M = 0.05`,
    `LEG_LANDMARK_PAIRS` ((25, 26), (27, 28), (29, 30), (31, 32)), `DEFAULT_SWAP_GROUPS`.
  - Test vérifié par mutation : critère forcé à False → échec sur le masque ; échange des
    visibilités retiré → échec sur `corrected.visibilities` (0,95/0,85 inversées sur 4..7).
  - Âge des références : une paire dont la référence date de plus de `SWAP_MAX_REF_AGE_S`
    (config.py, ~0,1-0,2 s, à valider en T09) ne vote pas ; sa référence repart de la position
    fiable courante. Sinon, une référence vieille de 1 s (deux tours, > 1 m parcouru) ajoute ~2 m
    aux deux coûts : elle noie une vraie inversion ou déclenche un faux échange, qui se verrouille.
  - **Constat sur vraie vidéo (2026-12-06)** : `fix_left_right_swaps` avant `mark_missing`
    → 0 échange sur Tokyo et sur Hindelang. Sur Tokyo, aucun saut aux images 84→85 (cheville G
    0,566 → 0,566 en x image, +2 cm en monde) : l'« inversion » du spike n'est pas un échange
    brutal mais un **miroir face/dos de tout le squelette** (hanches comprises : hanche « G » à
    droite de la hanche « D » alors que l'athlète est de dos), installé en continu. La fonction a
    raison de ne rien faire ; elle ne peut pas corriger ce cas, qui relève de la limite
    « cohérence interne ≠ étiquetage absolu ». La piste « pied du même côté que sa hanche »
    échoue aussi ici (hanches inversées avec les pieds). Il faut un repère absolu.
  - Repères absolus examinés :
    - sens de rotation (plan x–z) : écarté, la profondeur z subit la même ambiguïté face/dos
      (on ne corrige pas un biais avec la sortie du modèle biaisé) ;
    - visage : écarté **par les données** : sur Tokyo, visibilité du nez, des yeux et des oreilles
      = 1,00 de dos (images 85-135), 0 % sous 0,5 : MediaPipe invente le visage ;
    - **rôle des pieds (retenu)** : chez un droitier, le pied gauche pivote au sol pendant tout le
      tour, le pied droit se lève et se repose à chaque tour. Repose sur le mouvement vertical,
      que le miroir face/dos n'affecte pas. Réalisé avec le repérage des appuis (T07), pas dans un
      T05b qui ferait déborder le budget de S1 et menacerait la validation (T09).
  - T05 clôturé : `fix_left_right_swaps` gardé (juste, testé, protège des échanges brutaux,
    aucun observé sur nos deux vidéos).
  - Limite à citer à l'exposé : la continuité ne garantit que la cohérence d'une image à l'autre,
    pas l'étiquetage absolu. Une vidéo qui démarre inversée reste inversée de bout en bout (et
    l'image 30, où MediaPipe se remet à l'endroit, est « corrigée » à tort). Pistes hors T05 :
    repère anatomique (pied du même côté que sa hanche, orientation du bassin) ou métier
    (droitier qui tourne dans le sens trigonométrique vu de dessus, caméra d'un côté connu).
