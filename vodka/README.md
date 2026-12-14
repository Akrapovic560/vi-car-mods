# Correctif VODKA : remplacement de lectures

`rpf-patch.diff` s'applique sur [VODKA v0.7.3](https://github.com/skuza-oss/vodka). Il reprend le module
`rpf_patch` de VIda LARP 1.3 : quand le jeu lit un bloc nommé dans `patches.txt` (variable
`LARP_RPF_PATCH`, sinon `cars\patches.txt` à côté de `vodka.exe`), le fichier de remplacement est servi.
Les archives du jeu ne sont pas modifiées.

VODKA et VIda LARP sont sous **GPL-3.0** : ce correctif l'est aussi (voir [LICENSE](LICENSE)). Le reste
du dépôt est sous MIT. `install.ps1` le compile sur ta machine ; aucun binaire de VODKA n'est distribué ici.
