"""La fenêtre d'Alien Luminosité : l'image du boîtier, et on clique dessus.

On clique sur le fan, la barre ou l'emblème pour le choisir. Sur la barre, on
peut glisser la souris pour choisir seulement quelques lumières. À droite :
Fixe ou animation, la couleur, la vitesse. L'image montre l'effet en direct.
"""

import json
import math
import subprocess
import sys
import threading
import time
import urllib.parse
import webbrowser
from pathlib import Path

import capteurs
from controleur import Controleur, ErreurControleur
from moteur import DIRECT, LUMINOSITE_MIN, Moteur, luminosite_pour

# Dans la version installée (.exe), les images sont rangées avec le programme.
DOSSIER = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
IMAGE = DOSSIER / "boitier.png"

TAILLE = 640                       # l'image fait 640 x 640

# Où sont les lumières sur l'image (en pixels).
ANNEAU_X, ANNEAU_HAUT, ANNEAU_BAS, ANNEAU_R = 332, 118, 530, 12
FAN_X, FAN_Y, FAN_R = 184, 250, 50
LOGO_X, LOGO_Y = 500, 188

FOND, PANNEAU, ORANGE, TEXTE, GRIS = "#0d0d0d", "#1a1a1a", "#ff6a00", "#f2f2f2", "#888888"
ETEINT = (34, 34, 34)              # une lumière éteinte reste visible en gris foncé


def hexa(couleur):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(c))) for c in couleur)


def texte_lisible(couleur):
    r, g, b = couleur
    return "#000000" if (r * 299 + g * 587 + b * 114) / 1000 > 140 else "#ffffff"


def melange(a, b, part):
    """Entre la couleur a (part = 0) et la couleur b (part = 1)."""
    return tuple(a[i] + (b[i] - a[i]) * part for i in range(3))


def point_anneau(distance):
    """Un point sur la barre, en tournant : côté droit vers le bas, courbe du bas,
    côté gauche vers le haut, courbe du haut."""
    droit = ANNEAU_BAS - ANNEAU_HAUT
    courbe = math.pi * ANNEAU_R
    distance %= 2 * droit + 2 * courbe
    if distance < droit:
        return ANNEAU_X + ANNEAU_R, ANNEAU_HAUT + distance
    distance -= droit
    if distance < courbe:
        angle = distance / ANNEAU_R
        return ANNEAU_X + ANNEAU_R * math.cos(angle), ANNEAU_BAS + ANNEAU_R * math.sin(angle)
    distance -= courbe
    if distance < droit:
        return ANNEAU_X - ANNEAU_R, ANNEAU_BAS - distance
    angle = (distance - droit) / ANNEAU_R
    return ANNEAU_X - ANNEAU_R * math.cos(angle), ANNEAU_HAUT - ANNEAU_R * math.sin(angle)


def places_anneau(nombre):
    """Pour chaque lumière de la barre : (début, milieu, fin) sur l'image.

    Sur l'Aurora, les 13 premières lumières sont le bas du côté droit et la
    courbe du bas : la première est donc placée pour finir là.
    """
    droit = ANNEAU_BAS - ANNEAU_HAUT
    courbe = math.pi * ANNEAU_R
    tour = 2 * droit + 2 * courbe
    pas = tour / max(1, nombre)
    depart = droit + courbe - 13 * pas
    return [(point_anneau(depart + i * pas + 1), point_anneau(depart + (i + 0.5) * pas),
             point_anneau(depart + (i + 1) * pas - 1)) for i in range(nombre)]


