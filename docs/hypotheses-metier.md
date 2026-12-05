# Hypothèses métier

Ce que le code et les fiches supposent du lancer de marteau, et qui doit être confirmé par
l'entraîneuse ou une source publiée. Ni l'étudiant ni l'agent ne sont experts : une hypothèse
non validée n'est jamais présentée comme un fait. Mise à jour à chaque ticket (skill
`hypotheses-metier`). Les réponses de l'entraîneuse vont aussi dans `docs/cadrage.md`, section 12.

Statuts : **à valider** · **validée** (source citée) · **invalidée** (ce qui a changé) ·
**publiée** (source écrite, à faire confirmer pour notre athlète).

| # | Hypothèse | Utilisée dans | Source | Statut | Question à poser à l'entraîneuse |
| --- | --- | --- | --- | --- | --- |
| H1 | Chez un droitier, le pied gauche pivote au sol pendant tout le tour ; le pied droit se lève (appui simple) et se repose (double appui) à chaque tour | T05 (identifier le pied droit malgré le miroir face/dos), T07 (KPI principal) | Supposé (T05) | **à valider, critique** | « Pendant les tours, le pied gauche reste-t-il toujours en contact avec le sol (talon puis plante), et seul le droit décolle ? Y a-t-il des athlètes ou des phases (entrée, dernier tour) où ce n'est pas vrai ? » |
| H2 | Lanceur droitier, rotation vers la gauche (antihoraire vu de dessus) ; le sens est un paramètre | Cadrage section 1 ; pistes de T05 | Cadrage (hypothèse de travail) | à valider | « Vos athlètes sont-ils tous droitiers ? Un gaucher tourne-t-il simplement dans l'autre sens, avec les rôles des pieds inversés ? » |
| H3 | Aucune articulation ne dépasse 20 m/s par rapport au bassin | T04 (`MAX_LANDMARK_SPEED_MPS`) | Cadrage section 5 (ordre de grandeur) | publiée en partie : boule ≈ 27,9 m/s au lâcher chez les hommes (Brian Mac) ; vitesse des mains non sourcée | « Avez-vous un ordre de grandeur de la vitesse des mains en fin de dernier tour ? » (sinon : à mesurer en T09) |
| H4 | Pendant un tour, les pieds sont écartés d'environ 50 cm, et se rapprochent à moins de 10 cm au croisement | T05 (dimensionnement de `SWAP_MIN_GAIN_M` et des tests) | Supposé | à valider | « Quel écart typique entre les pieds en double appui ? Les pieds se croisent-ils ou se frôlent-ils pendant l'appui simple ? » |
| H5 | Mains, câble et boule restent alignés : le point bas des mains est le point bas du marteau | Cadrage 6.6, T07 (découpage en tours, avance du pied droit) | Cadrage | à valider | « Le point bas des mains coïncide-t-il avec le point bas de la boule, ou y a-t-il un décalage (la boule en retard sur les mains) ? De combien de ms ? » |
| H6 | Un cycle est un moulinet si la ligne des hanches tourne de moins de 180°, un tour sinon | Cadrage 6.6, T07 | Cadrage | à valider + **risque technique** : la rotation des hanches subit le miroir face/dos de MediaPipe (T05) | « Comment distinguez-vous à l'œil le dernier moulinet du premier tour ? Sur quel repère (pieds, hanches) ? » |
| H7 | Pied droit « posé » = premier contact avec le sol après l'appui simple ; « levé » = dernier contact | T07 (instants t_PD, appuis) | Cadrage 6.1-6.2 | à valider | « Pour vous, le pied droit est posé au premier contact (pointe ? plante ?) ou quand il porte le poids ? » |
| H8 | Le 4e tour dure environ 0,49 à 0,65 s chez des lanceuses à ~62 m | T07, T09 (vraisemblance des durées) | Frontiers 2024 | publiée | « Ces durées correspondent-elles au niveau de vos athlètes ? » |

## Questions en attente pour le prochain échange

Regroupées pour le tournage (tâche 2), avec les points ouverts de la section 12 du cadrage :

1. H1 (critique pour le KPI principal), puis H5 et H7, qui fixent la définition même des instants mesurés.
2. H2, H4, H6.
3. Toujours en suspens : disponibilité pour tester l'app à la fin, consentement des athlètes filmés.
