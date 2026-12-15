J'ai ajouté deux vidéos de moi à l'entraînement, filmées le 7 décembre 2026 à Luminy
avec mon Pixel 10a en ralenti (vérifie si c'est 1/8x = 240 i/s ou 1/4x = 120 i/s).
Trouve-les dans data/videos/ et dis-moi si l'une peut devenir la vidéo de référence.

Pour chaque vidéo :
1. hammer info avec la bonne --capture-fps : images, cadence du fichier, durée réelle
   (un lancer dure environ 4 à 8 s en réel).
2. Le script de spike (apps/api/scripts/spike_pose.py) : % d'images avec visibility >= 0,5
   pour pieds (27 à 32) et poignets (15, 16), temps par image, inversions gauche/droite
   avec les numéros d'images.
3. Netteté : extrais quelques images au moment où le pied droit se pose et dis-moi
   si la chaussure est nette ou floue.
4. Cadrage : corps entier et cercle entier dans l'image, caméra fixe, vue de côté.

Critères pour la vidéo de référence : au moins 120 i/s, pieds ET poignets visibles
sur au moins 80 % des images, pieds nets aux appuis, cible de temps tenue
(un lancer de 8 s à 240 i/s analysé en moins de 2 min).

Ensuite :
- Montre-moi un tableau comparatif des deux vidéos et ta recommandation.
- Ajoute-les dans docs/videos.md (source : moi, Luminy, 7 décembre 2026, cadence,
  accord : moi-même, usage).
- Mets à jour le journal, puis renomme la vidéo retenue en data/videos/reference-01.mp4.
- Ne touche pas à pipeline/ et ne committe aucune vidéo.
Commence par un plan.
