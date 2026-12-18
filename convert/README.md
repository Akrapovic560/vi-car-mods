# Mettre un véhicule GTA V dans GTA VI

```powershell
.\install.ps1 -Mod "chemin\vers\le-mod.zip" -Model m3g80          # voiture, sur l'Elegy '90
.\install.ps1 -Mod "chemin\vers\le-mod.7z"  -Model 25xadv750      # moto, sur la Manchez
```

Il faut : GTA VI « Xbox 1.0.2.1 » avec VODKA 0.7.3, Git, Python 3, Rust, les Build Tools C++ de
Visual Studio et le SDK Windows (et 7-Zip pour un mod en `.7z`). Le jeu fermé.

Chaque pack va dans son dossier, `VODKA\cars\<modele>\` ; le script écrit `VODKA\cars\patches.txt`, la
liste de tous les packs installés, que lit l'émulateur. `.\install.ps1 -Remove <modele>` retire un pack,
`.\install.ps1 -Uninstall` remet tout comme avant. Un autre modèle que ceux du menu : ajoute
`-Replace elegy` (voiture) ou `-Replace manchez` (moto).

## Ce que fait le script

1. **Convertit le véhicule**. `levels.rpf` est seulement lu.
   - Voiture (`gta5_to_elegy.py`) : lit le `.yft` du mod, classe chaque triangle (peinture, vitres, feux,
     habitacle, moteur...), le met à l'échelle de l'Elegy '90 et l'écrit dans les blocs de celle-ci.
   - Moto (`gta5_to_manchez.py`) : lit le mod (`dlc.rpf`, dossier, `.zip` ou `.7z` ; `rpf7.py` et
     `gta5.py` lisent les archives et le `.yft`), pose la moto **à sa taille réelle** sur la Manchez
     (essieux à la même hauteur), dessine **ses propres roues** à la place de celles du jeu, place l'axe
     de direction, le pivot du bras oscillant, les feux et la selle passager sur ceux de la moto
     (`host6.py` modifie les trois copies du squelette), et remplit les trois niveaux de détail.
     Phare, feu de jour et clignotants avant sont rattachés au châssis : comme sur le X-ADV, ils restent
     dans le carénage quand le guidon tourne. Chaque pièce prend un matériau du jeu d'après sa texture
     (pneus en noir mat : le « caoutchouc » du jeu brille comme du chrome sur la Manchez ; fourche dorée, chrome, disques, catadioptres orange et rouges, écran noir
     brillant), pris sur un sommet du même dessin de la Manchez : un même numéro de matériau ne rend pas
     pareil d'un dessin à l'autre. La bulle a un verre neutre ; chaque optique a le verre de son feu (elle
     s'éclaire avec lui), les catadioptres gardent leur teinte sans s'allumer.
   - Finesse : un dessin de GTA VI tient au plus 65 535 sommets pour plus de 400 000 triangles dans le mod.
     Les triangles jamais vus de l'extérieur (`visibility.py` : la moto regardée de 160 directions, guidon
     droit et braqué) sont retirés, puis les triangles restants sont répartis par la forme : toutes les
     pièces simplifiées ensemble disent où ils comptent (pneus, jantes, arêtes du carénage), chaque pièce
     garde un minimum et les pneus au moins 40 % des leurs.
2. **Compile VODKA** avec le remplacement de lectures de VIda LARP (`vodka/rpf-patch.diff`).
3. **Installe** ce `vodka.exe` (l'original est gardé sous `vodka.exe.original`) et le pack.

Rendus hors du jeu :
`python render.py <pack> <VIda-R34\tools> image.png` (voiture) et
`python render_bike.py <pack> <VIda-R34\tools> image.png [braquage en degres]` (moto).

## Limites

- **Tous** les véhicules du modèle remplacé (Elegy, Manchez) prennent la nouvelle apparence, même
  dans la circulation. Un seul pack par modèle du jeu.
- **Pas les textures du mod** : matériaux de GTA VI (noir mat, chrome, caoutchouc, peinture...),
  couleur de peinture choisie par le jeu, pas de logos. Le X-ADV a une plaque nue (la Manchez n'en a pas).
- Physique, son et animations du pilote sont ceux du véhicule remplacé.
- Voiture : roues et pneus de l'Elegy ; deux portes seulement s'animent, avec les charnières de l'Elegy.
- Moto : la position du pilote est celle de la Manchez (moto de cross). Assise et poignées tombent à
  2-3 cm près sur le X-ADV, mais les pieds descendent vers des cale-pieds de cross, plus bas que le
  plancher du X-ADV. Les pneus sont agrandis de 10 % (avant) et 8 % (arrière) pour toucher le sol avec
  la physique de la Manchez. La béquille n'est pas animée : celle du mod fait partie du châssis.
- Testé avec la M3 G80 d'ElioMinati et le X-ADV 750 2025. Un autre véhicule peut demander des retouches.
- Une mise à jour de VODKA remplace `vodka.exe` : relance le script (il faut alors adapter `$VodkaTag`).

## Si le véhicule n'apparaît pas

Au lancement, le journal de VODKA doit contenir `LARP_RPF_PATCH: reads the manifest names are replaced`,
puis des `read replaced` quand le véhicule se charge.
