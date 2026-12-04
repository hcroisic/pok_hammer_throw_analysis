Tâche 3 : spike MediaPipe, en mode tuteur. Je veux écrire moi-même un script jetable
apps/api/scripts/spike_pose.py (hors de pipeline/) qui, sur data/videos/tokyo2020-qualif.mp4
(25 i/s, temps réel) :
1. lance le Pose Landmarker (modèle Heavy, mode VIDEO) image par image ;
2. mesure le temps de calcul par image ;
3. calcule, pour les chevilles, talons et pointes de pied (27 à 32) et les poignets (15, 16),
   le pourcentage d'images où visibility >= 0,5 ;
4. écrit data/videos/tokyo2020-qualif_squelette.mp4 avec le squelette dessiné,
   pour repérer les inversions gauche/droite.
Commence par m'expliquer l'API (téléchargement du modèle .task, création du landmarker,
timestamps en mode VIDEO), puis laisse-moi écrire le code. Corrige-moi quand je bloque.
