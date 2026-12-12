# Alien Luminosité 👽

Régler les lumières d'un Alienware en **3 sections**, sans se casser la tête :

- 🔴 **Barre avant** (le U lumineux)
- 🌀 **Fan**
- 👽 **Extraterrestre** (le bouton Power)

Tu cliques sur une couleur et elle s'applique. C'est tout.

Testé sur un Alienware Aurora ACT1250 (Windows 11).

## Ce qu'il faut

1. **Python 3** (aucune bibliothèque à installer).
2. **AlienFX Tools**, qui fournit `alienfx-cli.exe` :

   ```powershell
   winget install --id T-Troll.AlienFXTools
   ```

## Utilisation

1. Ferme **AlienFX Control** s'il est ouvert (sinon les deux se battent pour les lumières).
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

Les lumières sont pilotées par `alienfx-cli` du projet
[AlienFX Tools](https://github.com/T-Troll/alienfx-tools) de T-Troll.

Produit du Québec ⚜️
