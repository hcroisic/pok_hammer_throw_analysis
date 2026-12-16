On attaque le ticket T12, « Vidéo avec squelette, poses du pied et points bas » (S2, tâche 12 du §10, budget 1,5 h), en mode PRODUIRE, sur la branche `hcroisic/sprint2`. Le dernier commit est `b27a8da` ; T11, T11b et T11c sont commités.

Contexte à lire avant tout :
- cadrage : S2, UC4 et CA6 (le squelette suit l'athlète avec au plus 1 image de décalage ; points interpolés distingués), §7.2 (`GET /analyses/{id}/landmarks`, déjà en place depuis T10 ; `GET /analyses/{id}/video` avec l'en-tête `Range` : 200, 206, 404, à ajouter) et §7.4 (`VideoOverlay`, `useLandmarks`, instant courant partagé entre la vidéo et les courbes) ;
- `.scratch/T11c-corrections-visuelles.md` (dernier état du front) et, dans `.scratch/T11b-captures-playwright-ui-reviewer.md`, la liste « À reporter en T12 ou dans la passe design ». Ne prends dans T12 que ce qui touche la vidéo ou le curseur partagé (M6 sans doute) ; le reste va à la passe design.

Points d'attention :
- Synchronisation : le temps d'analyse est numéro d'image / `capture_fps` (R8), jamais la cadence du fichier. Un ralenti à 240 i/s exporté à 30 i/s se lit 8 fois plus lentement : explique-moi la conversion `currentTime` ↔ numéro d'image avant de la coder.
- CA6 demande les points interpolés « en orange », alors que les courbes réservent les couleurs de statut aux statuts (skill dataviz) : propose une solution cohérente avec R1.
- Vie privée : aucune vidéo dans le dépôt, et les fixtures Playwright ne contiennent que des nombres. Propose une façon de tester et de capturer `VideoOverlay` sans vidéo réelle commitée, et fais-la-moi valider.
- `hammer.api` ne fait qu'orchestrer ; `src/hammer/pipeline/` reste en mode APPRENDRE et n'a pas à changer.
- Si tu dois t'isoler dans un worktree, pars de `hcroisic/sprint2` (et non de `main`) ; à la fin, sors du worktree pour avancer `hcroisic/sprint2` en avance rapide.

Méthode (comme pour T11c) :
- Fiche `.scratch/T12-video-squelette.md` d'abord, puis propose-moi le plan avant de coder (plus de 3 fichiers).
- Pour chaque comportement, un test rouge d'abord : pytest pour la route `/video` (200, 206 avec `Range`, 404), Vitest avec `renderHtml`, ou Playwright si ça ne se voit que dans un navigateur.
- Mets à jour la ligne 12 du §10 du cadrage.
- Vérification finale :
  - `make check` (doit rester sans navigateur), puis `make e2e` ;
  - `make screenshots`, et regarde toi-même au moins les états avec la vidéo, en 1280 et 390 ;
  - le sous-agent `code-reviewer` sur le diff ;
  - le sous-agent `ui-reviewer` sur les nouvelles captures.
- Fais toi-même le commit, un seul pour T12, sans ligne de co-auteur, et sans pousser.
