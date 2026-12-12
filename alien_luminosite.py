"""Alien Luminosité — régler les lumières d'un Alienware en 3 sections.

Barre avant, fan, extraterrestre : on choisit une couleur, c'est tout.
L'app pilote les lumières avec alienfx-cli.exe (fourni par AlienFX Tools).

Usage :
    python alien_luminosite.py              ouvre la fenêtre
    python alien_luminosite.py --appliquer  remet les couleurs sauvegardées, sans fenêtre
"""

import json
import os
import subprocess
import sys
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
FICHIER_CONFIG = DOSSIER / "config.json"
NOM_CLI = "alienfx-cli.exe"

# (clé, nom affiché)
SECTIONS = [
    ("barre", "Barre avant"),
    ("fan", "Fan"),
    ("logo", "Extraterrestre"),
]

# Numéros trouvés sur un Aurora ACT1250. Le mode test sert à les corriger.
CONFIG_DEFAUT = {
    "cli": "",
    "appareil": 0,
    "sections": {
        "barre": {"lumieres": list(range(13, 61)), "couleur": [255, 0, 0], "power": False},
        "fan": {"lumieres": [65, 66, 67, 68], "couleur": [255, 255, 255], "power": False},
        "logo": {"lumieres": [], "couleur": [150, 0, 255], "power": False},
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
        config["cli"] = lue.get("cli", "")
        config["appareil"] = int(lue.get("appareil", 0))
        for cle, _ in SECTIONS:
            section = lue.get("sections", {}).get(cle)
            if isinstance(section, dict):
                config["sections"][cle].update(section)
    return config


def sauvegarder_config(config):
    FICHIER_CONFIG.write_text(
        json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8"
    )


# ------------------------------------------------------------ alienfx-cli

def trouver_cli(config):
    """Retourne le chemin d'alienfx-cli.exe, ou None s'il est introuvable."""
    candidats = [config.get("cli", "")]
    for variable in ("LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)"):
        base = os.environ.get(variable)
        if base:
            candidats.append(os.path.join(base, "AlienFX Tools", NOM_CLI))
    candidats.append(str(DOSSIER / NOM_CLI))
    for chemin in candidats:
        if chemin and os.path.isfile(chemin):
            return chemin
    return None


def lancer_cli(cli, arguments):
    """Lance alienfx-cli. Retourne (réussi, texte affiché par l'outil)."""
    options = {}
    if os.name == "nt":
        options["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        resultat = subprocess.run(
            [cli] + list(arguments),
            capture_output=True, text=True, timeout=60, errors="replace", **options
        )
    except (OSError, subprocess.TimeoutExpired) as erreur:
        return False, str(erreur)
    texte = (resultat.stdout or "") + (resultat.stderr or "")
    return resultat.returncode == 0, texte.strip()


def commande_lumiere(appareil, lumiere, couleur, power=False):
    r, g, b = couleur
    if power:
        # Bouton Power : une couleur sur le courant, une sur batterie (la même ici).
        return f"setpower={appareil},{lumiere},{r},{g},{b},{r},{g},{b}"
    return f"setone={appareil},{lumiere},{r},{g},{b}"


def commandes_section(config, cle):
    section = config["sections"][cle]
    return [
        commande_lumiere(config["appareil"], lumiere, section["couleur"], section.get("power", False))
        for lumiere in section["lumieres"]
    ]


def appliquer_tout(config, cli):
    commandes = []
    for cle, _ in SECTIONS:
        commandes += commandes_section(config, cle)
    if not commandes:
        return True, ""
    return lancer_cli(cli, commandes)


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
        f'@echo off\r\nstart "" "{python}" "{script}" --appliquer\r\n', encoding="mbcs"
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
    from tkinter import colorchooser, filedialog, messagebox

    FOND, PANNEAU, ORANGE, TEXTE = "#0d0d0d", "#1a1a1a", "#ff6a00", "#f2f2f2"

    racine = tk.Tk()
    racine.title("Alien Luminosité")
    racine.configure(bg=FOND)
    racine.resizable(False, False)

    etat = tk.StringVar(value="Prêt.")
    cli = {"chemin": trouver_cli(config)}

    def exiger_cli():
        if cli["chemin"]:
            return cli["chemin"]
        messagebox.showinfo(
            "Alien Luminosité",
            "Je ne trouve pas alienfx-cli.exe.\n\n"
            "Il vient avec AlienFX Tools. Montre-moi où il est.",
        )
        chemin = filedialog.askopenfilename(
            title="Où est alienfx-cli.exe ?", filetypes=[("alienfx-cli", "*.exe")]
        )
        if chemin:
            cli["chemin"] = chemin
            config["cli"] = chemin
            sauvegarder_config(config)
        return cli["chemin"]

    def envoyer(commandes, message_ok):
        chemin = exiger_cli()
        if not chemin:
            etat.set("alienfx-cli.exe introuvable.")
            return False
        if not commandes:
            etat.set("Aucune lumière dans cette section. Passe par le mode test.")
            return False
        etat.set("Envoi aux lumières…")
        racine.update_idletasks()
        reussi, texte = lancer_cli(chemin, commandes)
        etat.set(message_ok if reussi else "Erreur : " + (texte or "alienfx-cli a échoué"))
        return reussi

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
        nom = dict(SECTIONS)[cle]
        envoyer(commandes_section(config, cle), f"{nom} : couleur appliquée.")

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
        if not exiger_cli():
            return
        fenetre = tk.Toplevel(racine)
        fenetre.title("Mode test")
        fenetre.configure(bg=FOND)
        fenetre.resizable(False, False)
        fenetre.transient(racine)

        numero = tk.IntVar(value=0)
        info = tk.StringVar()
        en_power = tk.BooleanVar(value=False)
        courant = {"lumiere": None}

        def restaurer(lumiere):
            cle = section_de(config, lumiere)
            if cle:
                section = config["sections"][cle]
                couleur, power = section["couleur"], section.get("power", False)
            else:
                couleur, power = NOIR, False
            lancer_cli(cli["chemin"], [commande_lumiere(config["appareil"], lumiere, couleur, power)])

        def decrire():
            cle = section_de(config, numero.get())
            actuel = dict(SECTIONS)[cle] if cle else "aucune section"
            info.set(f"Lumière {numero.get()} — rangée dans : {actuel}")

        def allumer():
            try:
                lumiere = max(0, min(255, numero.get()))
            except tk.TclError:
                return
            numero.set(lumiere)
            if courant["lumiere"] is not None and courant["lumiere"] != lumiere:
                restaurer(courant["lumiere"])
            courant["lumiere"] = lumiere
            lancer_cli(cli["chemin"], [
                commande_lumiere(config["appareil"], lumiere, COULEUR_TEST, en_power.get())
            ])
            decrire()

        def bouger(pas):
            numero.set(max(0, min(255, numero.get() + pas)))
            allumer()

        def ranger(cle):
            lumiere = numero.get()
            for autre, _ in SECTIONS:
                lumieres = config["sections"][autre]["lumieres"]
                if lumiere in lumieres:
                    lumieres.remove(lumiere)
            if cle:
                section = config["sections"][cle]
                section["lumieres"] = sorted(section["lumieres"] + [lumiere])
                if cle == "logo":
                    section["power"] = en_power.get()
            sauvegarder_config(config)
            rafraichir()
            bouger(1)

        def fermer():
            if courant["lumiere"] is not None:
                restaurer(courant["lumiere"])
            fenetre.destroy()
            appliquer()

        tk.Label(
            fenetre, bg=FOND, fg=TEXTE, justify="left", font=("Segoe UI", 10),
            text="La lumière choisie s'allume en VERT sur le boîtier.\n"
                 "Regarde ce qui s'allume, puis clique sur la bonne section.\n"
                 "Si rien ne s'allume, clique « Rien / suivante ».",
        ).pack(padx=16, pady=(14, 8))

        ligne = tk.Frame(fenetre, bg=FOND)
        ligne.pack(pady=4)
        tk.Button(ligne, text="◀", width=4, command=lambda: bouger(-1)).pack(side="left", padx=4)
        saisie = tk.Spinbox(ligne, from_=0, to=255, width=5, textvariable=numero,
                            font=("Segoe UI", 14), justify="center", command=allumer)
        saisie.pack(side="left", padx=4)
        saisie.bind("<Return>", lambda _evenement: allumer())
        tk.Button(ligne, text="▶", width=4, command=lambda: bouger(1)).pack(side="left", padx=4)

        tk.Label(fenetre, textvariable=info, bg=FOND, fg=ORANGE,
                 font=("Segoe UI", 10, "bold")).pack(pady=6)

        rangement = tk.Frame(fenetre, bg=FOND)
        rangement.pack(padx=16, pady=4)
        for cle, nom in SECTIONS:
            tk.Button(rangement, text="C'est : " + nom, bg=ORANGE, fg="#000000", relief="flat",
                      command=lambda c=cle: ranger(c)).pack(side="left", padx=3)
        tk.Button(rangement, text="Rien / suivante", relief="flat",
                  command=lambda: ranger(None)).pack(side="left", padx=3)

        tk.Checkbutton(
            fenetre, variable=en_power, command=allumer, bg=FOND, fg=TEXTE, selectcolor=PANNEAU,
            activebackground=FOND, activeforeground=TEXTE,
            text="Essayer comme bouton Power (si l'extraterrestre ne s'allume jamais autrement)",
        ).pack(padx=16, pady=(8, 4))

        tk.Button(fenetre, text="Terminé", width=14, command=fermer).pack(pady=(6, 14))
        fenetre.protocol("WM_DELETE_WINDOW", fermer)
        allumer()

    def appliquer():
        commandes = []
        for cle, _ in SECTIONS:
            commandes += commandes_section(config, cle)
        envoyer(commandes, "Toutes les couleurs sont appliquées.")

    def diagnostic():
        chemin = exiger_cli()
        if not chemin:
            return
        _, texte = lancer_cli(chemin, ["status"])
        fenetre = tk.Toplevel(racine)
        fenetre.title("Diagnostic — alienfx-cli status")
        zone = tk.Text(fenetre, width=90, height=30)
        zone.pack(fill="both", expand=True)
        zone.insert("1.0", texte or "(aucune réponse d'alienfx-cli)")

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


def principal():
    config = charger_config()
    if "--appliquer" in sys.argv[1:]:
        cli = trouver_cli(config)
        if not cli:
            print("alienfx-cli.exe introuvable. Installe AlienFX Tools.")
            return 1
        reussi, texte = appliquer_tout(config, cli)
        if texte:
            print(texte)
        return 0 if reussi else 1
    ouvrir_fenetre(config)
    return 0


if __name__ == "__main__":
    sys.exit(principal())
