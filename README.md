# Alien Luminosité 👽

Régler les lumières d'un Alienware en **3 sections**, sans se casser la tête :

- 🔴 **Barre avant** (le U lumineux)
- 🌀 **Fan**
- 👽 **Extraterrestre** (le bouton Power)

Tu cliques sur une couleur et elle s'applique. C'est tout.

Testé sur un Alienware Aurora ACT1250 (Windows 11).

## Installer (le plus simple)

Télécharge **AlienLuminosite-Installateur.exe** dans la page [Releases](https://github.com/alexmarceauprevost812-source/alien-luminosite/releases) et double-clique dessus. Pas besoin de Python.

Windows affiche « Windows a protégé votre ordinateur » parce que le programme n'est pas signé : clique **Informations complémentaires**, puis **Exécuter quand même**.

## Effets en direct (version 1.4)

Deux effets vivent tant que l'app est ouverte :

- **Chaleur** : la couleur suit la température de la carte graphique (NVIDIA), du bleu au rouge, en 5 paliers. Sans carte NVIDIA, elle suit l'occupation du processeur.
- **Son** : la luminosité bat avec le volume de ce que l'ordinateur joue. Rien n'est enregistré ni écouté : l'app lit seulement un niveau, comme l'aiguille d'un vumètre.

Le boîtier met 2 à 3 secondes à changer de couleur, mais il change de luminosité beaucoup plus vite : c'est pour ça que le son joue sur la luminosité.

## Quels ordinateurs ?

Les Alienware qui ont le contrôleur de lumières AW-ELC (rapports USB de 33 octets). L'app lit le modèle et le nombre de lumières toute seule.

- **Modèle connu** (dossier `profils/`) : tout est déjà rangé. Vérifié : Aurora ACT1250.
- **Modèle inconnu** : un assistant allume les lumières une à la fois et tu dis ce qui s'allume. Ensuite, le bouton « Partager mon rangement » envoie ton rangement au projet pour aider les suivants.

Les autres marques (Asus, MSI, Corsair…) ne sont pas prises en charge.

## Ce qu'il faut

Seulement **Python 3**. Aucune bibliothèque à installer, aucun logiciel Dell ou
AlienFX requis : l'app parle directement au contrôleur de lumières du boîtier
(AW-ELC, USB `187c:0550`).

## La fenêtre (version 1.2)

- L'image du boîtier est au centre. **Clique sur le fan, la barre ou l'emblème** pour le choisir.
- Sur la barre, **glisse la souris** pour choisir seulement quelques lumières.
- À droite : **Fixe ou animation** (respiration, fondu entre 2 couleurs, poursuite), la couleur, la vitesse.
- L'image montre l'effet en direct.

L'image du boîtier (`boitier.png`) a été créée avec l'outil 3-2-1 action.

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
