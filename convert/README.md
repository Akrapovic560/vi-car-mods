# Mettre une voiture GTA V dans GTA VI

```powershell
.\install.ps1 -Mod "chemin\vers\le-mod.zip" -Model m3g80
```

Il faut : GTA VI « Xbox 1.0.2.1 » avec VODKA 0.7.3, Git, Python 3, Rust, les Build Tools C++ de
Visual Studio et le SDK Windows. Le jeu fermé. `.\install.ps1 -Uninstall` remet tout comme avant.

## Ce que fait le script

1. **Convertit la voiture** (`gta5_to_elegy.py`) : lit le `.yft` du mod, classe chaque triangle
   (peinture, vitres, feux, habitacle, moteur...), le met à l'échelle de l'Elegy '90 et l'écrit dans
   les blocs de géométrie de celle-ci. `levels.rpf` est seulement lu.
2. **Compile VODKA** avec le remplacement de lectures de VIda LARP (`vodka/rpf-patch.diff`).
3. **Installe** ce `vodka.exe` (l'original est gardé sous `vodka.exe.original`) et le pack dans
   `VODKA\cars\`.

Le rendu hors du jeu : `python render.py <pack> <VIda-R34\tools> image.png`.

## Limites

- **Toutes les Elegy** du jeu prennent l'apparence de la voiture, même dans la circulation.
- **Une seule voiture** à la fois.
- **Pas les textures du mod** : matériaux de GTA VI, couleur de peinture choisie par le jeu, pas de logos.
- Roues, pneus, physique, son et plaque sont ceux de l'Elegy. Deux portes seulement s'animent.
- Portes, capot et coffre peuvent mal s'animer : leurs charnières sont celles de l'Elegy.
- Le mod doit fournir des `.yft` libres (dossier FiveM, par exemple), pas seulement un `dlc.rpf`.
- Testé avec la M3 G80 d'ElioMinati. Une autre voiture peut demander des retouches.
- Une mise à jour de VODKA remplace `vodka.exe` : relance le script (il faut alors adapter `$VodkaTag`).

## Si la voiture n'apparaît pas

Au lancement, le journal de VODKA doit contenir `LARP_RPF_PATCH: reads the manifest names are replaced`,
puis des `read replaced` quand une Elegy se charge.
