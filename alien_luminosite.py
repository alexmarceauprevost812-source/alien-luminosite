"""Alien Luminosité — régler les lumières d'un Alienware en 3 sections.

Barre avant, fan, extraterrestre : on clique sur l'image du boîtier,
on choisit une couleur ou une animation, c'est tout.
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

import capteurs
from controleur import MODE_FONDU, Controleur, ErreurControleur, couleur_fixe
from moteur import DIRECT

VERSION = "1.4.1"
DOSSIER = Path(__file__).resolve().parent
INSTALLE = bool(getattr(sys, "frozen", False))      # vrai dans la version installée (.exe)


def dossier_reglages():
    """Version installée : les réglages vont dans le dossier de l'utilisateur
    (le dossier du programme n'est pas fait pour ça). Sinon : à côté du script."""
    if INSTALLE and os.environ.get("APPDATA"):
        dossier = Path(os.environ["APPDATA"]) / "AlienLuminosite"
        dossier.mkdir(parents=True, exist_ok=True)
        return dossier
    return DOSSIER


FICHIER_CONFIG = dossier_reglages() / "config.json"

if sys.stdout is None:                              # .exe sans console : print() ne doit pas planter
    sys.stdout = sys.stderr = open(os.devnull, "w", encoding="utf-8")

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
        "barre": {"lumieres": list(range(0, 61)), "couleur": [255, 0, 0],
                  "mode": "fixe", "couleur2": [255, 255, 255], "vitesse": 3, "leds": {}},
        "fan": {"lumieres": [66, 67, 68], "couleur": [255, 255, 255],
                "mode": "fixe", "couleur2": [0, 0, 255], "vitesse": 3, "leds": {}},
        "logo": {"lumieres": [63, 64, 65], "couleur": [150, 0, 255],
                 "mode": "fixe", "couleur2": [255, 0, 150], "vitesse": 3, "leds": {}},
    },
}

# Animations. « leds » = couleurs à part pour certaines lumières ({numéro: couleur}).
MODES = [
    ("fixe", "Fixe"),
    ("respiration", "Respiration"),
    ("fondu", "Fondu entre 2 couleurs"),
    ("poursuite", "Poursuite (lumière qui court)"),
    ("chaleur", "Chaleur (suit la carte graphique)"),
    ("son", "Son (bat avec le volume)"),
]
# Chaleur et son sont des effets « en direct » : ils vivent tant que l'app est ouverte.
MODES_EN_DIRECT = ("chaleur", "son")
# Vitesse 1 (lent) à 5 (rapide) -> durée d'une étape, en millisecondes.
DUREES = {1: 4000, 2: 3000, 3: 2000, 4: 1200, 5: 700}
PHASES = 10          # la poursuite : une lumière sur 10 est de la 2e couleur, et ça avance
TEMPO = 64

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

# ------------------------------------------- reconnaître la machine

DOSSIER_PROFILS = Path(getattr(sys, "_MEIPASS", DOSSIER)) / "profils"
DEPOT = "https://github.com/alexmarceauprevost812-source/alien-luminosite"


def modele_machine():
    """Le nom du modèle, tel que Windows le connaît (ex. « Alienware Aurora ACT1250 »)."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"HARDWARE\DESCRIPTION\System\BIOS") as cle:
            return str(winreg.QueryValueEx(cle, "SystemProductName")[0]).strip()
    except (ImportError, OSError):
        return ""


def detecter(fabrique=Controleur):
    """Lit la machine : modèle, nombre de lumières, contrôleur. Jamais d'exception."""
    lu = {"modele": modele_machine(), "zones": 0, "produit": "", "erreur": ""}
    try:
        with fabrique() as controleur:
            lu["zones"] = controleur.nombre_zones()
            lu["produit"] = getattr(controleur.transport, "produit", "")
    except (ErreurControleur, OSError) as erreur:
        lu["erreur"] = str(erreur)
    return lu


