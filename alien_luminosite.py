"""Alien Luminosité — régler les lumières d'un Alienware en 3 sections.

Barre avant, fan, extraterrestre : on choisit une couleur, c'est tout.
L'app parle directement au contrôleur du boîtier (voir controleur.py) :
aucun logiciel Dell ni AlienFX n'est requis.

Usage :
    python alien_luminosite.py              ouvre la fenêtre
    python alien_luminosite.py --appliquer  remet les couleurs sauvegardées, sans fenêtre
    python alien_luminosite.py --diagnostic vérifie que le boîtier est reconnu
"""

import json
import os
import sys
from pathlib import Path

from controleur import Controleur, ErreurControleur, couleur_fixe

DOSSIER = Path(__file__).resolve().parent
FICHIER_CONFIG = DOSSIER / "config.json"

# (clé, nom affiché)
SECTIONS = [
    ("barre", "Barre avant"),
    ("fan", "Fan"),
    ("logo", "Extraterrestre"),
]

# Numéros vérifiés en photo sur un Aurora ACT1250 (70 zones) : le U = 0 à 60,
# l'extraterrestre = 63 à 65, le fan = 66 à 68. Les zones 61, 62 et 69 n'éclairent rien.
# Le mode test sert à les corriger sur un autre boîtier.
CONFIG_DEFAUT = {
    "luminosite": 100,
    "sections": {
        "barre": {"lumieres": list(range(0, 61)), "couleur": [255, 0, 0]},
        "fan": {"lumieres": [66, 67, 68], "couleur": [255, 255, 255]},
        "logo": {"lumieres": [63, 64, 65], "couleur": [150, 0, 255]},
    },
}

PALETTE = [
    ("Rouge", (255, 0, 0)),
    ("Orange", (255, 90, 0)),
    ("Jaune", (255, 220, 0)),
    ("Vert", (0, 255, 0)),
    ("Cyan", (0, 255, 255)),
    ("Bleu", (0, 0, 255)),
    ("Violet", (150, 0, 255)),
    ("Rose", (255, 0, 150)),
    ("Blanc", (255, 255, 255)),
    ("Éteint", (0, 0, 0)),
]

COULEUR_TEST = (0, 255, 0)
NOIR = (0, 0, 0)


# ---------------------------------------------------------------- config

