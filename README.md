# VI Car Mods

Appuie sur **F3** dans GTA VI, clique sur une voiture : tu es au volant, moteur allumé.
Solo uniquement, écrit en Rust.

![Menu](docs/menu.png)

*Image dessinée par le code du menu sur un fond uni, ce n'est pas une capture du jeu.*

## La voiture

| Dans le menu | Modèle créé par le jeu | Apparence |
|---|---|---|
| BMW M3 G80 | Elegy (1990) | BMW M3 G80, avec le pack installé |

GTA VI n'a pas de véhicules « add-on » : la M3 **remplace l'apparence de l'Elegy**. Sans le pack, le menu
fait apparaître l'Elegy d'origine.

![La M3 convertie](docs/m3.png)

*Rendu hors du jeu de la géométrie convertie. Les couleurs et les roues ne sont pas celles du jeu.*

**Pas encore vérifié en jeu** : la conversion et le remplacement de lectures sont testés hors du jeu.

## Installer la M3

Jeu fermé, avec VODKA 0.7.3, Git, Python 3, Rust, les Build Tools C++ et le SDK Windows :

1. Télécharge le [mod M3 G80](https://www.gta5-mods.com/vehicles/bmw-m3-g80-2022-add-on-tuning-lods-fivem-debadged-replace-eliominati).
2. Clone ce dépôt, puis lance :

```powershell
git clone https://github.com/Akrapovic560/vi-car-mods
cd vi-car-mods
.\install.ps1 -Mod "chemin\vers\le-mod.zip" -Model m3g80
```

Le script convertit le mod, compile VODKA avec le remplacement de lectures et installe le tout (l'ancien
`vodka.exe` est gardé). `.\install.ps1 -Uninstall` annule. Détails et limites : [convert/README.md](convert/README.md).

## Ce qu'il faut

- Ta propre copie de GTA VI sur un PC Windows 10/11 (64 bits), **en solo, hors ligne**.
- [ViceHook](https://github.com/ACDevkit/Kerosene) déjà chargé par le jeu.
- Développé pour ViceHook 0.3.2 et la version « Xbox Series 1.0.2.1 » du jeu.

## Installer le menu

1. Ouvre la [dernière release](https://github.com/Akrapovic560/vi-car-mods/releases/latest) et télécharge
   `vi-car-mods-launcher.exe`.
2. Mets-le dans un dossier à toi (pas dans Program Files).
3. Lance le jeu, puis le launcher. La première fois, il télécharge `vi_car_mods.dll` à côté de lui,
   attend le jeu (`vodka.exe`) et ViceHook, puis injecte tout seul.
   Autre nom de processus : `vi-car-mods-launcher.exe monjeu.exe`.

Windows SmartScreen ou l'antivirus peut te prévenir : le launcher n'est pas signé et injecte une DLL
dans un autre processus. Le code est ici et les releases sont construites par
[GitHub Actions](.github/workflows/build.yml).

## Utiliser

| Action | Commande |
|---|---|
| Ouvrir ou fermer le menu | **F3** |
| Choisir | Souris, ou flèches haut et bas |
| Monter dans la voiture | Clic gauche, ou **Entrée** |
| Fermer | **Retour**, **Échap** ou clic en dehors |

À pied, la voiture apparaît sur toi. Si tu conduis déjà, elle apparaît 6 m devant.

Si [VI Context Menu](https://github.com/Akrapovic560/vi-context-menu) est injecté avant, la caméra peut
bouger avec la souris pendant que ce menu est ouvert.

## Mettre à jour

Le launcher signale les nouvelles versions. Clique sur **Mettre à jour** : il télécharge la release,
vérifie les fichiers avec `SHA256SUMS`, les remplace, réinjecte et redémarre.

## Désinstaller

**Éjecter**, supprime le dossier, puis `%APPDATA%\vi_car_mods` (le journal).

## Problèmes

| Problème | Solution |
|---|---|
| « ViceHook.dll n'est pas chargé » | Installe ViceHook et relance le jeu. |
| « accès au jeu refusé » | Lance le launcher avec les mêmes droits que le jeu. |
| Rien à l'écran | Joue en fenêtré ou sans bordure, jeu au premier plan. |
| Plantage | Joins `%APPDATA%\vi_car_mods\menu.log` à une issue. |

## Développer

```
cargo test --release
cargo build --release
```

Ajouter une voiture : une ligne dans [data/cars.txt](data/cars.txt).

Publier une mise à jour : augmente `version` dans `Cargo.toml`, lance `cargo build` (pour
`Cargo.lock`), committe, puis pousse un tag `vX.Y.Z`. Actions teste, construit et publie la release.

## Licence

[MIT](LICENSE). Crédits dans [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md). Projet sans lien avec
Rockstar Games, Take-Two Interactive ou BMW.
