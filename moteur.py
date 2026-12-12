"""Le moteur : le seul endroit de l'app qui parle au boîtier.

Un seul fil d'exécution envoie les couleurs ET fait vivre les effets en direct
(chaleur, son). Deux envois en même temps peuvent geler le contrôleur du boîtier :
en passant tout par ici, ça ne peut plus arriver.

- Chaleur : la couleur suit la température de la carte graphique, par paliers.
- Son : la luminosité suit le volume de ce que l'ordinateur joue. Rien n'est
  enregistré ni écouté : on lit seulement un niveau, comme l'aiguille d'un vumètre.
"""

import json
import queue
import threading
import time

import capteurs
from controleur import Controleur, ErreurControleur

# Mesures en direct, lues par la fenêtre pour l'aperçu.
DIRECT = {"chaleur": None, "texte_chaleur": "", "palier": 0, "son": 0.0, "son_lisible": True}

LUMINOSITE_MIN = 12          # % quand c'est le silence : la lumière ne s'éteint jamais tout à fait
ECART_MIN = 6                # on n'envoie pas un changement de luminosité plus petit que ça
PAUSE_CHALEUR = 5.0          # secondes entre deux lectures de température


def luminosite_pour(niveau, sensibilite=3):
    """Volume de 0 à 1 -> luminosité en %. La sensibilité (1 à 5) amplifie les sons faibles."""
    gain = {1: 0.8, 2: 1.2, 3: 1.8, 4: 2.6, 5: 4.0}.get(int(sensibilite), 1.8)
    force = min(1.0, max(0.0, niveau) * gain) ** 0.6
    return round(LUMINOSITE_MIN + (100 - LUMINOSITE_MIN) * force)


class Moteur(threading.Thread):
    def __init__(self, app, fabrique=Controleur, son=None):
        super().__init__(daemon=True)
        self.app = app
        self.fabrique = fabrique
        self.son = son
        self.resultats = queue.Queue()       # ("ok", (zones, journal), message) ou ("erreur", texte, message)
        self.demande = None                  # dernière demande d'envoi (la plus récente gagne)
        self.pause = threading.Event()       # le diagnostic demande au moteur de lâcher le boîtier
        self.libre = threading.Event()
        self.arret = False
        self.controleur = None
        self.zones = 0
        self.config = None                   # la dernière config envoyée, que les effets en direct suivent
        self.palier = None
        self.lissage = 0.0
        self.luminosites = {}                # section -> dernière luminosité envoyée pour le son
        self.prochaine_chaleur = 0.0
        self.erreurs = 0                     # erreurs de suite : plus il y en a, plus on attend

    # ---- appelé par la fenêtre

    def demander(self, config, surcharge=None, message="Lumières à jour."):
        self.demande = (json.loads(json.dumps(config)), surcharge, message)

    def occupe(self):
        return self.demande is not None

    # ---- le fil du moteur

    def _ouvrir(self):
        if self.controleur is None:
            self.controleur = self.fabrique()
            self.zones = self.controleur.nombre_zones()
        return self.controleur

    def _fermer(self):
        if self.controleur is not None:
            try:
                self.controleur.fermer()
            except OSError:
                pass
        self.controleur = None

    def _sections(self, mode):
        if not self.config:
            return []
        return [(cle, section) for cle, section in self.config["sections"].items()
                if section.get("mode") == mode and section.get("lumieres")]

    def _envoyer(self, config, surcharge, message):
        controleur = self._ouvrir()
        if any(s.get("mode") == "chaleur" for s in config["sections"].values()):
            self._lire_chaleur()
        controleur.appliquer(
            self.app.construire_groupes(config, self.zones, surcharge), config.get("luminosite", 100))
        # En mode test (surcharge), les effets en direct sont suspendus.
        self.config = None if surcharge else config
        self.luminosites = {}
        self.resultats.put(("ok", (self.zones, list(controleur.journal)), message))

    def _lire_chaleur(self):
        niveau, texte = capteurs.lire_chaleur()
        self.palier = capteurs.palier_de(niveau, self.palier)
        DIRECT.update(chaleur=niveau, texte_chaleur=texte, palier=self.palier)
        self.prochaine_chaleur = time.monotonic() + PAUSE_CHALEUR
        return self.palier

    def _vivre(self):
        """Un petit pas des effets en direct. Rend le temps à attendre avant le suivant."""
        attente = 0.3
        if self._sections("chaleur") and time.monotonic() >= self.prochaine_chaleur:
            avant = self.palier
            if self._lire_chaleur() != avant and self.demande is None:
                self.demande = (self.config, None, "Couleur ajustée à la chaleur : " + DIRECT["texte_chaleur"])
                return 0.0
        sonores = self._sections("son")
        if sonores:
            if self.son is None:
                self.son = capteurs.NiveauSon()
            niveau = self.son.lire()
            DIRECT["son_lisible"] = niveau is not None
            niveau = niveau or 0.0
            # Monte tout de suite avec le son, redescend doucement : ça suit le rythme sans trembler.
            self.lissage = niveau if niveau > self.lissage else self.lissage * 0.72 + niveau * 0.28
            DIRECT["son"] = self.lissage
            for cle, section in sonores:
                voulue = luminosite_pour(self.lissage, section.get("vitesse", 3))
                if abs(voulue - self.luminosites.get(cle, -100)) >= ECART_MIN:
                    self._ouvrir().regler_luminosite(voulue, section["lumieres"], delai=0.015)
                    self.luminosites[cle] = voulue
            attente = 0.03
        return attente

    def run(self):
        while not self.arret:
            if self.pause.is_set():
                self._fermer()
                self.libre.set()
                time.sleep(0.05)
                continue
            self.libre.clear()
            demande, self.demande = self.demande, None
            try:
                if demande:
                    self._envoyer(*demande)
                    attente = 0.02
                else:
                    attente = self._vivre()
                self.erreurs = 0
            except (ErreurControleur, OSError) as erreur:
                self._fermer()
                self.erreurs += 1
                self.resultats.put(("erreur", str(erreur), demande[2] if demande else "effet en direct"))
                # Un contrôleur qui ne répond plus ne doit pas être bombardé : on espace les essais.
                attente = 1.5 if demande else min(30.0, 3.0 * self.erreurs)
            except Exception as erreur:      # noqa: BLE001 — le moteur ne doit JAMAIS s'arrêter en silence
                self._fermer()
                self.erreurs += 1
                self.son = None
                self.resultats.put(("erreur", f"imprévu ({type(erreur).__name__}) : {erreur}",
                                    demande[2] if demande else "effet en direct"))
                attente = min(30.0, 3.0 * self.erreurs)
            time.sleep(attente)
        self._fermer()

    # ---- pour le diagnostic : emprunter le boîtier un instant

    def lacher(self, delai=6.0):
        """Demande au moteur de fermer sa connexion au boîtier. Vrai quand c'est fait."""
        self.libre.clear()
        self.pause.set()
        return self.libre.wait(delai) if self.is_alive() else True

    def reprendre(self):
        self.pause.clear()