def charger_config():
    config = json.loads(json.dumps(CONFIG_DEFAUT))  # copie profonde
    if FICHIER_CONFIG.exists():
        try:
            lue = json.loads(FICHIER_CONFIG.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return config
        config["luminosite"] = int(lue.get("luminosite", 100))
        for cle, _ in SECTIONS:
            section = lue.get("sections", {}).get(cle)
            if isinstance(section, dict):
                config["sections"][cle].update(section)
    return config


def sauvegarder_config(config):
    FICHIER_CONFIG.write_text(
        json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8"
    )


# ------------------------------------------------------------ lumières

def construire_groupes(config, nombre_zones, surcharge=None):
    """Regroupe toutes les zones du boîtier par couleur.

    Les zones qui ne sont dans aucune section sont éteintes. `surcharge`
    ({zone: couleur}) sert au mode test pour allumer une zone à part.
    """
    par_couleur = {}
    for zone in range(nombre_zones):
        if surcharge and zone in surcharge:
            couleur = surcharge[zone]
        else:
            cle = section_de(config, zone)
            couleur = config["sections"][cle]["couleur"] if cle else NOIR
        par_couleur.setdefault(tuple(int(c) for c in couleur), []).append(zone)
    return [(zones, couleur_fixe(couleur)) for couleur, zones in par_couleur.items()]


def appliquer_config(config, surcharge=None, fabrique=Controleur):
    """Envoie toutes les couleurs au boîtier. Retourne (nombre de zones, journal)."""
    with fabrique() as controleur:
        nombre = controleur.nombre_zones()
        controleur.appliquer(
            construire_groupes(config, nombre, surcharge), config.get("luminosite", 100))
        return nombre, list(controleur.journal)


def section_de(config, lumiere):
    for cle, _ in SECTIONS:
        if lumiere in config["sections"][cle]["lumieres"]:
            return cle
    return None


# --------------------------------------------------- démarrage avec Windows

def fichier_demarrage():
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return None
    return (Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
            / "Startup" / "AlienLuminosite.bat")


def regler_demarrage(actif):
    fichier = fichier_demarrage()
    if fichier is None:
        return False
    if not actif:
        if fichier.exists():
            fichier.unlink()
        return True
    python = Path(sys.executable)
    sans_console = python.with_name("pythonw.exe")
    if sans_console.exists():
        python = sans_console
    script = Path(__file__).resolve()
    fichier.write_text(
        f'@echo off\nstart "" "{python}" "{script}" --appliquer\n', encoding="mbcs"
        if os.name == "nt" else "utf-8"
    )
    return True


# ---------------------------------------------------------------- fenêtre

def hexa(couleur):
    return "#%02x%02x%02x" % tuple(couleur)


def texte_lisible(couleur):
    r, g, b = couleur
    return "#000000" if (r * 299 + g * 587 + b * 114) / 1000 > 140 else "#ffffff"


def ouvrir_fenetre(config):
    import tkinter as tk
    from tkinter import colorchooser

    FOND, PANNEAU, ORANGE, TEXTE = "#0d0d0d", "#1a1a1a", "#ff6a00", "#f2f2f2"

    racine = tk.Tk()
    racine.title("Alien Luminosité")
    racine.configure(bg=FOND)
    racine.resizable(False, False)

    etat = tk.StringVar(value="Prêt.")
    memoire = {"zones": 70, "journal": [], "erreur": ""}

    def envoyer(message_ok, surcharge=None):
        etat.set("Envoi aux lumières…")
        racine.update_idletasks()
        try:
            memoire["zones"], memoire["journal"] = appliquer_config(config, surcharge)
        except (ErreurControleur, OSError) as erreur:
            memoire["erreur"] = str(erreur)
            etat.set("Erreur : " + str(erreur))
            return False
        memoire["erreur"] = ""
        etat.set(message_ok)
        return True

    tk.Label(racine, text="ALIEN LUMINOSITÉ", bg=FOND, fg=ORANGE,
             font=("Segoe UI", 18, "bold")).pack(padx=20, pady=(16, 4))
    tk.Label(racine, text="Clique sur une couleur. C'est tout.", bg=FOND, fg=TEXTE,
             font=("Segoe UI", 10)).pack(pady=(0, 10))

    apercus = {}
    compteurs = {}

    def rafraichir():
        for cle, _ in SECTIONS:
            section = config["sections"][cle]
            apercus[cle].configure(bg=hexa(section["couleur"]))
            compteurs[cle].configure(text=f"{len(section['lumieres'])} lumière(s)")

    def choisir(cle, couleur):
        config["sections"][cle]["couleur"] = [int(c) for c in couleur]
        sauvegarder_config(config)
        rafraichir()
        if not config["sections"][cle]["lumieres"]:
            etat.set("Aucune lumière dans cette section. Passe par le mode test.")
            return
        envoyer(f"{dict(SECTIONS)[cle]} : couleur appliquée.")

    def autre_couleur(cle):
        resultat = colorchooser.askcolor(
            color=hexa(config["sections"][cle]["couleur"]), parent=racine
        )
        if resultat and resultat[0]:
            choisir(cle, resultat[0])

    for cle, nom in SECTIONS:
        cadre = tk.Frame(racine, bg=PANNEAU, highlightbackground=ORANGE, highlightthickness=1)
        cadre.pack(fill="x", padx=16, pady=6)
        entete = tk.Frame(cadre, bg=PANNEAU)
        entete.pack(fill="x", padx=10, pady=(8, 4))
        apercus[cle] = tk.Label(entete, width=3, bg="#000000", relief="solid", bd=1)
        apercus[cle].pack(side="left")
        tk.Label(entete, text=nom, bg=PANNEAU, fg=TEXTE,
                 font=("Segoe UI", 13, "bold")).pack(side="left", padx=8)
        compteurs[cle] = tk.Label(entete, bg=PANNEAU, fg="#888888", font=("Segoe UI", 9))
        compteurs[cle].pack(side="right")
        boutons = tk.Frame(cadre, bg=PANNEAU)
        boutons.pack(padx=10, pady=(0, 10))
        for etiquette, couleur in PALETTE:
            tk.Button(
                boutons, text=etiquette, width=7, bg=hexa(couleur), fg=texte_lisible(couleur),
                activebackground=hexa(couleur), relief="flat", cursor="hand2",
                command=lambda c=cle, v=couleur: choisir(c, v),
            ).pack(side="left", padx=2)
        tk.Button(
            boutons, text="Autre…", width=7, bg=FOND, fg=TEXTE, relief="flat", cursor="hand2",
            command=lambda c=cle: autre_couleur(c),
        ).pack(side="left", padx=2)

    # ---- mode test : trouver quel numéro allume quoi

    def mode_test():
        fenetre = tk.Toplevel(racine)
        fenetre.title("Mode test")
        fenetre.configure(bg=FOND)
        fenetre.resizable(False, False)
        fenetre.transient(racine)

        numero = tk.IntVar(value=0)
        info = tk.StringVar()

        def lire_numero():
            try:
                valeur = numero.get()
            except tk.TclError:
                valeur = 0
            valeur = max(0, min(memoire["zones"] - 1, valeur))
            numero.set(valeur)
            return valeur

        def allumer():
            lumiere = lire_numero()
            # Tout le reste est éteint : on voit sans doute possible ce que cette lumière éclaire.
            seule = {zone: NOIR for zone in range(max(memoire["zones"], 256))}
            seule[lumiere] = COULEUR_TEST
            reussi = envoyer(f"Mode test : lumière {lumiere} allumée seule.", seule)
            cle = section_de(config, lumiere)
            actuel = dict(SECTIONS)[cle] if cle else "aucune section"
            info.set(f"Lumière {lumiere} sur {memoire['zones'] - 1} — rangée dans : {actuel}"
                     if reussi else etat.get())

        def bouger(pas):
            numero.set(lire_numero() + pas)
            allumer()

        def ranger(cle):
            lumiere = lire_numero()
            for autre, _ in SECTIONS:
                lumieres = config["sections"][autre]["lumieres"]
                if lumiere in lumieres:
                    lumieres.remove(lumiere)
            if cle:
                section = config["sections"][cle]
                section["lumieres"] = sorted(section["lumieres"] + [lumiere])
            sauvegarder_config(config)
            rafraichir()
            bouger(1)

        def fermer():
            fenetre.destroy()
            appliquer()

        tk.Label(
            fenetre, bg=FOND, fg=TEXTE, justify="left", font=("Segoe UI", 10),
            text="Tout le boîtier s'éteint, sauf la lumière choisie, qui s'allume en VERT.\n"
                 "Regarde ce qui s'allume, puis clique sur la bonne section.\n"
                 "Si rien ne s'allume, clique « Rien / suivante ».\n"
                 "Chaque changement prend 2 ou 3 secondes.",
        ).pack(padx=16, pady=(14, 8))

        ligne = tk.Frame(fenetre, bg=FOND)
        ligne.pack(pady=4)
        tk.Button(ligne, text="◀", width=4, command=lambda: bouger(-1)).pack(side="left", padx=4)
        saisie = tk.Spinbox(ligne, from_=0, to=255, width=5, textvariable=numero,
                            font=("Segoe UI", 14), justify="center", command=allumer)
        saisie.pack(side="left", padx=4)
        saisie.bind("<Return>", lambda _evenement: allumer())
        tk.Button(ligne, text="▶", width=4, command=lambda: bouger(1)).pack(side="left", padx=4)

        tk.Label(fenetre, textvariable=info, bg=FOND, fg=ORANGE, wraplength=520,
                 font=("Segoe UI", 10, "bold")).pack(pady=6)

        rangement = tk.Frame(fenetre, bg=FOND)
        rangement.pack(padx=16, pady=4)
        for cle, nom in SECTIONS:
            tk.Button(rangement, text="C'est : " + nom, bg=ORANGE, fg="#000000", relief="flat",
                      command=lambda c=cle: ranger(c)).pack(side="left", padx=3)
        tk.Button(rangement, text="Rien / suivante", relief="flat",
                  command=lambda: ranger(None)).pack(side="left", padx=3)

        tk.Button(fenetre, text="Terminé", width=14, command=fermer).pack(pady=(10, 14))
        fenetre.protocol("WM_DELETE_WINDOW", fermer)
        allumer()

    def appliquer():
        envoyer("Toutes les couleurs sont appliquées.")

    def diagnostic():
        lignes = []
        try:
            with Controleur() as controleur:
                lignes.append("Contrôleur Alienware AW-ELC : trouvé et ouvert.")
                lignes.append(f"Rapports HID : sortie {controleur.transport.taille_sortie} octets, "
                              f"entrée {controleur.transport.taille_entree} octets")
                lignes.append(f"Micrologiciel : {controleur.micrologiciel()}")
                lignes.append(f"Nombre de zones : {controleur.nombre_zones()}")
                echanges = list(controleur.journal)
        except (ErreurControleur, OSError) as erreur:
            lignes.append(f"ERREUR : {erreur}")
            echanges = []
        if memoire["erreur"]:
            lignes.append(f"Dernière erreur d'envoi : {memoire['erreur']}")
        lignes.append("")
        lignes.append("Échanges du diagnostic (envoyé -> reçu) :")
        lignes += [f"  {envoye}\n    -> {recu or '(rien)'}" for envoye, recu in echanges]
        lignes.append("")
        lignes.append("Derniers échanges d'un envoi de couleurs :")
        lignes += [f"  {envoye}\n    -> {recu or '(rien)'}" for envoye, recu in memoire["journal"]]
        fenetre = tk.Toplevel(racine)
        fenetre.title("Diagnostic")
        zone = tk.Text(fenetre, width=100, height=32)
        zone.pack(fill="both", expand=True)
        zone.insert("1.0", "\n".join(lignes))

    bas = tk.Frame(racine, bg=FOND)
    bas.pack(pady=(8, 4))
    tk.Button(bas, text="Tout réappliquer", bg=ORANGE, fg="#000000", relief="flat",
              command=appliquer).pack(side="left", padx=4)
    tk.Button(bas, text="Mode test (trouver les lumières)", relief="flat",
              command=mode_test).pack(side="left", padx=4)
    tk.Button(bas, text="Diagnostic", relief="flat", command=diagnostic).pack(side="left", padx=4)

    fichier = fichier_demarrage()
    au_demarrage = tk.BooleanVar(value=bool(fichier and fichier.exists()))

    def basculer_demarrage():
        try:
            reussi = regler_demarrage(au_demarrage.get())
        except OSError as erreur:
            reussi = False
            etat.set(f"Erreur : {erreur}")
        if reussi:
            etat.set("Démarrage avec Windows : " + ("activé." if au_demarrage.get() else "désactivé."))
        else:
            au_demarrage.set(False)

    tk.Checkbutton(
        racine, text="Remettre mes couleurs au démarrage de Windows", variable=au_demarrage,
        command=basculer_demarrage, bg=FOND, fg=TEXTE, selectcolor=PANNEAU,
        activebackground=FOND, activeforeground=TEXTE,
        state="normal" if fichier else "disabled",
    ).pack(pady=(4, 2))

    tk.Label(racine, textvariable=etat, bg=FOND, fg="#aaaaaa", font=("Segoe UI", 9),
             wraplength=640).pack(pady=(4, 12))

    rafraichir()
    racine.mainloop()


def diagnostic_console():
    """Vérifie que le boîtier est reconnu et affiche les échanges."""
    def dire(texte):
        print(texte, flush=True)

    try:
        with Controleur() as controleur:
            transport = controleur.transport
            dire("Contrôleur Alienware AW-ELC : trouvé et ouvert.")
            for collection in transport.collections:
                dire("  collection " + collection)
            dire(f"Micrologiciel : {controleur.micrologiciel()}")
            dire(f"Nombre de zones : {controleur.nombre_zones()}")
            dire(f"Façon d'envoyer qui fonctionne : {transport.methode}")
            dire(f"Façon de lire qui fonctionne : {transport.lecture}")
            for echec in transport.echecs:
                dire("  essai raté — " + echec)
            for envoye, recu in controleur.journal:
                dire(f"  {envoye}\n    -> {recu or '(rien)'}")
            if "--test" in sys.argv[1:]:
                dire("Test : tout le boîtier en BLEU pendant quelques secondes…")
                controleur.appliquer([(range(controleur.nombre_zones()), couleur_fixe((0, 0, 255)))])
                for envoye, recu in controleur.journal[-8:]:
                    dire(f"  {envoye}\n    -> {recu or '(rien)'}")
                dire("Test envoyé. Le boîtier est-il bleu ?")
    except (ErreurControleur, OSError) as erreur:
        dire(f"ERREUR : {erreur}")
        return 1
    return 0


def carte_des_lumieres(config):
    """Allume les lumières inconnues 3 par 3 (rouge, vert, bleu), une photo à la fois.

    Tout le reste est éteint. Un mélange se décode tout seul : jaune = rouge + vert,
    cyan = vert + bleu, rose = rouge + bleu, blanc = les trois.
    """
    a_tester = list(range(0, 13)) + list(range(61, 70))
    couleurs = [("ROUGE", (255, 0, 0)), ("VERT", (0, 255, 0)), ("BLEU", (0, 0, 255))]

    def dire(texte):
        print(texte, flush=True)

    try:
        with Controleur() as controleur:
            nombre = controleur.nombre_zones()
            toutes = list(range(nombre))
            lots = [a_tester[debut:debut + 3] for debut in range(0, len(a_tester), 3)]
            dire(f"Il y a {len(lots)} photos à prendre. Pour chacune :")
            dire("  1) attends que les lumières changent  2) prends une PHOTO du boîtier")
            dire("  3) reviens ici et appuie sur Entrée pour passer à la suivante")
            dire("")
            for numero, lot in enumerate(lots, start=1):
                lot = [zone for zone in lot if zone < nombre]
                groupes = [([zone], couleur_fixe(couleur))
                           for zone, (_, couleur) in zip(lot, couleurs)]
                reste = [zone for zone in toutes if zone not in lot]
                groupes.append((reste, couleur_fixe(NOIR)))
                controleur.appliquer(groupes)
                detail = ", ".join(f"{zone} = {nom}" for zone, (nom, _) in zip(lot, couleurs))
                input(f"PHOTO {numero} sur {len(lots)}  ({detail})  -> prends la photo, puis Entrée ")
            dire("Fini ! Retour à tes couleurs.")
            controleur.appliquer(construire_groupes(config, nombre), config.get("luminosite", 100))
    except (ErreurControleur, OSError) as erreur:
        dire(f"ERREUR : {erreur}")
        return 1
    return 0


def principal():
    config = charger_config()
    if "--carte" in sys.argv[1:]:
        return carte_des_lumieres(config)
    if "--diagnostic" in sys.argv[1:]:
        return diagnostic_console()
    if "--appliquer" in sys.argv[1:]:
        try:
            appliquer_config(config)
        except (ErreurControleur, OSError) as erreur:
            print(f"Erreur : {erreur}")
            return 1
        return 0
    ouvrir_fenetre(config)
    return 0


if __name__ == "__main__":
    sys.exit(principal())
