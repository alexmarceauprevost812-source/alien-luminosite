# Alien Luminosité 👽

Régler les lumières d'un Alienware en **3 sections**, sans se casser la tête :

- 🔴 **Barre avant** (le U lumineux)
- 🌀 **Fan**
- 👽 **Extraterrestre** (le bouton Power)

Tu cliques sur une couleur et elle s'applique. C'est tout.

Testé sur un Alienware Aurora ACT1250 (Windows 11).

## Ce qu'il faut

Seulement **Python 3**. Aucune bibliothèque à installer, aucun logiciel Dell ou
AlienFX requis : l'app parle directement au contrôleur de lumières du boîtier
(AW-ELC, USB `187c:0550`).

## Utilisation

1. Ferme **AlienFX Control** et **Alienware Command Center** s'ils sont ouverts (sinon ils se battent pour les lumières).
2. Double-clique sur **`lancer.bat`** (ou lance `python alien_luminosite.py`).
3. Clique sur une couleur dans chaque section.

### Mode test

Chaque boîtier numérote ses lumières à sa façon. Le bouton **Mode test** allume
les lumières une par une en vert : tu regardes ce qui s'allume et tu cliques sur
la bonne section. C'est à faire une seule fois; c'est enregistré dans `config.json`.

### Garder les couleurs après un redémarrage

Coche **« Remettre mes couleurs au démarrage de Windows »**. On peut aussi lancer :

```powershell
python alien_luminosite.py --appliquer
```

## À venir

- Animations (respiration, changement de couleur, vague)
- Réglage de la luminosité

## Crédits

Le protocole du contrôleur AW-ELC a été documenté par les projets
[OpenRGB](https://openrgb.org), [AlienFX Tools](https://github.com/T-Troll/alienfx-tools)
et [alien-lights](https://github.com/JakeLaney/alien-lights). Merci à eux.

Produit du Québec ⚜️