def ouvrir_fenetre(config, app):
    """`app` est le module alien_luminosite (réglages, envoi aux lumières)."""
    import tkinter as tk
    from tkinter import colorchooser, messagebox

    sections = config["sections"]
    noms = dict(app.SECTIONS)

    racine = tk.Tk()
    racine.title("Alien Luminosité " + app.VERSION)
    racine.configure(bg=FOND)
    racine.resizable(False, False)
    try:
        racine.iconbitmap(str(DOSSIER / "logo.ico"))     # notre propre petit extraterrestre
    except tk.TclError:
        pass

    etat = tk.StringVar(value="Prêt. Clique sur une partie du boîtier.")
    memoire = {"zones": 70, "journal": [], "erreur": ""}
    choix = {"section": "barre", "leds": set()}      # ce qui est sélectionné
    # ------------------------------------------------ envoi aux lumières
    # Le moteur est le seul à parler au boîtier, dans son propre fil : la fenêtre
    # reste vivante pendant les 2 ou 3 secondes d'un envoi, et les effets en direct
    # (chaleur, son) ne peuvent pas se marcher dessus avec un clic.
    moteur = Moteur(app)
    moteur.start()

    def envoyer(message_ok="Lumières à jour.", surcharge=None):
        etat.set("Envoi aux lumières…")
        moteur.demander(config, surcharge, message_ok)

    def surveiller_envoi():
        while not moteur.resultats.empty():
            genre, valeur, message = moteur.resultats.get_nowait()
            if genre == "ok":
                memoire["zones"], memoire["journal"] = valeur
                memoire["erreur"] = ""
                if not moteur.occupe():
                    etat.set(message)
            else:
                memoire["erreur"] = valeur
                etat.set("Erreur : " + valeur)
        racine.after(100, surveiller_envoi)

    def enregistrer_et_envoyer(message):
        app.sauvegarder_config(config)
        rafraichir_panneau()
        envoyer(message)

    # ------------------------------------------------------- l'image
    gauche = tk.Frame(racine, bg=FOND)
    gauche.grid(row=0, column=0, padx=(14, 6), pady=12)
    toile = tk.Canvas(gauche, width=TAILLE, height=TAILLE, bg="#000000",
                      highlightthickness=1, highlightbackground="#333333", cursor="hand2")
    toile.pack()
    try:
        image = tk.PhotoImage(file=str(IMAGE))
        toile.image = image                      # garde l'image en mémoire
        toile.create_image(0, 0, image=image, anchor="nw")
    except tk.TclError:
        toile.create_rectangle(110, 80, 540, 570, fill="#151515", outline="#333333")
    tk.Label(gauche, bg=FOND, fg=GRIS, font=("Segoe UI", 9),
             text="Clique sur le fan, la barre ou l'emblème.  "
                  "Sur la barre : glisse la souris pour choisir seulement quelques lumières."
             ).pack(pady=(6, 0))

    cadre_choix = toile.create_rectangle(0, 0, 0, 0, outline="#ffffff", dash=(4, 4))

    lumieres_barre = list(sections["barre"]["lumieres"])     # telles que dessinées sur l'image
    places = places_anneau(len(lumieres_barre))
    halos, traits, marques = [], [], []
    for debut, milieu, fin in places:
        halos.append(toile.create_line(*debut, *milieu, *fin, width=13, capstyle="round"))
    for debut, milieu, fin in places:
        traits.append(toile.create_line(*debut, *milieu, *fin, width=6, capstyle="round"))
    for debut, milieu, fin in places:
        marques.append(toile.create_line(*debut, *milieu, *fin, width=2, fill="#ffffff",
                                         state="hidden"))

    def rond(x, y, rayon_x, rayon_y, **options):
        return toile.create_oval(x - rayon_x, y - rayon_y, x + rayon_x, y + rayon_y, **options)

    fan_halo = rond(FAN_X, FAN_Y, FAN_R, FAN_R, width=20)
    fan_trait = rond(FAN_X, FAN_Y, FAN_R, FAN_R, width=9)
    logo_halo = rond(LOGO_X, LOGO_Y, 15, 18, width=0)
    logo_trait = rond(LOGO_X, LOGO_Y, 8, 11, width=0)

    CADRES = {
        "barre": (ANNEAU_X - 30, ANNEAU_HAUT - 30, ANNEAU_X + 30, ANNEAU_BAS + 30),
        "fan": (FAN_X - FAN_R - 22, FAN_Y - FAN_R - 22, FAN_X + FAN_R + 22, FAN_Y + FAN_R + 22),
        "logo": (LOGO_X - 28, LOGO_Y - 30, LOGO_X + 28, LOGO_Y + 30),
    }

    # --------------------------------------- aperçu en direct sur l'image
    depart = time.monotonic()

    def couleur_a_l_ecran(cle, rang, zone, temps):
        section = sections[cle]
        a_part = section.get("leds", {}).get(str(zone))
        if a_part is not None:
            return tuple(a_part)
        couleur = tuple(section["couleur"])
        mode = section.get("mode", "fixe")
        if mode == "fixe":
            return couleur
        if mode == "chaleur":
            return capteurs.couleur_chaleur(DIRECT["palier"])
        if mode == "son":
            # Même calcul que le moteur : la lumière bat avec le volume.
            force = luminosite_pour(DIRECT["son"], section.get("vitesse", 3)) / 100
            return melange((0, 0, 0), couleur, max(LUMINOSITE_MIN / 100, force))
        duree = app.duree_de(section.get("vitesse", 3)) / 1000
        if mode == "poursuite":
            pas = max(0.06, duree / app.PHASES)
            position = (temps / pas) % app.PHASES
            ecart = abs((rang % app.PHASES) - position)
            ecart = min(ecart, app.PHASES - ecart)
            return melange(couleur, section.get("couleur2", (255, 255, 255)), max(0.0, 1 - ecart))
        part = 0.5 - 0.5 * math.cos(math.pi * temps / duree)      # 0 -> 1 -> 0
        autre = (0, 0, 0) if mode == "respiration" else section.get("couleur2", (0, 0, 0))
        return melange(couleur, autre, part)

    def peindre(trait, halo, couleur, plein=False):
        if max(couleur) < 12:
            couleur_trait, couleur_halo = ETEINT, (18, 18, 18)
        else:
            couleur_trait, couleur_halo = couleur, melange((0, 0, 0), couleur, 0.35)
        cle = "fill" if plein else "outline"
        toile.itemconfigure(trait, **{cle: hexa(couleur_trait)})
        toile.itemconfigure(halo, **{cle: hexa(couleur_halo)})

    def dessiner():
        temps = time.monotonic() - depart
        for rang, zone in enumerate(lumieres_barre):
            couleur = couleur_a_l_ecran("barre", rang, zone, temps)
            if max(couleur) < 12:
                toile.itemconfigure(traits[rang], fill=hexa(ETEINT))
                toile.itemconfigure(halos[rang], fill="#121212")
            else:
                toile.itemconfigure(traits[rang], fill=hexa(couleur))
                toile.itemconfigure(halos[rang], fill=hexa(melange((0, 0, 0), couleur, 0.35)))
        peindre(fan_trait, fan_halo, couleur_a_l_ecran("fan", 0, -1, temps))
        peindre(logo_trait, logo_halo, couleur_a_l_ecran("logo", 0, -1, temps), plein=True)
        racine.after(40, dessiner)

    def montrer_selection():
        toile.coords(cadre_choix, *CADRES[choix["section"]])
        for rang, zone in enumerate(lumieres_barre):
            visible = choix["section"] == "barre" and zone in choix["leds"]
            toile.itemconfigure(marques[rang], state="normal" if visible else "hidden")

    # ------------------------------------------------ souris sur l'image
    glisse = {"sur_barre": False, "bouge": False, "x": 0, "y": 0}

    def lumieres_pres(x, y, rayon):
        return [lumieres_barre[rang] for rang, (_, milieu, _) in enumerate(places)
                if math.hypot(milieu[0] - x, milieu[1] - y) <= rayon]

    def partie_sous(x, y):
        if math.hypot(x - LOGO_X, y - LOGO_Y) <= 30:
            return "logo"
        if lumieres_pres(x, y, 20):
            return "barre"
        if math.hypot(x - FAN_X, y - FAN_Y) <= FAN_R + 22:
            return "fan"
        return None

    def souris_appuie(evenement):
        partie = partie_sous(evenement.x, evenement.y)
        glisse.update(sur_barre=partie == "barre", bouge=False, x=evenement.x, y=evenement.y)
        if partie is None:
            return
        choix["section"] = partie
        choix["leds"] = set()
        montrer_selection()
        rafraichir_panneau()

    def souris_glisse(evenement):
        if not glisse["sur_barre"]:
            return
        if not glisse["bouge"]:
            if math.hypot(evenement.x - glisse["x"], evenement.y - glisse["y"]) < 5:
                return
            glisse["bouge"] = True
            choix["leds"].update(lumieres_pres(glisse["x"], glisse["y"], 14))
        choix["leds"].update(lumieres_pres(evenement.x, evenement.y, 14))
        montrer_selection()
        rafraichir_panneau()

    toile.bind("<Button-1>", souris_appuie)
    toile.bind("<B1-Motion>", souris_glisse)

    # ------------------------------------------------ panneau de droite
    droite = tk.Frame(racine, bg=FOND)
    droite.grid(row=0, column=1, sticky="n", padx=(6, 14), pady=12)

    tk.Label(droite, text="ALIEN LUMINOSITÉ", bg=FOND, fg=ORANGE,
             font=("Segoe UI", 17, "bold")).pack(anchor="w")
    tk.Label(droite, bg=FOND, fg=GRIS, font=("Segoe UI", 9), wraplength=300, justify="left",
             text="Machine : " + (app.modele_machine() or "modèle non reconnu")).pack(anchor="w")
    titre = tk.Label(droite, bg=FOND, fg=TEXTE, font=("Segoe UI", 14, "bold"))
    titre.pack(anchor="w", pady=(10, 0))
    sous_titre = tk.Label(droite, bg=FOND, fg=GRIS, font=("Segoe UI", 9))
    sous_titre.pack(anchor="w")

    def boite(texte):
        cadre = tk.LabelFrame(droite, text=texte, bg=PANNEAU, fg=ORANGE, bd=1, relief="solid",
                              font=("Segoe UI", 10, "bold"), padx=8, pady=6)
        cadre.pack(fill="x", pady=(10, 0))
        return cadre

    # -- Fixe ou animation
    boite_mode = boite("Fixe ou animation")
    mode = tk.StringVar(value="fixe")
    boutons_mode = {}

    def changer_mode():
        sections[choix["section"]]["mode"] = mode.get()
        enregistrer_et_envoyer(f"{noms[choix['section']]} : {dict(app.MODES)[mode.get()]}.")

    for cle_mode, nom_mode in app.MODES:
        boutons_mode[cle_mode] = tk.Radiobutton(
            boite_mode, text=nom_mode, value=cle_mode, variable=mode, command=changer_mode,
            bg=PANNEAU, fg=TEXTE, selectcolor=FOND, activebackground=PANNEAU,
            activeforeground=TEXTE, anchor="w", font=("Segoe UI", 10))
        boutons_mode[cle_mode].pack(fill="x")

    en_direct = tk.Label(boite_mode, bg=PANNEAU, fg=ORANGE, font=("Segoe UI", 9),
                         wraplength=280, justify="left")

    def afficher_en_direct():
        """Ce que l'effet en direct mesure en ce moment (chaleur ou volume)."""
        mode_actuel = sections[choix["section"]].get("mode")
        if mode_actuel == "chaleur":
            nom = capteurs.PALIERS[DIRECT["palier"]][0]
            en_direct.configure(text=(DIRECT["texte_chaleur"] or "Lecture de la chaleur…") + f" — {nom}")
        elif mode_actuel == "son":
            barres = "▮" * round(DIRECT["son"] * 20)
            en_direct.configure(text=("Volume : " + (barres or "silence")) if DIRECT["son_lisible"]
                                else "Le son de l'ordinateur n'est pas lisible pour l'instant.")
        racine.after(120, afficher_en_direct)

    # -- Couleur
    boite_couleur = boite("Couleur")
    cible = tk.IntVar(value=1)                    # 1 = couleur, 2 = 2e couleur
    ligne_cible = tk.Frame(boite_couleur, bg=PANNEAU)
    pastilles = {}
    for numero, etiquette in ((1, "Couleur 1"), (2, "Couleur 2")):
        tk.Radiobutton(ligne_cible, text=etiquette, value=numero, variable=cible,
                       bg=PANNEAU, fg=TEXTE, selectcolor=FOND, activebackground=PANNEAU,
                       activeforeground=TEXTE, font=("Segoe UI", 10)).pack(side="left")
        pastilles[numero] = tk.Label(ligne_cible, width=3, relief="solid", bd=1)
        pastilles[numero].pack(side="left", padx=(0, 12))

    def choisir_couleur(couleur):
        couleur = [int(c) for c in couleur]
        cle = choix["section"]
        section = sections[cle]
        if cle == "barre" and choix["leds"]:
            section.setdefault("leds", {}).update({str(zone): couleur for zone in choix["leds"]})
            message = f"{len(choix['leds'])} lumière(s) de la barre : couleur appliquée."
        elif cible.get() == 2 and section.get("mode") in ("fondu", "poursuite"):
            section["couleur2"] = couleur
            message = f"{noms[cle]} : 2e couleur appliquée."
        else:
            section["couleur"] = couleur
            section["leds"] = {}                  # toute la partie reprend la même couleur
            message = f"{noms[cle]} : couleur appliquée."
        enregistrer_et_envoyer(message)

    def autre_couleur():
        resultat = colorchooser.askcolor(parent=racine)
        if resultat and resultat[0]:
            choisir_couleur(resultat[0])

    grille = tk.Frame(boite_couleur, bg=PANNEAU)
    grille.pack()
    for rang, (etiquette, couleur) in enumerate(app.PALETTE):
        tk.Button(grille, text=etiquette, width=8, bg=hexa(couleur), fg=texte_lisible(couleur),
                  activebackground=hexa(couleur), relief="flat", cursor="hand2",
                  command=lambda c=couleur: choisir_couleur(c)
                  ).grid(row=rang // 3, column=rang % 3, padx=2, pady=2)
    tk.Button(grille, text="Autre…", width=8, bg=FOND, fg=TEXTE, relief="flat", cursor="hand2",
              command=autre_couleur).grid(row=3, column=1, padx=2, pady=2)

    # -- Vitesse
    TITRE_VITESSE, TITRE_SON = "Vitesse de l'animation", "Sensibilité au son"
    boite_vitesse = boite(TITRE_VITESSE)
    vitesse = tk.IntVar(value=3)
    regle = tk.Scale(boite_vitesse, from_=1, to=5, orient="horizontal", variable=vitesse,
                     bg=PANNEAU, fg=TEXTE, troughcolor=FOND, highlightthickness=0,
                     activebackground=ORANGE, length=250, showvalue=False)
    regle.pack()
    bouts = tk.Frame(boite_vitesse, bg=PANNEAU)
    bouts.pack(fill="x")
    bout_gauche = tk.Label(bouts, text="Lent", bg=PANNEAU, fg=GRIS)
    bout_gauche.pack(side="left")
    bout_droit = tk.Label(bouts, text="Rapide", bg=PANNEAU, fg=GRIS)
    bout_droit.pack(side="right")

    def vitesse_bouge(_valeur):
        sections[choix["section"]]["vitesse"] = vitesse.get()     # l'image suit tout de suite

    def vitesse_lachee(_evenement):
        quoi = "sensibilité" if sections[choix["section"]].get("mode") == "son" else "vitesse"
        enregistrer_et_envoyer(f"{noms[choix['section']]} : {quoi} {vitesse.get()} sur 5.")

    regle.configure(command=vitesse_bouge)
    regle.bind("<ButtonRelease-1>", vitesse_lachee)

    def rafraichir_panneau():
        cle = choix["section"]
        section = sections[cle]
        titre.configure(text=noms[cle])
        if cle == "barre" and choix["leds"]:
            sous_titre.configure(text=f"{len(choix['leds'])} lumière(s) choisie(s) — "
                                      "clique une couleur pour elles seulement")
        else:
            sous_titre.configure(text=f"toute la partie ({len(section['lumieres'])} lumières)")
        mode.set(section.get("mode", "fixe"))
        vitesse.set(int(section.get("vitesse", 3)))
        boutons_mode["poursuite"].configure(state="normal" if cle == "barre" else "disabled")
        pastilles[1].configure(bg=hexa(section["couleur"]))
        pastilles[2].configure(bg=hexa(section.get("couleur2", (0, 0, 0))))
        if section.get("mode") in ("fondu", "poursuite"):
            ligne_cible.pack(before=grille, fill="x", pady=(0, 6))
        else:
            cible.set(1)
            ligne_cible.pack_forget()
        mode_actuel = section.get("mode", "fixe")
        # La chaleur choisit elle-même sa couleur : la palette ne sert pas.
        if mode_actuel == "chaleur":
            boite_couleur.pack_forget()
        else:
            boite_couleur.pack(after=boite_mode, fill="x", pady=(10, 0))
        if mode_actuel in ("fixe", "chaleur"):
            boite_vitesse.pack_forget()
        else:
            son = mode_actuel == "son"
            boite_vitesse.configure(text=TITRE_SON if son else TITRE_VITESSE)
            bout_gauche.configure(text="Peu" if son else "Lent")
            bout_droit.configure(text="Beaucoup" if son else "Rapide")
            boite_vitesse.pack(after=boite_couleur, fill="x", pady=(10, 0))
        if mode_actuel in app.MODES_EN_DIRECT:
            en_direct.pack(fill="x", pady=(4, 0))
        else:
            en_direct.pack_forget()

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
            seule = {zone: app.NOIR for zone in range(max(memoire["zones"], 256))}
            seule[lumiere] = app.COULEUR_TEST
            envoyer(f"Mode test : lumière {lumiere} allumée seule.", seule)
            cle = app.section_de(config, lumiere)
            actuel = noms[cle] if cle else "aucune section"
            info.set(f"Lumière {lumiere} sur {memoire['zones'] - 1} — rangée dans : {actuel}")

        def bouger(pas):
            numero.set(lire_numero() + pas)
            allumer()

        def ranger(cle):
            lumiere = lire_numero()
            for autre, _ in app.SECTIONS:
                lumieres = sections[autre]["lumieres"]
                if lumiere in lumieres:
                    lumieres.remove(lumiere)
            if cle:
                sections[cle]["lumieres"].append(lumiere)
                sections[cle]["lumieres"].sort()
            app.sauvegarder_config(config)
            rafraichir_panneau()
            bouger(1)

        def fermer():
            fenetre.destroy()
            config["a_ranger"] = False
            app.sauvegarder_config(config)
            if sections["barre"]["lumieres"] != lumieres_barre:
                relancer()                  # l'image doit être redessinée avec le nouveau rangement
                return
            envoyer("Toutes les couleurs sont appliquées.")

        tk.Label(
            fenetre, bg=FOND, fg=TEXTE, justify="left", font=("Segoe UI", 10),
            text="Tout le boîtier s'éteint, sauf la lumière choisie, qui s'allume en VERT.\n"
                 "Regarde ce qui s'allume, puis clique sur la bonne section.\n"
                 "Si rien ne s'allume, clique « Rien / suivante ».\n"
                 "Chaque changement prend 2 ou 3 secondes.\n"
                 "Plus vite au clavier : 1 = barre, 2 = fan, 3 = extraterrestre, 0 = rien.",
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
        for cle, nom in app.SECTIONS:
            tk.Button(rangement, text="C'est : " + nom, bg=ORANGE, fg="#000000", relief="flat",
                      command=lambda c=cle: ranger(c)).pack(side="left", padx=3)
        tk.Button(rangement, text="Rien / suivante", relief="flat",
                  command=lambda: ranger(None)).pack(side="left", padx=3)

        tk.Button(fenetre, text="Terminé", width=14, command=fermer).pack(pady=(10, 14))
        fenetre.protocol("WM_DELETE_WINDOW", fermer)
        for touche, cle in (("1", "barre"), ("2", "fan"), ("3", "logo"), ("0", None)):
            fenetre.bind(f"<KeyPress-{touche}>",
                         lambda evenement, c=cle: None if evenement.widget is saisie else ranger(c))
        fenetre.focus_set()
        allumer()

    def relancer():
        """Ferme et rouvre l'app (après un nouveau rangement des lumières)."""
        if getattr(sys, "frozen", False):
            commande = [sys.executable]
        else:
            commande = [sys.executable, str(Path(app.__file__).resolve())]
        try:
            subprocess.Popen(commande)
        except OSError:
            messagebox.showinfo("Alien Luminosité", "Ferme et rouvre l'app pour voir le nouveau rangement.")
            return
        racine.destroy()

    def partager():
        """Prépare le rangement de cette machine pour l'envoyer au projet (aide les autres)."""
        profil = {"modele": app.modele_machine(), "zones": memoire["zones"],
                  "sections": {cle: sections[cle]["lumieres"] for cle, _ in app.SECTIONS}}
        texte = json.dumps(profil, ensure_ascii=False)
        racine.clipboard_clear()
        racine.clipboard_append(texte)
        if messagebox.askyesno(
                "Partager mon rangement",
                "Le rangement de tes lumières est copié.\n\n"
                "Veux-tu ouvrir la page du projet pour l'envoyer ? Il contient seulement le "
                "nom du modèle et les numéros des lumières. Les prochains qui ont le même "
                "ordinateur n'auront rien à ranger."):
            webbrowser.open(app.DEPOT + "/issues/new?" + urllib.parse.urlencode({
                "title": "Rangement : " + (profil["modele"] or "modèle inconnu"),
                "body": "Rangement trouvé avec l'assistant :\n\n" + texte}))

    def premiere_fois():
        messagebox.showinfo(
            "Nouveau modèle",
            "Ton ordinateur n'est pas encore connu de l'app.\n\n"
            "On va trouver tes lumières ensemble : l'app les allume une à la fois en VERT, "
            "et tu dis ce qui s'allume. Ça se fait une seule fois.")
        mode_test()

    def diagnostic():
        lignes = []
        # Le moteur lâche le boîtier le temps du diagnostic : jamais deux connexions à la fois.
        if not moteur.lacher():
            lignes.append("Le moteur n'a pas lâché le boîtier à temps (un envoi était en cours). Réessaie.")
        try:
            with Controleur() as controleur:
                lignes.append("Contrôleur Alienware AW-ELC : trouvé et ouvert.")
                lignes.append(f"Micrologiciel : {controleur.micrologiciel()}")
                lignes.append(f"Nombre de zones : {controleur.nombre_zones()}")
                echanges = list(controleur.journal)
        except (ErreurControleur, OSError) as erreur:
            lignes.append(f"ERREUR : {erreur}")
            echanges = []
        finally:
            moteur.reprendre()
        if memoire["erreur"]:
            lignes.append(f"Dernière erreur d'envoi : {memoire['erreur']}")
        chaleur, texte_chaleur = capteurs.lire_chaleur()
        lignes.append(f"Chaleur : {texte_chaleur}")
        lignes.append("Son : " + ("lisible" if DIRECT["son_lisible"] else "non lisible"))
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

    # -- bas du panneau
    bas = tk.Frame(droite, bg=FOND)
    bas.pack(side="bottom", fill="x", pady=(14, 0))
    outils = tk.Frame(bas, bg=FOND)
    outils.pack(anchor="w")
    tk.Button(outils, text="Tout réappliquer", bg=ORANGE, fg="#000000", relief="flat",
              command=lambda: envoyer("Toutes les couleurs sont appliquées.")
              ).pack(side="left", padx=(0, 4))
    tk.Button(outils, text="Mode test", relief="flat", command=mode_test).pack(side="left", padx=4)
    tk.Button(outils, text="Diagnostic", relief="flat", command=diagnostic).pack(side="left", padx=4)
    tk.Button(bas, text="Partager mon rangement (aide les autres modèles)", relief="flat",
              command=partager).pack(anchor="w", pady=(6, 0))

    fichier = app.fichier_demarrage()
    au_demarrage = tk.BooleanVar(value=bool(fichier and fichier.exists()))

    def basculer_demarrage():
        try:
            reussi = app.regler_demarrage(au_demarrage.get())
        except OSError as erreur:
            reussi = False
            etat.set(f"Erreur : {erreur}")
        if reussi:
            etat.set("Démarrage avec Windows : " + ("activé." if au_demarrage.get() else "désactivé."))
        else:
            au_demarrage.set(False)

    tk.Checkbutton(
        bas, text="Remettre mes lumières au démarrage de Windows", variable=au_demarrage,
        command=basculer_demarrage, bg=FOND, fg=TEXTE, selectcolor=PANNEAU,
        activebackground=FOND, activeforeground=TEXTE,
        state="normal" if fichier else "disabled",
    ).pack(anchor="w", pady=(8, 0))
    tk.Label(bas, textvariable=etat, bg=FOND, fg="#aaaaaa", font=("Segoe UI", 9),
             wraplength=300, justify="left").pack(anchor="w", pady=(6, 0))

    montrer_selection()
    rafraichir_panneau()
    dessiner()
    surveiller_envoi()
    afficher_en_direct()
    # Au démarrage, on envoie les réglages : les effets en direct (chaleur, son) se mettent à vivre.
    if any(s.get("mode") in app.MODES_EN_DIRECT for s in sections.values()) and not config.get("a_ranger"):
        envoyer("Effets en direct démarrés.")
    if config.get("a_ranger"):
        racine.after(400, premiere_fois)
    racine.mainloop()