def profil_pour(modele, zones):
    """Cherche un rangement déjà connu pour ce modèle (dossier profils/)."""
    if not DOSSIER_PROFILS.is_dir():
        return None
    for fichier in sorted(DOSSIER_PROFILS.glob("*.json")):
        try:
            profil = json.loads(fichier.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if profil.get("zones") == zones and str(profil.get("modele", "?")).lower() in modele.lower():
            return profil
    return None


def config_premiere_fois(lu):
    """Premier démarrage : rangement connu si le modèle l'est, sinon tout est à ranger."""
    config = json.loads(json.dumps(CONFIG_DEFAUT))
    config["modele"] = lu["modele"]
    if lu["erreur"]:
        return config                       # pas de contrôleur : on montre quand même la fenêtre
    profil = profil_pour(lu["modele"], lu["zones"])
    for cle, _ in SECTIONS:
        config["sections"][cle]["lumieres"] = list(profil["sections"].get(cle, [])) if profil else []
    config["a_ranger"] = profil is None     # modèle inconnu : l'assistant va s'ouvrir
    return config


def charger_config(lire_machine=False):
    config = json.loads(json.dumps(CONFIG_DEFAUT))  # copie profonde
    if lire_machine and not FICHIER_CONFIG.exists():
        return config_premiere_fois(detecter())
    if FICHIER_CONFIG.exists():
        try:
            lue = json.loads(FICHIER_CONFIG.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return config
        config["luminosite"] = int(lue.get("luminosite", 100))
        config["a_ranger"] = bool(lue.get("a_ranger", False))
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

def duree_de(vitesse):
    return DUREES.get(int(vitesse), DUREES[3])


def reglage_de(config, zone, surcharge=None):
    """Ce que doit faire une zone : (mode, couleur, 2e couleur, vitesse, phase)."""
    if surcharge and zone in surcharge:
        return ("fixe", tuple(int(c) for c in surcharge[zone]), NOIR, 3, 0)
    cle = section_de(config, zone)
    if not cle:
        return ("fixe", NOIR, NOIR, 3, 0)
    section = config["sections"][cle]
    a_part = section.get("leds", {}).get(str(zone))
    if a_part is not None:
        return ("fixe", tuple(int(c) for c in a_part), NOIR, 3, 0)
    mode = section.get("mode", "fixe")
    couleur = tuple(int(c) for c in section["couleur"])
    if mode == "chaleur":
        # La couleur du palier de chaleur en cours ; le moteur renvoie les couleurs quand il change.
        return ("fixe", capteurs.couleur_chaleur(DIRECT["palier"]), NOIR, 3, 0)
    if mode in ("fixe", "son"):
        # Son : la couleur reste fixe, c'est la luminosité que le moteur fait battre.
        return ("fixe", couleur, NOIR, 3, 0)
    vitesse = int(section.get("vitesse", 3))
    if mode == "respiration":
        return (mode, couleur, NOIR, vitesse, 0)
    couleur2 = tuple(int(c) for c in section.get("couleur2", NOIR))
    phase = section["lumieres"].index(zone) % PHASES if mode == "poursuite" else 0
    return (mode, couleur, couleur2, vitesse, phase)


def actions_de(reglage):
    mode, couleur, couleur2, vitesse, phase = reglage
    duree = duree_de(vitesse)
    if mode == "respiration":
        return [(MODE_FONDU, duree, TEMPO, couleur), (MODE_FONDU, duree, TEMPO, NOIR)]
    if mode == "fondu":
        return [(MODE_FONDU, duree, TEMPO, couleur), (MODE_FONDU, duree, TEMPO, couleur2)]
    if mode == "poursuite":
        pas = max(60, duree // PHASES)
        return [(MODE_FONDU, pas, TEMPO, couleur2 if etape == phase else couleur)
                for etape in range(PHASES)]
    return couleur_fixe(couleur)


def construire_groupes(config, nombre_zones, surcharge=None):
    """Regroupe toutes les zones du boîtier qui font exactement la même chose.

    Les zones qui ne sont dans aucune section sont éteintes. `surcharge`
    ({zone: couleur}) sert au mode test pour allumer une zone à part.
    """
    par_reglage = {}
    for zone in range(nombre_zones):
        par_reglage.setdefault(reglage_de(config, zone, surcharge), []).append(zone)
    return [(zones, actions_de(reglage)) for reglage, zones in par_reglage.items()]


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
    if INSTALLE:
        commande = f'"{sys.executable}" --appliquer'
    else:
        python = Path(sys.executable)
        sans_console = python.with_name("pythonw.exe")
        if sans_console.exists():
            python = sans_console
        commande = f'"{python}" "{Path(__file__).resolve()}" --appliquer'
    fichier.write_text(
        f'@echo off\nstart "" {commande}\n', encoding="mbcs" if os.name == "nt" else "utf-8"
    )
    return True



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


_VERROU = []          # garde le verrou Windows en vie tant que l'app tourne


def deja_ouverte():
    """Vrai si une autre fenêtre d'Alien Luminosité tourne déjà (Windows).

    Deux copies qui parlent au boîtier en même temps peuvent geler son contrôleur :
    on n'en laisse donc jamais ouvrir une deuxième.
    """
    if os.name != "nt":
        return False
    try:
        import ctypes
        noyau = ctypes.WinDLL("kernel32", use_last_error=True)
        noyau.CreateMutexW.restype = ctypes.c_void_p
        noyau.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
        verrou = noyau.CreateMutexW(None, False, "AlienLuminosite-une-seule-copie")
        existe = ctypes.get_last_error() == 183          # ERROR_ALREADY_EXISTS
        _VERROU.append(verrou)
        return existe
    except (OSError, AttributeError):
        return False


def principal():
    if "--version" in sys.argv[1:]:
        import fenetre  # noqa: F401  (vérifie aussi que la fenêtre est bien dans le programme)
        import tkinter  # noqa: F401
        print("Alien Luminosité", VERSION)
        return 0 if fenetre.IMAGE.exists() else 3      # 3 = l'image du boîtier manque
    arguments = [a for a in sys.argv[1:] if a.startswith("--")]
    config = charger_config(lire_machine=not arguments)     # la fenêtre lit la machine
    if "--carte" in sys.argv[1:]:
        return carte_des_lumieres(config)
    if "--diagnostic" in sys.argv[1:]:
        return diagnostic_console()
    if "--appliquer" in sys.argv[1:]:
        if any(s.get("mode") == "chaleur" for s in config["sections"].values()):
            DIRECT["palier"] = capteurs.palier_de(capteurs.lire_chaleur()[0])
        try:
            appliquer_config(config)
        except (ErreurControleur, OSError) as erreur:
            print(f"Erreur : {erreur}")
            return 1
        return 0
    if deja_ouverte():
        try:
            import tkinter
            from tkinter import messagebox
            cachee = tkinter.Tk()
            cachee.withdraw()
            messagebox.showinfo(
                "Alien Luminosité",
                "Alien Luminosité est déjà ouverte.\n\nRegarde dans la barre des tâches : "
                "une seule copie à la fois peut parler au boîtier.")
            cachee.destroy()
        except Exception:
            pass
        return 0
    from fenetre import ouvrir_fenetre
    ouvrir_fenetre(config, sys.modules[__name__])
    return 0


if __name__ == "__main__":
    sys.exit(principal())
