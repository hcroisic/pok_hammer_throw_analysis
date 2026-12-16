# POK — Analyse vidéo du lancer de marteau

> Export Markdown de la fiche de cadrage, version du 6 novembre 2026, pour les agents. La fiche en ligne fait foi : réexporte ce fichier quand elle change.

Nov 6, 2026 · @hugo

## En bref

Le POK livre en 20 h une application web qui transforme la vidéo d'un lancer de marteau en métriques de technique, tour par tour. La priorité, fixée avec l'entraîneuse, est le moment où le pied droit se pose par rapport au point bas du marteau ; les images où l'athlète se masque lui-même sont comblées par des splines cubiques.

- **Entrée** : une vidéo au ralenti, à 120 ou 240 images/s, filmée sur trépied depuis l'extérieur de la cage, ou une vidéo trouvée en ligne dont la cadence de capture est connue.
- **Sortie** : par tour, l'avance du pied droit sur le point bas (ms), la durée des appuis et du tour (s), la vitesse des mains (m/s) et les pertes de rayon ; chaque point interpolé est signalé. Le X-factor devient une option exploratoire.
- **Rendu** : un exposé appuyé sur la démo de l'application, avec le dépôt lancé par `docker compose up`, 3 vrais lancers analysés, cette fiche et une mesure chiffrée de l'erreur d'interpolation.

| Cours | Notion mobilisée | Où elle apparaît dans le POK |
| --- | --- | --- |
| System design | Les 7 étapes, besoins chiffrés, MoSCoW, Given/When/Then | Plan de cette fiche (sections 1 à 9), entretien avec l'entraîneuse (section 12) |
| System design | File d'attente et worker (parties 5.3 et 6) | L'analyse tourne en arrière-plan ; l'API répond tout de suite |
| System design | Contrat REST, codes HTTP, base SQL, ADR | Ressource `/analyses`, SQLite, décisions tracées |
| System design | Vie privée (partie 7.7) | Inférence locale, suppression des vidéos |
| Web front | React, TypeScript, Vite, Chakra UI, React Router | Pages « Déposer » et « Analyse » |
| Web front | TanStack Query (état serveur) | Suivi du statut, cache des résultats |
| Web front | Critères avant le code, SDD, `AGENTS.md`, `prompts/` | Tests écrits avant chaque fonction de calcul |
| Hors cours (voir section 12) | Estimation de pose, méthodes numériques, détection d'événements | MediaPipe, `CubicSpline`, filtre de Savitzky-Golay |

## 1. Le problème reformulé

Un entraîneur de club n'a pas d'outil simple pour mesurer, à partir d'une vidéo de smartphone, ce qui se passe pendant les deux secondes des tours. L'étude de référence citée ici filme avec deux caméras synchronisées à 60 images/s et calibre l'espace avec un cadre de 28 points ([Frontiers, 2024](https://www.frontiersin.org/journals/bioengineering-and-biotechnology/articles/10.3389/fbioe.2024.1449465/full)).

**La question à laquelle l'app répond** : sur ce lancer, le pied droit s'est-il posé assez tôt avant le point bas du marteau, le lanceur a-t-il perdu du rayon, et chaque tour a-t-il été plus rapide que le précédent ? Ce sont les priorités de l'entraîneuse (section 12) : sa correction la plus fréquente est un pied droit posé trop tard, qui laisse le lanceur « derrière le marteau ».

**Pourquoi c'est difficile**

- Le lanceur enchaîne généralement 3 ou 4 tours ([Brian Mac](https://brianmac.co.uk/hammer/index.htm)) ; chez des lanceuses à environ 62 m, le 4e tour dure environ 0,49 s ([Frontiers, 2024](https://www.frontiersin.org/journals/bioengineering-and-biotechnology/articles/10.3389/fbioe.2024.1449465/full)).
- À chaque tour, le corps cache le bras ou la jambe opposés à la caméra : c'est l'occlusion que les splines doivent combler.
- Le geste est rapide : les finalistes des Mondiaux 2011 lâchaient le marteau à 27,9 m/s en moyenne chez les hommes ([Brian Mac](https://brianmac.co.uk/hammer/index.htm), d'après Isele et al., 2012).
- Les appuis se jouent à quelques millisecondes : à 240 images/s, une image dure environ 4 ms ; à 60 images/s, le repérage est trop grossier (entraîneuse).

**Hypothèses de travail**

- Une seule caméra fixe, à hauteur de hanche et à niveau, de côté et derrière le filet ; un seul athlète dans le champ.
- Lanceur droitier qui tourne vers la gauche (sens antihoraire vu de dessus) ; le sens est un paramètre.
- On mesure le corps, pas la boule du marteau, trop floue sur une vidéo grand public.

**Ce que l'app ne prétend pas faire** : remplacer une capture de mouvement de laboratoire. Ses valeurs se comparent d'un lancer à l'autre, filmés dans les mêmes conditions.

## 2. Besoins fonctionnels et non fonctionnels

Cinq besoins fonctionnels et neuf exigences chiffrées cadrent le MVP. Les seuils viennent de la simulation (section 5), de l'entraîneuse (section 12) ou seront mesurés au sprint 0.

**Fonctionnels : ce que l'app permet de faire**

1. Déposer la vidéo d'un lancer (MP4 ou MOV) et lancer son analyse.
2. Suivre l'avancement : en file, en cours, terminée ou en échec.
3. Consulter les métriques du lancer tour par tour : avance du pied droit, durées des appuis et du tour, vitesse des mains, rayon.
4. Revoir la vidéo avec le squelette superposé, points interpolés distingués.
5. Supprimer une analyse et sa vidéo.

**Non fonctionnels : dans quelles conditions ça doit marcher**

| Type | Exigence chiffrée | D'où vient le chiffre |
| --- | --- | --- |
| Qualité d'entrée | 120 à 240 images/s ; trépied à hauteur de hanche, sans suivre le mouvement ; mise au point et exposition verrouillées ; en journée. Sous 120 images/s, le timing des appuis est marqué « imprécis » | Entraîneuse : à 240 images/s, une image dure environ 4 ms, à 60 c'est trop grossier ; protocole de recherche à 60 images/s et 1/1600 s dans [Frontiers, 2024](https://www.frontiersin.org/journals/bioengineering-and-biotechnology/articles/10.3389/fbioe.2024.1449465/full) |
| Réactivité | `POST /analyses` répond en moins de 2 s après la fin de l'envoi | Cours de System design, duel 3 : ne pas bloquer une requête |
| Temps de traitement | Un lancer de 8 s à 240 images/s (1 920 images) analysé en moins de 2 min (p95) sur le PC de développement, sans GPU, modèle Heavy | Spike du sprint 0 (T03) : environ 46 ms par image en 640×360. Mesuré en 1080p le 2026-12-15 (`hammer analyze --no-cache`, `reference-01`) : 79,7 s pour 1 661 images, soit environ 48 ms par image et environ 92 s extrapolés pour 8 s à 240 images/s (une seule mesure, pas encore un p95). Le modèle Full ne sera testé que si la cible n'est pas tenue sur les vidéos à 240 images/s |
| Qualité des données | Aucun trou de plus de 100 ms interpolé ; 100 % des points interpolés signalés | Section 5 |
| Exactitude des calculs | Vitesse à ± 1 %, avance du pied droit à ± 1 image, rayon à ± 1 cm sur trajectoires synthétiques | Tests unitaires (section 8) |
| Capacité | Vidéo ≤ 30 s réelles et ≤ 300 Mo ; une analyse à la fois | Usage d'un club : un lancer, moulinets compris, tient en quelques secondes |
| Vie privée | Aucune image envoyée à un service tiers ; suppression complète en une action | Cours de System design, partie 7.7 |
| Portabilité | `docker compose up` démarre l'ensemble en moins de 5 min sur une machine neuve | Cours Web front, jour 1 |
| Précision du timing | ± 2 images entre appuis détectés et repérés à la main, soit ± 8 ms à 240 images/s | Validation du sprint 1 (tâches 8 et 9) |

## 3. Périmètre du MVP (MoSCoW)

Le MVP tient en 6 « Must » : déposer, extraire la pose, corriger les inversions gauche/droite, interpoler, repérer les appuis et calculer, afficher. Le cours conseille un quota de 5 ; il est dépassé d'un cran parce que le spike a fait remonter S1 (voir sous le tableau). Les « Should » restants entrent dans les 2 h restantes, dans l'ordre du tableau. Après l'entretien avec l'entraîneuse, le timing du pied droit passe devant le X-factor.

| # | Fonctionnalité | Priorité | Sprint | Effort estimé |
| --- | --- | --- | --- | --- |
| M1 | Dépôt de vidéo avec cadence de capture déclarée, analyse asynchrone (API, statut) | Must | 2 | 2,5 h |
| M2 | Pose 3D image par image et détection des occlusions | Must | 1 | 2 h |
| M3 | Interpolation par spline cubique des trous ≤ 100 ms, points marqués | Must | 1 | 1 h |
| M4 | Poses et levers du pied droit, points bas des mains, métriques par tour | Must | 1 | 2,5 h |
| M5 | Page de résultats : tableau par tour et courbes, zones interpolées visibles | Must | 2 | 3 h |
| S1 | Correction des inversions gauche/droite, pour suivre le bon pied | Must | 1 | 1 h |
| S2 | Vidéo avec squelette, poses du pied et points bas repérés | Should | 2 | 1,5 h |
| S3 | Suppression d'une analyse et de sa vidéo | Should | 2 | 0,5 h |
| C1 | X-factor exploratoire (« devancer le marteau »), peu fiable avec une seule caméra | Could | — | — |
| C2 | Vitesse estimée de la boule : vitesse de rotation × rayon estimé | Could | — | — |
| C3 | Détection de la boule du marteau, plausible à 240 images/s en pleine lumière | Could | — | — |
| C4 | Mesures 2D absolues, calibrées sur le diamètre du cercle (2,135 m) | Could | — | — |
| C5 | Liste des analyses, comparaison de deux lancers, export CSV | Could | — | — |
| W1 | Comptes et authentification : usage local, un seul utilisateur | Won't | — | — |
| W2 | Déploiement dans le cloud | Won't | — | — |
| W3 | Analyse en temps réel depuis la caméra | Won't | — | — |
| W4 | Prédiction de la distance du lancer | Won't | — | — |

S1 est remontée en Must à l'issue du spike du sprint 0 (T03) : des inversions gauche/droite des pieds y sont observées (images 85 à 135) avec une visibilité d'environ 0,95, que le seuil de visibilité ne détecte pas. Sans S1, l'app suivrait le mauvais pied.

## 4. Use cases, règles et critères d'acceptance

Cinq use cases portent le MVP ; chaque critère d'acceptance renvoie à une règle écrite. C'est le principe du cours : la spécification est la règle, le critère est la preuve.

**Use cases (user stories)**

1. **UC1** — En tant qu'entraîneur, je dépose la vidéo d'un lancer afin d'obtenir ses métriques sans rien installer.
2. **UC2** — En tant qu'entraîneur, je suis l'avancement de l'analyse afin de savoir quand revenir.
3. **UC3** — En tant qu'athlète, je vois tour par tour quand mon pied droit se pose par rapport au point bas, et si chaque tour va plus vite, afin de savoir si je reste devant le marteau.
4. **UC4** — En tant qu'entraîneur, je revois la vidéo avec le squelette afin de vérifier que la mesure suit bien l'athlète.
5. **UC5** — En tant qu'athlète, je supprime une analyse afin que ma vidéo ne soit plus conservée.

**Règles du système (spécifications)**

- **R1** — Un point interpolé est toujours signalé comme tel, dans l'API (`interpolated: true`) comme à l'écran.
  Un point reconstruit (milieu des mains Pₘ calculé depuis un seul poignet et l'écart moyen observé, section 6) compte comme interpolé et est signalé de la même façon ; le poignet masqué lui-même reste NaN.
- **R2** — Aucun trou de plus de 100 ms n'est interpolé ; ses images sont « non fiables » et exclues des métriques.
- **R3** — Une métrique calculée sur moins de 80 % d'images fiables porte la mention « faible confiance ».
- **R4** — Une analyse a un seul statut à la fois : `queued`, puis `processing`, puis `done` ou `failed`, sans retour en arrière.
- **R5** — Toute valeur affichée porte son unité (ms, s, m/s, m, °).
- **R6** — Supprimer une analyse supprime la vidéo et toutes les données dérivées.
- **R7** — Seules les vidéos MP4 ou MOV de 300 Mo au plus, couvrant 30 s réelles au plus, sont acceptées.
- **R8** — La cadence de capture déclarée à l'envoi prime sur celle du fichier : un ralenti à 240 images/s exporté à 30 images/s dure 8 fois trop longtemps.
- **R9** — Un instant d'appui est affiché avec sa précision, ± 1 image ; sous 120 images/s, il porte la mention « imprécis ».

R7 est née du détecteur de trou du cours : le critère CA2 ne se rattachait à aucune règle.

**Critères d'acceptance (Given / When / Then)**

| CA | UC | Règle | Given | When | Then |
| --- | --- | --- | --- | --- | --- |
| CA1 | UC1 | R4 | l'API démarrée | je dépose une vidéo MP4 de 8 s à 120 images/s | je reçois `202` et un identifiant en moins de 2 s après l'envoi ; la page affiche « En file » |
| CA2 | UC1 | R7 | aucune analyse en cours | je dépose un fichier `.txt` | l'API répond `415`, l'écran affiche « Format non supporté (MP4 ou MOV) » et aucune analyse n'est créée |
| CA3 | UC2 | R4 | une analyse au statut `processing` | le traitement se termine | la page passe à « Terminée » sans rechargement, en moins de 2 s, et le suivi s'arrête |
| CA4 | UC3 | R1, R2 | une vidéo à 120 images/s où le poignet droit est masqué 6 images (trou de 58 ms, de la dernière image fiable avant à la première après) | l'analyse se termine | ces 6 images sont interpolées, hachurées sur la courbe et marquées `interpolated: true` |
| CA5 | UC3 | R2, R3 | un masquage de 40 images (trou de 342 ms) | l'analyse se termine | la courbe est interrompue, aucune valeur n'est inventée et le tour concerné porte « faible confiance » |
| CA6 | UC4 | R1 | une analyse terminée | je lis la vidéo | le squelette suit l'athlète avec au plus 1 image de décalage ; les points interpolés sont en orange, en tirets (segments) et creux (points), légendés « interpolé (estimé) » : jamais la couleur seule (T12) |
| CA7 | UC5 | R6 | une analyse terminée | je la supprime | `GET /analyses/{id}` répond `404` et le fichier vidéo n'existe plus |
| CA8 | UC3 | Exactitude | un poignet synthétique sur un cercle de 0,60 m à 2 tr/s, échantillonné à 120 images/s | on calcule sa vitesse | on obtient 7,54 m/s à ± 1 % |
| CA9 | UC3 | Exactitude | un pied droit synthétique posé 40 ms avant le point bas des mains, à 240 images/s | on calcule l'avance du pied droit | on obtient 40 ms à ± 1 image, soit ± 4 ms |
| CA10 | UC1 | R8 | un ralenti à 240 images/s exporté à 30 images/s | je le dépose en déclarant 240 images/s | les durées de tour sont en secondes réelles, de l'ordre de 0,5 s et non de 4 s |

**Recette (T14, 2026-12-16)** : chaque critère est couvert par des tests automatiques qui
passent dans `make check` (pytest, Vitest) ou dans `make e2e` (Playwright, API simulée).

| CA | Statut | Preuve |
| --- | --- | --- |
| CA1 | ✅ | `test_analyses.py::test_ca1_post_returns_202_with_id_and_location_then_done` ; Playwright `parcours.e2e.ts` ; `StatusBanner.test.tsx` (« En file ») |
| CA2 | ✅ | `test_analyses.py::test_ca2_text_file_is_415_and_creates_nothing` ; `client.test.ts` (message 415 rendu tel quel) |
| CA3 | ✅ | `hooks.test.ts` (suivi arrêté à `done`/`failed`, R4) ; Playwright `parcours.e2e.ts` |
| CA4 | ✅ | `test_interpolation.py::test_interpolate_short_gaps_recovers_circle_ca4` ; `test_analyze.py::test_r1_interpolated_wrist_frames_are_marked_in_series` ; hachures : `chart.test.ts` |
| CA5 | ✅ | `test_interpolation.py::test_interpolate_short_gaps_leaves_long_gap_nan_and_isolates_segments` ; `test_events.py::test_detect_turns_ca5_342ms_mask_anywhere_in_turn_flags_low_confidence` ; `test_analyze.py::test_r3_low_confidence_propagates_to_turn_and_quality` ; courbe interrompue : `chart.test.ts` (`pathSegments`) |
| CA6 | ✅ sans marge | Playwright `video.e2e.ts` (CA6 : 40 images en lecture, écart ≤ 1 ; vidéo synthétique) ; `VideoOverlay.test.tsx`, `skeleton.test.ts`. Sur les vraies vidéos, dans Chromium : image exacte pour Hindelang et la vidéo du club, une image d'écart sur `reference-01` (cadence variable), voir `.scratch/T12-video-squelette.md` |
| CA7 | ✂️ coupé | Suppression (S3, tâche 13) non implémentée : critère non tenu, annoncé |
| CA8 | ✅ | `test_metrics.py::test_ca8_hand_speed_on_060m_circle_at_2_turns_per_s_120fps` |
| CA9 | ✅ | `test_events.py::test_detect_turns_nominal_three_turns_and_end_to_end_ca9` |
| CA10 | ✅ | `test_analyses.py::test_ca10_capture_fps_prevails_over_file_fps` |

Essai manuel de bout en bout (2026-12-16) : `make dev`, dépôt de `data/videos/reference-01.mp4`
déclaré à 240 i/s. File puis traitement en 80 s environ, tableau des 3 tours, courbes
synchronisées et vidéo avec le squelette : **parcours complet validé**.

CA8 et CA9 ne sont ni des règles ni des scénarios d'usage : ce sont des exigences non fonctionnelles habillées d'un scénario pour être testables.

## 5. Pipeline d'analyse

Six étapes transforment la vidéo en métriques. La simulation ci-dessous montre qu'une spline cubique comble un trou de 100 ms avec environ 1 cm d'erreur, contre près de 18 cm en interpolation linéaire.

1. **Décoder** la vidéo (OpenCV) : cadence réelle et horodatage de chaque image.
2. **Estimer la pose** avec MediaPipe Pose Landmarker (modèle Heavy, mode `VIDEO`, une personne). Il renvoie 33 points par image : coordonnées image pour le squelette, coordonnées monde en mètres centrées sur le milieu des hanches, et une `visibility` ([MediaPipe](https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker/web_js)).
3. **Marquer les points manquants** : visibilité inférieure à 0,5, ou saut impossible (plus de 20 m/s implicites d'une image à l'autre). Si échanger les côtés gauche et droit rapproche nettement la pose de la précédente, on les échange.
4. **Combler les trous courts** : pour chaque coordonnée, `CubicSpline` (SciPy, conditions « not-a-knot ») ajustée sur les images fiables et évaluée dans les trous de 100 ms au plus. La durée d'un trou va de la dernière image fiable avant à la première après ; au-delà, les images restent vides et « non fiables ».
5. **Lisser et dériver** : filtre de Savitzky-Golay (fenêtre d'environ 0,1 s, ordre 3), qui fournit aussi la dérivée. Sans lissage, 1 cm de bruit par axe fausse la vitesse de 1,7 m/s à 240 images/s ; filtrée, l'erreur tombe à 0,17 m/s (simulation).
6. **Repérer les événements et agréger** : points bas des mains, qui ouvrent chaque tour, poses et levers du pied droit, puis métriques par tour (section 6) avec leur taux d'images fiables.

[Figure de la fiche en ligne : Simulation sim\_spline.py · 120 images/s · trous de 1 à 23 images · moyenne sur 80 positions par point]

**Lecture**

- L'erreur dépend de l'angle balayé pendant le trou, pas du nombre d'images : 90° de rotation donnent environ 1 cm à 30 comme à 240 images/s.
- La cadence compte ailleurs : moins de flou, plus de points par tour (15 images au 4e tour à 30 images/s, 58 à 120) et des trous plus courts, car chaque image perdue coûte 33 ms à 30 images/s. Elle fixe surtout la précision des appuis : ± 4 ms à 240 images/s.
- PCHIP aplatit les extremums, car il est conçu pour préserver la monotonie : 9 fois plus d'erreur que la spline à 100 ms. Il est écarté.
- La doc SciPy le rappelle : un cercle ne peut pas être représenté exactement par une spline cubique ([SciPy](https://docs.scipy.org/doc/scipy-1.9.1/reference/generated/scipy.interpolate.CubicSpline.html)). D'où le plafond de 100 ms, soit environ un quart de tour.

**Hypothèses de la simulation** : poignet sur un cercle de 0,60 m autour du bassin, plan incliné de 35°, 2,5 tr/s, sans bruit. C'est un cas favorable : sur de vraies vidéos, l'erreur sera plus grande.

**Validation sur vraies vidéos (sprint 1)** : sur des passages bien suivis (visibilité > 0,9), effacer artificiellement des trous de 20 à 200 ms, interpoler, puis comparer à la position d'origine. La courbe obtenue fixe le seuil final, aujourd'hui 100 ms. Les poses du pied droit sont comparées de même à un repérage manuel, image par image, sur une vidéo.

**Résultat (T09, 2026-12-10) et décision (2026-12-11)** : en repère monde (relatif au bassin), l'erreur médiane reste sous 2 cm jusqu'à ~ 70 ms pour les pieds, ~ 55 ms pour les épaules et ~ 30 ms seulement pour les poignets (6,6 cm à 100 ms). Le seuil de 100 ms est **conservé pour la détection des événements** (poses, levers, points bas), qui date des instants : en coordonnées image, l'erreur d'interpolation à 100 ms vaut 0,4 % de tibia pour les pieds, vingt fois moins que le plus petit seuil d'appui, et 4,7 % de tibia pour les poignets, trois fois moins que la proéminence minimale d'un point bas (15 %). En revanche, **la vitesse des mains et le rayon excluent les images où un poignet est interpolé** (sections 6.3 et 6.4). Détail : `.scratch/T09-validation-seuils.md`.

## 6. Les métriques, dans l'ordre de l'entraîneuse

D'abord le timing du pied droit, puis la vitesse de chaque tour, puis le rayon. Les métriques de temps ne dépendent ni de l'échelle ni de la profondeur : ce sont les plus fiables avec une seule caméra.

**Notations.** Pₖ(t) est la position du point k : 11 et 12 pour les épaules, 15 et 16 pour les poignets, 23 et 24 pour les hanches, 28, 30 et 32 pour la cheville, le talon et la pointe du pied droit, 27, 29 et 31 pour le pied gauche ([MediaPipe](https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker/index)). Les longueurs utilisent les coordonnées monde, en mètres ; les appuis, les coordonnées image. Les deux mains tenant la même poignée, on suit leur milieu Pₘ ; si un poignet est masqué, l'autre le remplace avec l'écart moyen observé.

### 6.1 Avance du pied droit sur le point bas

```latex
\Delta_k = t_{\mathrm{PB},k} - t_{\mathrm{PD},k} \quad [\mathrm{ms}], \qquad \varphi_k = 360^\circ \times \frac{\Delta_k}{T_k}
```

- t\_PD,k est l'instant où le pied droit se pose au tour k, t\_PB,k celui du point bas des mains le plus proche, T\_k la durée du tour.
- Δ\_k positif : le pied se pose avant le point bas. Plus Δ\_k est petit, plus le pied est tard ; c'est le « derrière le marteau » de l'entraîneuse.
- φ\_k donne la même avance en degrés de rotation du marteau, comparable d'un tour à l'autre même quand les tours accélèrent.
- Détection de la pose : hauteur du talon et de la pointe droits, en coordonnées image, au-dessus du pied gauche qui reste au sol. Le pied est posé quand il redescend sous un seuil et que sa vitesse verticale s'annule ; un double seuil évite les rebonds.
- Précision : ± 1 image, soit ± 4 ms à 240 images/s. C'est la raison des 120 à 240 images/s demandées par l'entraîneuse.
- Littérature : chez des lanceuses, les lancers les plus longs montrent un azimut horizontal du marteau plus faible au poser du pied droit, et l'article recommande de poser ce pied plus tôt ([Frontiers, 2024](https://www.frontiersin.org/journals/bioengineering-and-biotechnology/articles/10.3389/fbioe.2024.1449465/full)).
- Valeur cible : à fixer avec l'entraîneuse, sur des lancers qu'elle juge réussis.

### 6.2 Durées des appuis et des tours

- Appui simple : du lever à la pose du pied droit. Double appui : de la pose au lever suivant. Tour : d'un point bas des mains au suivant.
- Lecture : chaque tour doit être plus court que le précédent, et c'est en double appui que la boule accélère (entraîneuse).
- Repères : chez des lanceuses à environ 62 m, l'appui simple passe de 0,31 s au 1er tour à 0,23 s au 4e, le double appui de 0,34 s à environ 0,25 s ([Frontiers, 2024](https://www.frontiersin.org/journals/bioengineering-and-biotechnology/articles/10.3389/fbioe.2024.1449465/full)).
- La durée du double appui est aussi le chiffre de secours de l'entraîneuse si la vitesse de la boule est trop dure à mesurer.

### 6.3 Vitesse des mains

```latex
v(t) = \left\lVert \frac{d\,\mathbf{P}_m}{dt}(t) \right\rVert \quad [\mathrm{m/s}]
```

- La dérivée vient du filtre de Savitzky-Golay (étape 5). C'est une vitesse relative au bassin : elle mesure la rotation des bras autour du corps.
- Synthèse : maximum de chaque tour, qui doit croître d'un tour à l'autre.
- Le chiffre préféré de l'entraîneuse est la vitesse de la boule en fin de tour ; elle part à 27–28 m/s chez les finalistes mondiaux ([Brian Mac](https://brianmac.co.uk/hammer/index.htm)). La suivre demande l'option C3, l'estimer l'option C2.
- Ordre de grandeur **mesuré** (rejeu T07f/T07g, 2026-12-15, 3 vidéos, 240 et 120 i/s) : maximum par tour de **5,2 à 7,3 m/s** (2 vidéos : Hindelang n'a pas de point bas, donc pas de valeur par tour) ; maximum ponctuel sur toute la vidéo de **6,2 à 8,2 m/s** à 240 i/s (8,6 m/s pour Hindelang décimé à 120 i/s), toujours sur des images vues par **un seul poignet** (biais possible jusqu'à + 17 %, H13). Les « environ 9 m/s » de la simulation initiale ne sont pas atteints ; aucune mesure ne donne 12 m/s. À revoir sur des lancers plus rapides (athlètes confirmés).
- **Images exclues (décision T09, 2026-12-11)** : la vitesse n'est calculée que sur les images où aucun des deux poignets n'est interpolé (`interpolated[:, 15] | interpolated[:, 16]` faux). Les autres images de Pₘ sont mises à NaN avant le filtre de Savitzky-Golay, comme les trous de plus de 100 ms (R2, CA5) ; le taux d'images fiables qui en résulte décide de la mention « faible confiance » (R3). Exception provisoire quand un seul poignet est fiable : voir la puce « Un seul poignet visible » ci-dessous. Raison : sur un trou de 100 ms, un poignet interpolé s'écarte au plus de 6,6 cm de sa position (médiane), donc Pₘ d'environ 3,3 cm ; pour le poignet, 2 cm ne sont tenus que jusqu'à ~ 30 ms, pour Pₘ jusqu'à ~ 60 ms. Le plafond de 2 cm porte ici sur le poignet (choix le plus strict).
- **Conséquence pour CA4** : CA4 demande que les 6 images interpolées du poignet soient « hachurées sur la courbe ». Avec cette règle, les courbes de vitesse et de rayon sont **interrompues** sur ces images (comme en CA5) ; seule une courbe de position du poignet pourrait les montrer hachurées. CA4 est à réécrire avant la recette (tâche 14) : voir T07f.
- **Un seul poignet visible (décision provisoire T07f, 2026-12-15, en attente de l'entraîneuse).** Pₘ n'est jamais reconstruit depuis un seul poignet (3 à 11 cm d'erreur mesurés en T09, jamais sous 2 cm). Quand un seul poignet est fiable, la vitesse est celle **de ce poignet**, calculée sur ses propres segments, signalée (`wrist_source`) et comptée non fiable pour R3. Écart au plus ω·d/2 (1,3 à 1,8 m/s à 2,5 tr/s), sans doute bien moins si le segment entre les poignets est tangentiel (hypothèse H13, à mesurer). Si l'entraîneuse préfère « pas de vitesse », ces images passent à NaN.
- **Bords de fenêtre** : la vitesse n'est donnée que si la fenêtre entière de 0,10 s tient dans un segment valide ; à moins d'une demi-fenêtre d'un bord de segment, elle vaut NaN (non fiable pour R3).

### 6.4 Rayon de giration et pertes de rayon

```latex
R_{\mathrm{bras}}(t) = \left\lVert \mathbf{P}_m(t) - \tfrac{1}{2}\big(\mathbf{P}_{11}(t)+\mathbf{P}_{12}(t)\big) \right\rVert, \qquad R_{\mathrm{marteau}} \approx R_{\mathrm{bras}} + L
```

- Pour l'entraîneuse, le rayon va de l'axe de rotation à la boule : bras, épaules et câble compris. La littérature le mesure du centre de la boule au milieu des épaules, de 1,71 à 1,80 m chez des lanceuses à environ 62 m ([Frontiers, 2024](https://www.frontiersin.org/journals/bioengineering-and-biotechnology/articles/10.3389/fbioe.2024.1449465/full)).
- L'app voit la partie bras, R\_bras. Le rayon complet s'estime en ajoutant la longueur du marteau L, au plus 1,215 m chez les hommes, si bras et câble restent alignés.
- Une perte de rayon, c'est R\_bras qui baisse dans le tour : les bras plient ou tirent, la boule tourne sur un cercle plus petit, donc moins vite (v = ωr). Le seuil d'alerte, en centimètres, se fixe avec l'entraîneuse.
- Synthèse : moyenne par tour et plus forte perte, avec l'instant où elle survient.
- **Images exclues** : celles où un poignet ou une épaule est interpolé ou manquant (décision T07f, 2026-12-15 : les épaules interpolées restent sous 2 cm jusqu'à ~ 55 ms seulement, T09). Pas de rayon depuis un seul poignet : il décale R\_bras de d/2 = 8,5 à 11,5 cm, l'ordre de grandeur des pertes recherchées.

### 6.5 Devancer le marteau (X-factor, option exploratoire)

```latex
\theta_e = \operatorname{atan2}\big(\pi(\mathbf{P}_{12}-\mathbf{P}_{11})\big), \qquad \theta_h = \operatorname{atan2}\big(\pi(\mathbf{P}_{24}-\mathbf{P}_{23})\big), \qquad X = \operatorname{wrap}_{]-180^\circ,\,180^\circ]}\big(s\,(\theta_h-\theta_e)\big)
```

- π projette sur le plan horizontal, soit le plan (x, z) si la caméra est à niveau, ce que le sprint 0 vérifie sur une image où l'athlète se tient debout. s vaut +1 ou −1 selon le sens de rotation : X est positif quand les hanches devancent les épaules.
- Au marteau, on ne dit pas « X-factor » mais « devancer le marteau » : le bas du corps tourne en avance sur le haut et sur le marteau (entraîneuse). Le terme vient du golf (McLean, 1992), où l'on projette la ligne des hanches et celle des épaules sur le plan transversal ([Joyce et al., 2010](https://people.stfx.ca/smackenz/Courses/DirectedStudy/Articles/Joyce%202010%20Methodological%20considerations%20for%20the%203D%20measurement%20of%20the%20X-factor.pdf)).
- L'entraîneuse prévient : cet angle est peu fiable avec une seule caméra sur un mouvement en rotation, et le timing du pied droit en dit l'essentiel. Il reste donc une option (C1), affichée « exploratoire ».

### 6.6 Découpage en tours

- Les mains passent par un point bas une fois par cycle : chaque minimum de leur hauteur ouvre un cycle, avec au moins 0,3 s entre deux minimums. Mains, câble et boule restant alignés, ce point bas sert de point bas du marteau.
- Un cycle est un moulinet si la ligne des hanches y tourne de moins de 180°, un tour sinon.
- Les durées de tour se comparent aux 0,49 à 0,65 s obtenus en sommant les phases d'appui publiées chez des lanceuses ([Frontiers, 2024](https://www.frontiersin.org/journals/bioengineering-and-biotechnology/articles/10.3389/fbioe.2024.1449465/full)).

## 7. Architecture

Un monolithe modulaire suffit : une SPA React appelle une API FastAPI, qui confie l'analyse à une tâche de fond. Les métadonnées vont en SQLite, les séries en fichiers JSON.

[Figure de la fiche en ligne : Architecture du MVP · 2 services Docker, 1 volume]

Le navigateur n'attend jamais le calcul : il dépose la vidéo, reçoit `202`, puis interroge le statut jusqu'à `done`.

### 7.1 Décisions d'architecture (ADR)

| Décision | Choix | Alternative écartée | Pourquoi |
| --- | --- | --- | --- |
| Estimation de pose | MediaPipe Pose Landmarker, modèle Heavy | YOLO-pose ou RTMPose, en 2D | Le rayon a besoin de coordonnées 3D en mètres, les appuis des coordonnées image : MediaPipe fournit les deux, en local sur CPU |
| Traitement | Asynchrone : statut en base, tâche de fond | Requête bloquante | Une analyse dure des dizaines de secondes ; une requête qui attend occupe une place serveur (duel 3 du cours) |
| File d'attente | `BackgroundTasks` de FastAPI | Celery et Redis | Une analyse à la fois : un broker serait de la sur-ingénierie, comme l'exemple Redis du cours Web (jour 2) |
| Découpage | Monolithe modulaire : `pipeline/` et `api/` séparés | Microservices | Une personne, un utilisateur ; le cours conseille de commencer simple |
| Stockage | SQLite et fichiers JSON | PostgreSQL, MongoDB | Rien à administrer ; les séries se lisent en bloc et ne sont jamais filtrées |
| Suivi côté front | Interrogation chaque seconde (`refetchInterval`) | WebSocket, SSE | Natif dans TanStack Query et suffisant pour un utilisateur |

Limite assumée : une tâche de fond meurt avec le serveur. Au démarrage, toute analyse restée `processing` passe donc en `failed`, avec un message explicite.

### 7.2 Contrat d'API

| Méthode | Route | Entrée | Réponse | Codes |
| --- | --- | --- | --- | --- |
| POST | `/analyses` | multipart : `video`, `captureFps` (cadence réelle, par exemple 240), `handedness` (`right` par défaut) | `{id, status: "queued"}` et en-tête `Location` | 202, 400, 413, 415 |
| GET | `/analyses` | `?limit=20` | `[{id, status, createdAt, durationS}]`, plus récentes d'abord | 200 |
| GET | `/analyses/{id}` | — | statut, avancement, vidéo, synthèse, qualité | 200, 404 |
| GET | `/analyses/{id}/series` | — | `{t, handsSpeed, radius, rightFootHeight, events, interpolated, reliable}`, où `events` liste points bas, poses et levers du pied droit | 200, 404, 409 |
| GET | `/analyses/{id}/landmarks` | — | points image par image, pour le squelette | 200, 404, 409 |
| GET | `/analyses/{id}/video` | en-tête `Range` | flux vidéo | 200, 206, 404 |
| DELETE | `/analyses/{id}` | — | — | 204, 404 |

- **202 plutôt que 201** : le traitement est accepté, pas terminé.
- **409** : les séries sont demandées avant la fin, ce qui entre en conflit avec l'état actuel, au sens du cours.
- **413 et 415** : fichier trop lourd ou format non supporté (règle R7).

Réponse de `GET /analyses/{id}`, avec des valeurs d'exemple :

```json
{
  "id": "0193f2c4-7b1e-7c3a-9d2e-5f8a1b2c3d4e",
  "status": "done",
  "progress": 1.0,
  "video": { "captureFps": 240, "fileFps": 30, "frames": 1920, "durationS": 8.0 },
  "kpis": {
    "turns": 4,
    "turnDurationsS": [0.62, 0.55, 0.51, 0.48],
    "rightFootLeadMs": [96, 88, 71, 54],
    "doubleSupportS": [0.33, 0.27, 0.25, 0.25],
    "handsSpeedMaxMps": [6.1, 7.2, 8.0, 8.6],
    "radiusLossMaxCm": [3, 4, 7, 9]
  },
  "quality": { "reliableRatio": 0.93, "interpolatedRatio": 0.05, "longestGapMs": 83, "timingPrecisionMs": 4, "confidence": "high" },
  "error": null
}
```

**Précisions du Jalon 1 (T07g, 2026-12-15)**, reprises par `hammer analyze` dans `summary.json` :

- `handsSpeedMaxMps` en **m/s** (renommé de `handsSpeedMaxMs` en T11 ; les analyses plus anciennes gardent l'ancienne clé, et le front affiche alors « — ») ; `rightFootLeadMs` en ms, `radiusLossMaxCm` en cm ; une valeur non mesurable vaut `null`, jamais 0.
- `quality` porte sur les **images des tours fermés** (du 1er point bas d'ouverture au dernier de clôture ; toute la vidéo s'il n'y en a aucun) : `reliableRatio` = part des images où la vitesse vient des **deux poignets non interpolés** ; `interpolatedRatio` = part des images où au moins un point utile (épaules, poignets, jambes, pieds) est interpolé ; `longestGapMs` = plus longue suite d'images où un poignet manque ; `timingPrecisionMs` = 1 image (R9) ; `imprecise` = cadence < 120 i/s (R9).
- **R3 composite** : un tour est « faible confiance » dès qu'une de ses métriques l'est (durée, appui, Δ, vitesse, rayon) ou que son pied levé contredit la latéralité (H1, T07h) ; `lowConfidenceReasons` dit lesquelles. La confiance globale est `low` si un tour l'est, s'il n'y a aucun tour, ou en cas d'inversion gauche/droite globale. Sur les vidéos du sprint 1, tout est `low` à cause de la vitesse et du rayon (`speed`, `radius`), faute d'images où les deux poignets sont fiables (`reliableRatio` 0,11 à 0,22, H13) : à revoir avec l'entraîneuse (question 8).
- `series.json` : `interpolated` est un masque **par courbe** (`handsSpeed` : poignets ; `radius` : poignets et épaules ; `rightFootHeight` : talons et pointes), R1.

**Précisions de l'API (T10, 2026-12-15)** :

- Une entrée invalide donne **400** (et non le 422 par défaut de FastAPI), avec `{"detail": [{field, message}]}` ; les autres erreurs ont `{"detail": "<message>"}`.
- **413** aussi pour une vidéo de plus de 30 s **réelles** (images / `captureFps`, R7 et R8) ; **415** si le fichier n'est pas un conteneur MP4 ou MOV (en-tête vérifié, pas seulement l'extension) ou si OpenCV ne décode pas sa première image.
- `captureFps` : nombre > 0 et ≤ 1000. `handedness=left` est refusé (400) tant que le pipeline ne traite pas les gauchers.
- Tant que l'analyse n'est pas `done`, `GET /analyses/{id}` renvoie `{id, status, progress, video, handedness, kpis: null, turns: [], quality: null, error}` ; une fois `done`, le contenu de `data/{id}/summary.json`. Un id qui n'est pas un UUID donne 404.
- `progress` avance par étape : 0 en file, 0,05 pendant l'estimation de pose (plus de 95 % du temps), 0,9 puis 0,95 pendant les métriques et l'écriture, 1 à la fin.
- Au redémarrage, une analyse `queued` ou `processing` passe en `failed` (« interrompue par un redémarrage du serveur »).
- `DELETE` arrive avec la tâche 13. Il devra aussi effacer un éventuel `data/{id}/.partial/`, laissé par un arrêt brutal pendant l'écriture.
- Taille : la limite exacte (300 Mo) s'applique à la copie de la vidéo. Le contrôle précoce sur `Content-Length` garde une marge de 64 Kio pour les autres champs du formulaire. Starlette reçoit tout le corps dans un fichier temporaire avant l'appel de la route : un envoi énorme occupe donc le disque temporaire avant le 413. C'est accepté pour un usage local.
- File d'attente : une analyse envoyée attend son tour sans occuper de thread (`anyio.CapacityLimiter(1)`), dans l'ordre d'arrivée ; les routes de suivi restent disponibles pendant une analyse.

**Précisions de la vidéo (T12, 2026-12-16)** :

- `GET /analyses/{id}/video` sert le fichier envoyé (`video/mp4` ou `video/quicktime`) quel que soit le statut : la vidéo existe dès l'envoi et reste après un échec, donc pas de 409.
- `Range` est géré par `FileResponse` de Starlette : 206 avec `Content-Range`, et **416** pour une plage hors du fichier (absent du tableau ci-dessus). 404 si l'id est inconnu ou malformé, ou si le fichier manque (« Vidéo introuvable »).

Les types TypeScript du front (`Analysis`, `Kpis`, `Series`, `Landmarks`) se déduisent de ce JSON, comme `BoardData` au sprint 1 du cours Web.

### 7.3 Modèle de données

```text
ANALYSES {
  id           TEXT      PK      -- UUID v7, généré par l'API
  status       TEXT              -- queued | processing | done | failed
  progress     REAL              -- 0 à 1, par étape (ajout T10, pour `progress` du contrat)
  created_at   DATETIME  INDEX   -- liste triée par date
  started_at   DATETIME
  finished_at  DATETIME
  video_path   TEXT              -- data/{id}/video.mp4, jamais le nom envoyé
  capture_fps  REAL              -- déclarée à l'envoi, prime sur file_fps (R8)
  file_fps     REAL              -- lue dans le fichier
  frames       INTEGER
  handedness   TEXT              -- right | left
  params       JSON              -- seuils de visibilité, de trou et d'appui, fenêtre de lissage
  kpis         JSON
  quality      JSON
  error        TEXT
}
```

Les séries vivent dans `data/{id}/landmarks.json` et `data/{id}/series.json`. Un seul index, sur `created_at`, car la liste est la seule requête filtrée : le cours rappelle qu'un index ralentit l'écriture.

### 7.4 Front : routes, composants et données

| Route | Page | Composants | Données (TanStack Query) |
| --- | --- | --- | --- |
| `/` | Déposer | `UploadForm` : fichier, cadence de capture, main forte | `useCreateAnalysis` : `useMutation` sur `POST /analyses`, puis navigation vers `/analyses/:id` |
| `/analyses/:id` | Analyse | `StatusBanner`, `QualitySummary`, `TurnTable`, `CursorReadout`, `MetricChart` × 3, `VideoOverlay` (S2) | `useAnalysis` : `useQuery` interrogé chaque seconde tant que le statut n'est pas final ; `useSeries` et `useLandmarks` une fois `done` |
| `/analyses` | Historique (Could) | `AnalysisList` | `useAnalyses` ; suppression par `useMutation`, puis invalidation de la liste |
| `*` | Introuvable | — | — |

**Réalisation T11 (2026-12-15)** :
- **Courbes** : SVG écrit à la main, sans bibliothèque de graphiques. Les fonctions de géométrie sont pures et testées dans `lib/chart.ts`.
  - Une valeur absente coupe la courbe (R2), les images interpolées sont hachurées (R1).
  - Les points bas sont en pointillés, les levers et poses du pied droit en marqueurs ; une bande par tour.
  - Les trois courbes partagent l'axe des temps et le curseur (souris ou flèches du clavier), avec une seule lecture des trois valeurs.
  - La fenêtre est centrée par défaut sur les tours, avec un bouton « toute la vidéo ».
  - Couleur de série : bleu de la palette de référence, validé ; les couleurs de statut sont réservées aux badges, toujours avec une icône et un libellé.
- **Tableau par tour** : il sert aussi de vue tabulaire des courbes, et sélectionner un tour le met en évidence sur les courbes.
- **Thème** : l'application est en thème clair ; les valeurs sombres des courbes sont prêtes (classe `.dark`).
- **État local** : seuls l'image sous le curseur et le tour sélectionné sont locaux. L'image sous le curseur est partagée avec la vidéo depuis T12.

**Réalisation T12 (2026-12-16)** : `VideoOverlay`, `useLandmarks`.
- **Conversion** : numéro d'image = `round(mediaTime × fileFps)` (`requestVideoFrameCallback`) ; aller à l'image `i` = `currentTime = (i + 0,5) / fileFps`. Le temps d'analyse reste `i / captureFps` (R8) : on ne passe jamais par `currentTime`.
- **Synchronisation** : le squelette (SVG, viewBox à la taille de l'image) dessine l'image réellement affichée. La lecture et les contrôles du lecteur fixent l'instant des courbes ; une courbe (souris, doigt, flèches) met la vidéo en pause et la cale sur l'image ; un survol pendant la lecture est ignoré.
- **Mesure locale** : sur 20 images tirées au hasard, Chromium affiche exactement l'image d'OpenCV pour Hindelang et la vidéo du club du 7 déc. Pour `reference-01`, dont la cadence n'est pas constante (une image de 60 ms), l'écart est d'une image avant ce trou, ce qui tient CA6 sans marge. Plus robuste, et non fait : écrire l'horodatage de chaque image dans `landmarks.json`.
- **Commandes** : « Image ◀ ▶ » et « Événement ◀ ▶ » (points bas, levers et poses du pied droit), étiquette « Pose du pied droit (T2) · dans 3 images » à moins de 50 ms réelles d'un événement.
- **Téléphone** : seuls la vidéo, l'étiquette et les valeurs restent collées en haut (M6 de la relecture T11 : appui au doigt, l'instant reste quand le doigt se lève).
- **Tests** : Playwright lit une vidéo synthétique (WebM fabriquée par OpenCV au lancement, jamais commitée), dont chaque image porte son numéro en code-barres ; les points sont synthétiques aussi.

Comme au sprint 1 du cours Web, les données descendent de la page vers les composants par props. Le seul état local est l'instant de lecture de la vidéo (`useState`), partagé entre `VideoOverlay` et les courbes pour surligner l'image courante (S2).

## 8. Tests, vie privée et exploitation

Les tests de calcul sont écrits avant le code, la vidéo ne quitte jamais la machine, et chaque analyse laisse une trace chiffrée dans les logs.

**Tests automatisés (pytest), écrits avant chaque fonction**

| Test | Donnée d'entrée | Résultat attendu |
| --- | --- | --- |
| Spline exacte | Polynôme de degré 3 avec un trou de 10 images | Erreur < 10⁻⁹ : les conditions « not-a-knot » reproduisent un polynôme de degré 3 |
| Trou trop long | Trou de 150 ms | Images vides, `reliable: false`, aucune valeur inventée |
| Vitesse | Cercle de 0,60 m à 2 tr/s, 120 images/s | 7,54 m/s à ± 1 % (CA8) |
| Avance du pied droit | Pied droit synthétique posé 40 ms avant le point bas, 240 images/s | 40 ms à ± 4 ms (CA9) |
| Rayon | Mains à 0,60 m du milieu des épaules | 0,60 m à ± 1 cm |
| Inversion gauche/droite | Côtés échangés sur 3 images | Séquence corrigée |
| Découpage | 2 moulinets puis 4 tours | 2 moulinets et 4 tours détectés |
| Erreurs d'API | Fichier absent, `.txt`, id inconnu, séries avant la fin | 400, 415, 404, 409 |
| Bout en bout | Vraie vidéo de 2 s | Statut `done`, synthèse présente |
| Cadence de capture | Ralenti à 240 images/s stocké à 30 images/s | Durées en secondes réelles (CA10) |

Pendant le cadrage, trois calculs ont été vérifiés en Python : la spline (erreur de 10⁻¹⁶ sur le polynôme), la vitesse (0,04 %) et le X-factor de l'option C1 (30,0° sur 4 tours). Côté front, les critères Given/When/Then se vérifient dans le navigateur ; Vitest peut couvrir l'arrêt du suivi au statut `done`. Depuis T11b, Playwright (Chromium seul, API simulée) les rejoue en tests de bout en bout (`make e2e`) et produit des captures des pages (`make screenshots`), relues par l'agent `ui-reviewer` ; rien de cela n'entre dans `make check`, la CI n'ayant pas de navigateur.

**Vie privée (partie 7.7 du cours)**

- Une vidéo identifie une personne : consentement écrit de l'athlète filmé, et de ses parents s'il est mineur.
- MediaPipe tourne sur la machine : aucune image ne part vers un service tiers.
- On ne stocke que la vidéo et ses séries ; aucun nom n'est demandé.
- `DELETE /analyses/{id}` efface tout, vidéo comprise (règle R6).
- Les vidéos trouvées en ligne servent à développer et tester, sans être republiées, avec leur source notée. Pour l'exposé, mieux vaut des vidéos du club, avec consentement.

**Sécurité, même en local**

- Taille contrôlée à l'envoi (413) ; type contrôlé, puis lecture d'essai par OpenCV avant traitement (415).
- Fichier enregistré sous un nom généré, jamais sous le nom envoyé, pour éviter les chemins piégés.
- CORS limité à l'origine du front.

**Observabilité** : un log JSON par étape et par analyse, avec l'id, la durée de l'étape, la part d'images fiables, le nombre de trous et le plus long. Écart (T10) : le log de fin donne la part d'images fiables, la part d'images interpolées et le plus long trou, mais pas le nombre de trous, que `summary.json` n'expose pas encore. Ces lignes alimentent les KPI techniques de la section 9.

**Docker Compose** : deux services, `api` (Python, MediaPipe) et `front` (Vite), plus un volume `data/`. Vérifier au sprint 0 que le paquet `mediapipe` s'installe dans l'image, surtout sur puce ARM ; sinon, lancer l'API dans un environnement virtuel.

**Développement avec l'IA (cours Web, jour 3)**

- `AGENTS.md` fixe trois règles : tests avant le code, aucune dépendance nouvelle sans justification, prompts de départ rangés dans `prompts/`.
- Chaque fonction de calcul part d'une mini-spec (entrée, sortie, cas d'échec, test) avant toute génération.
- Micro-prompts et relecture du diff après chaque pas ; toute proposition de Redis, de Celery ou de base NoSQL est refusée (section 7.1).

## 9. KPI du POK

Sept KPI disent si le POK a réussi ; chacun a une cible et une action prévue s'il se dégrade, sans quoi il ne serait pas actionnable. Avance du pied droit, durées, vitesse et rayon sont la sortie de l'app pour l'athlète ; ces KPI mesurent l'app elle-même.

| Famille | KPI | Cible | Si le chiffre se dégrade |
| --- | --- | --- | --- |
| Produit | Analyses abouties sur les lancers filmés selon le protocole | ≥ 9 sur 10 | Revoir le protocole de tournage (angle, distance, cadence) avant de toucher au code |
| Produit | Part d'images fiables par lancer, ni interpolées ni exclues | ≥ 85 % | Passer à 120 images/s ou changer l'angle de la caméra |
| Produit | L'entraîneuse et deux athlètes retrouvent seuls le tour où le pied droit se pose trop tard | 3 testeurs sur 3, sans aide | Annoter les courbes par tour, simplifier la page |
| Technique | Temps de traitement, p95 | < 2 min pour un lancer de 8 s à 240 images/s, modèle Heavy | Réduire l'entrée à 720p ; passer au modèle Full seulement si la cible n'est toujours pas tenue à 240 images/s |
| Technique | Erreur d'interpolation médiane (masquage artificiel, trous ≤ 100 ms) | ≤ 2 cm | Baisser le seuil de trou maximal, ou exclure les points interpolés des métriques de position. Mesure T09 à 100 ms : **non tenu** (poignets 6,6 cm, épaules 4,0 cm, pieds 2,6 cm) ; décision : poignets exclus de la vitesse et du rayon (section 6.3) |
| Technique | Temps de réponse de `POST /analyses`, hors envoi | < 2 s | Vérifier que rien de lourd ne tourne dans la requête |
| Technique | Écart entre poses du pied détectées et repérées à la main | ≤ 2 images, soit 8 ms à 240 images/s | Revoir les seuils de détection, ou filmer de côté |

## 10. Planning des 20 h

Les 20 h tiennent en quatre blocs, avec un go/no-go à la 3e heure : si MediaPipe ne suit pas l'athlète, on bascule sur le plan B avant d'écrire l'application.

| # | Bloc | Tâche | Estimé (h) | Réel (h) | Statut |
| --- | --- | --- | --- | --- | --- |
| 1 | Sprint 0 — Démarrage | Dépôt, squelettes API et front, Docker Compose, `AGENTS.md` | 0,5 | 0,5 | Fait |
| 2 | Sprint 0 — Démarrage | Filmer 3 lancers avec l'entraîneuse en journée, à 120-240 images/s, de côté ; sinon trouver des vidéos en ligne à cadence connue | 1 | 1 | Fait : 2 lancers à Luminy le 7 déc., 240 i/s, **dans l'axe, caméra au ras du sol** (et non de côté) ; plus Hindelang (240 i/s, en ligne) |
| 3 | Sprint 0 — Démarrage | Spike MediaPipe : part d'images visibles à travers le filet, pieds compris, temps de traitement, inversions ; go/no-go | 1 | 1 | Fait : go conditionnel (poignets sous le seuil de 70 % : au tournage, au moins un poignet visible sur ≥ 80 % des images à ± 0,1 s des points bas ; filet et niveau de caméra à vérifier aussi) |
| 4 | Sprint 1 — Pipeline | Pose 3D et détection des occlusions (M2) | 2 | 2 | Fait |
| 5 | Sprint 1 — Pipeline | Correction des inversions gauche/droite (S1) | 1 | 2 | Fait pour les échanges brutaux ; miroir face/dos reporté à la tâche 7 (rôle des pieds) |
| 6 | Sprint 1 — Pipeline | Interpolation par spline et marquage (M3) | 1 | 1,5 | Fait |
| 7 | Sprint 1 — Pipeline | Poses et levers du pied droit, points bas, métriques par tour (M4) | 2,5 | 4 | Fait (T07a à T07h, Jalon 1 `hammer analyze`) ; en attente de l'entraîneuse : levers (+3 à +9 images, H7), sens de rotation (H2), H1, H11, H12, H14 |
| 8 | Sprint 1 — Pipeline | Repérage manuel des appuis sur une vidéo, image par image | 0,5 | 0,5 | Fait (T08 : Hindelang, 2 passages ; puis validation et reference-01 en T09) |
| 9 | Sprint 1 — Pipeline | Validation : masquage artificiel, écart au repérage manuel, seuils finaux | 1 | 1,5 | Fait (T09, décisions du 2026-12-11 : seuils gelés, interpolation option (c)) ; levers non tenus (H7) |
| 9b | Sprint 1 — Hors estimation | T05b (inversions à 120 i/s), T06b, T07d (décision unique de tour, 4 relectures), T07e (R8 et R3 sur les appuis), T07f (vitesse et rayon), T07g (`hammer analyze`), T07h (ancrage H1) | 0 | inclus (lignes 5 à 7) | Fait ; c'est le dépassement du sprint 1 |
| 10 | Sprint 2 — Application | API, tâche de fond, SQLite, cadence de capture, codes d'erreur (M1) | 2,5 | 0,5 | Fait (T10) : `POST`, suivi, liste, séries et points ; vidéo et suppression avec les tâches 12 et 13 |
| 11 | Sprint 2 — Application | Page de résultats : tableau par tour et courbes (M5) | 3 | 1 | Fait (T11) : dépôt, suivi, tableau par tour, 3 courbes synchronisées ; rendu visuel à vérifier dans le navigateur |
| 11b | Sprint 2 — Application | Outillage : captures Playwright, tests de bout en bout, agent `ui-reviewer` | 1 | 1,5 | Fait (T11b) : `make e2e`, `make screenshots`, première relecture visuelle de T11 (constats dans la fiche T11b) |
| 11c | Sprint 2 — Application | Corrections visuelles de T11 : les 7 constats « tout de suite » de la relecture `ui-reviewer` (H1 à H3, M1 à M4) | 1 | 1,5 | Fait (T11c) : « Confiance » en 2e colonne et avance du pied droit en 3e, 1re colonne collante, courbes à l'échelle de l'écran (texte à 12 px sur téléphone), hachures d'au moins 6 px, `fg.error` à 8,37:1, consigne en cas d'échec, lien « Analyser un autre lancer » en bouton |
| 12 | Sprint 2 — Application | Vidéo avec squelette, poses du pied et points bas (S2) | 1,5 | 3,5 | Fait (T12) : route `/video` (206), squelette synchronisé à 1 image près (CA6), points interpolés en tirets orange, instant partagé avec les courbes, pas à pas par image et par événement, M6 ; périmètre complet validé (environ 3 h prévues) |
| 13 | Sprint 2 — Application | Suppression d'une analyse (S3) | 0,5 | 0 | Coupée (Should) le 2026-12-16 pour préparer l'exposé : CA7 non tenu, `DELETE` absent |
| 14 | Clôture | Recette des 10 critères d'acceptance | 0,5 | 0,5 | Fait sur les tests (§4, recette T14) : 9 critères tenus, CA6 sans marge sur `reference-01`, CA7 coupé ; essai manuel `make dev` sur `reference-01` validé le 2026-12-16 |
| 15 | Clôture | Exposé : support, démo en direct et vidéo de secours | 1 | en cours | En cours |
| 16 | Clôture | Rétrospective et README | 0,5 | 0,5 | Fait : `README.md` (démarrer, CLI de secours, limites, rétrospective) |

Total : 2,5 h de démarrage, 8 h de pipeline, 9,5 h d'application (dont 2 h ajoutées au sprint 2 : l'outillage, ligne 11b, et les corrections visuelles, ligne 11c) et 2 h de clôture, soit 22 h.

Réel estimé : 23 h hors exposé (tâche 15, en cours), soit 2,5 h de démarrage, 11,5 h de
pipeline (lignes 4 à 9, sous-tâches comprises), 8 h d'application et 1 h de clôture. Prévu : 22 h, soit 21,5 h sans la tâche 13 (coupée).
*Heures réelles estimées d'après les créneaux de commits (`git log`), arrondies à la demi-heure.*

**Point au 2026-12-15 (fin du sprint 1)** : le Jalon 1 est atteint (`uv run python -m hammer analyze lancer.mp4 --capture-fps 240` écrit `summary.json`, `series.json`, `landmarks.json` et `curves.png` dans `data/<id>/`). La colonne « Réel (h) » est **à compléter par l'étudiant** (les dates de commit ne donnent pas les heures). Le pipeline a largement dépassé ses 8 h : la ligne 9b regroupe les tickets nés des relectures et de la validation (T05b, T06b, T07d à T07h), non estimés. **Coupes proposées au sprint 2**, dans l'ordre prévu par le tableau des risques : S3 (suppression d'une analyse, tâche 13) d'abord, puis S2 (vidéo avec squelette, tâche 12) si le retard dépasse 2 h ; le MVP garde M1 (API) et M5 (tableau par tour et courbes). La validation (tâches 8 et 9) est faite et n'est pas coupée. Les réponses de l'entraîneuse (questions 1 à 11 du registre, priorité H1, H12, H14, H11) peuvent encore changer le découpage en tours, sans changer l'architecture.

- **Jalon 1, fin du sprint 1** : `python -m hammer analyze lancer.mp4` produit la synthèse en JSON et les courbes. Le parcours Do-IT prévoit 3 ou 4 jalons par temps pour présenter ses POK à la promotion ([syllabus](https://syllabus.centrale-med.fr/plugins/odf-web/odf/_content/course-parcours-do-it-developpement-et-organisation-en-it-2-fr-fr-fr/Parcours%20DO-IT%20_%20D%C3%A9veloppement%20et%20Organisation%20en%20IT.pdf)).
- **Jalon 2, fin du sprint 2** : démo de bout en bout dans le navigateur.
- **Git** : une branche par sprint (`nom/sprint0`, `nom/sprint1`…), comme dans le cours Web, et un commit par tâche.
- **Si le temps manque** : couper S3, puis S2. La validation (tâches 8 et 9) ne se coupe pas : c'est elle qui prouve l'interpolation et le timing.

## 11. Risques et plans B

Le risque principal est la qualité de la pose sur un athlète qui tourne vite. Il est testé dès la 3e heure, avant toute ligne d'application. Le second est matériel : il faut une caméra à 120-240 images/s.

| Risque | Signal d'alerte | Plan B |
| --- | --- | --- |
| Pas de caméra à 120-240 images/s sous la main | Matériel | Mode ralenti d'un téléphone récent, le tien ou celui d'un coéquipier ; sinon des vidéos en ligne dont la cadence de capture est indiquée |
| Ralenti exporté à 30 images/s | Durées de tour de plusieurs secondes | Cadence de capture déclarée à l'envoi (règle R8) |
| MediaPipe perd l'athlète ou inverse gauche et droite à chaque tour | Spike : moins de 70 % d'images visibles sur poignets, épaules, hanches et pieds | Correction par continuité (S1), puis un autre angle ; en dernier recours, un modèle 2D (YOLO-pose, RTMPose), le timing des appuis restant mesurable |
| MediaPipe met l'athlète en miroir face/dos : squelette cohérent, gauche et droite échangés sur tout le corps, sans saut | T05 : aucun échange détecté alors que le spike voit les pieds inversés (Tokyo, images 85 à 135) ; visibilité du nez à 1,0 de dos | Identifier le pied droit par son rôle : chez un droitier, le pied gauche pivote au sol, le droit se lève et se repose à chaque tour (mouvement vertical, insensible au miroir), avec le repérage des appuis (tâche 7) |
| Filet devant l'objectif | Visibilité basse, squelette instable | Mise au point verrouillée sur l'athlète ; comparer vue de côté et vue de derrière au spike |
| Lumière : nuit vers 17 h en novembre | Ralenti sombre et bruité | Filmer en journée, en pleine lumière |
| Flou de bougé | Visibilité basse sur les poignets aux vitesses élevées | Ralenti à 240 images/s, obturation rapide |
| Vidéos sous 120 images/s | Cadence de capture déclarée | Accepter, timing marqué « imprécis » (règle R9) |
| Traitement trop long | p95 supérieur à 2 min pour un lancer de 8 s à 240 images/s | Entrée en 720p, puis modèle Full si la cible n'est toujours pas tenue |
| Paquet `mediapipe` indisponible pour l'architecture de l'image Docker | Échec du build | API dans un environnement virtuel, front seul dans Docker |
| Plusieurs personnes dans le champ | Le squelette saute d'une personne à l'autre | Recadrer sur le cercle avant l'inférence |
| Dépassement des 20 h | Plus de 2 h de retard à la fin du sprint 1 | Couper S3, puis S2 |

**Sécurité pendant le tournage** : filmer depuis l'extérieur de la cage, derrière le filet et à 2 ou 3 m de lui, car il se déforme à l'impact ; jamais dans le secteur de chute ni face à l'ouverture de la cage (entraîneuse).

## 12. Questions et réponses

L'entraîneuse a répondu à cinq questions sur six, et ses réponses ont réordonné les métriques. Restent sa disponibilité pour tester l'app et le périmètre à valider avec le tuteur.

**Entretien avec l'entraîneuse, 6 novembre 2026**

| Question | Sa réponse | Ce que ça change dans la fiche |
| --- | --- | --- |
| Ce qu'elle corrige le plus souvent | Elle lit le lancer dans l'ordre : moulinets, entrée, double appui, final. La correction la plus fréquente : le pied droit posé trop tard par rapport au point bas, qui met le lanceur « derrière le marteau » | Nouvelle métrique prioritaire, l'avance du pied droit (6.1, M4) |
| Le rayon | La distance de l'axe à la boule, bras, épaules et câble compris ; « perdre du rayon », c'est plier les bras ou tirer avec | Rayon redéfini, pertes de rayon signalées (6.4) ; le sens mécanique √(I/m) est abandonné |
| Hanches et épaules | Central, mais on dit « devancer le marteau » ; l'angle est peu fiable avec une seule caméra, et le pied droit en dit l'essentiel | X-factor en option exploratoire (C1, 6.5) |
| Un seul chiffre par tour | La vitesse de la boule en fin de tour, en hausse à chaque tour ; à défaut, la durée du double appui | Durées des appuis et des tours (6.2), vitesse des mains (6.3), vitesse de la boule en option (C2, C3) |
| Filmer | 120 à 240 images/s ; trépied à hauteur de hanche, mise au point et exposition verrouillées ; hors de la cage, à 2 ou 3 m du filet ; de côté pour les appuis, de derrière pour les tours ; en journée. Le cercle de 2,135 m sert d'échelle. Pas de caméra à 120-240 images/s disponible pour l'instant | Exigences d'entrée (section 2), règles R8 et R9, calibration en option (C4), risques (section 11) |
| Tester l'app à la fin, consentement des athlètes | Pas encore de réponse | À redemander avant le tournage |

**Après le tournage du 7 décembre 2026 à Luminy** (réponses transmises par l'étudiant le 8 décembre 2026)

| Question | Réponse | Ce que ça change dans la fiche |
| --- | --- | --- |
| Une caméra au ras du sol, à l'arrière du cercle, dans l'axe du lancer, suffit-elle pour juger les appuis du pied droit ? | Oui. Ce qui compte : voir les poignets et les pieds **à partir du premier tour** ; pendant les moulinets, peu importe | Le critère de tournage (pieds et au moins un poignet ≥ 80 % des images) se mesure à partir du premier tour, pas sur toute la vidéo ; la frontière moulinet / premier tour reste à fixer (question de H6, `docs/hypotheses-metier.md`). Vue de côté non obligatoire pour les appuis (déduit de sa réponse). **À reporter** : section 2 (caméra « à hauteur de hanche, de côté »), KPI « images fiables » de la section 9 (≥ 85 % « par lancer » : à partir du 1er tour ?) |
| Ce placement (aucun filet visible entre la caméra et l'athlète) respecte-t-il la sécurité ? | Oui | Placement accepté pour les prochains tournages ; la visibilité à travers le filet reste non testée. **À reporter** : consigne de sécurité de la section 11 (« derrière le filet ») |

**Hypothèses à faire valider** : les suppositions métier prises en cours de route (rôle des pieds, point bas, écart des pieds…) et les questions à poser sont tenues dans `docs/hypotheses-metier.md`.

**À ton tuteur : le périmètre**

- [ ] **Notion mise en œuvre** : l'architecture web et la méthode de System design comptent-elles comme la notion du POK, la vision par ordinateur restant le domaine d'application ? Sinon, faut-il d'abord un MON sur l'estimation de pose ?
- [ ] **Seul ou en binôme** : en binôme, l'un prend le pipeline, l'autre le front, avec un contrat d'API figé au sprint 0.
- [ ] **Exposé** : quelle durée, et la démo en direct est-elle acceptée, ou faut-il une vidéo ?

## Sources

- [Rotation of the hammer and performance in hammer throwing](https://www.frontiersin.org/journals/bioengineering-and-biotechnology/articles/10.3389/fbioe.2024.1449465/full), Frontiers in Bioengineering and Biotechnology, 2024 : durées d'appui par tour, rayon du marteau, protocole vidéo.
- [Hammer throw, Brian Mac Sports Coach](https://brianmac.co.uk/hammer/index.htm) : vitesses de lâcher aux Mondiaux 2011 (Isele et al., 2012), nombre de tours, diamètre du cercle.
- [Pose landmark detection guide for Web, Google AI Edge](https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker/web_js) : sorties, `visibility`, coordonnées monde.
- [Pose landmark detection guide, Google AI Edge](https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker/index) : modèles Lite, Full et Heavy, numéros des 33 points.
- [scipy.interpolate.CubicSpline, SciPy](https://docs.scipy.org/doc/scipy-1.9.1/reference/generated/scipy.interpolate.CubicSpline.html) : conditions aux limites, limite sur le cercle.
- [Joyce, Burnett et Ball, Methodological considerations for the 3D measurement of the X-factor](https://people.stfx.ca/smackenz/Courses/DirectedStudy/Articles/Joyce%202010%20Methodological%20considerations%20for%20the%203D%20measurement%20of%20the%20X-factor.pdf), Sports Biomechanics, 2010 : définition et calcul du X-factor.
- [Parcours Do-IT, syllabus Centrale Méditerranée](https://syllabus.centrale-med.fr/plugins/odf-web/odf/_content/course-parcours-do-it-developpement-et-organisation-en-it-2-fr-fr-fr/Parcours%20DO-IT%20_%20D%C3%A9veloppement%20et%20Organisation%20en%20IT.pdf) : POK, MON et jalons.
- Supports de cours fournis : Extended System Design (Adèle Bourgeix) et WEB Front 101, jours 1 à 3 (Matthieu Bouxin).
- Simulation de cadrage : script `sim_spline.py` (NumPy 2.5, SciPy 1.18), joint à la conversation.

* Entretien avec l'entraîneuse, 6 novembre 2026 : priorités, définition du rayon, protocole de tournage (section 12).
