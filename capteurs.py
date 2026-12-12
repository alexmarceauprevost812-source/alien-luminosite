"""Ce que l'app « sent » de l'ordinateur : la chaleur et le son.

Aucune dépendance : la chaleur vient de nvidia-smi (fourni avec les pilotes NVIDIA),
le son vient du niveau de sortie de Windows (Core Audio), lu avec ctypes.
Tout échoue en douceur : si une mesure n'est pas disponible, la fonction rend None.
"""

import ctypes
import os
import subprocess
import uuid

# ------------------------------------------------------------------ chaleur

FROID, CHAUD = 40.0, 85.0          # °C de la carte graphique : bleu en bas, rouge en haut

# Du froid au chaud. La couleur change par paliers : le boîtier met 2 à 3 secondes
# à changer de couleur, on ne veut pas le faire travailler pour un demi-degré.
PALIERS = [
    ("froid", (0, 80, 255)),
    ("tiède", (0, 220, 120)),
    ("chaud", (255, 220, 0)),
    ("très chaud", (255, 100, 0)),
    ("brûlant", (255, 0, 0)),
]


def temperature_carte_graphique():
    """Température de la carte graphique NVIDIA en °C, ou None."""
    try:
        sortie = subprocess.run(
            ["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=4,
            creationflags=0x08000000 if os.name == "nt" else 0,     # pas de fenêtre noire
        )
        return float(sortie.stdout.strip().splitlines()[0])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


def charge_processeur(memoire={}):
    """Occupation du processeur de 0 à 1 depuis le dernier appel (Windows), ou None."""
    if os.name != "nt":
        return None
    try:
        temps = [ctypes.c_ulonglong() for _ in range(3)]
        if not ctypes.windll.kernel32.GetSystemTimes(*[ctypes.byref(t) for t in temps]):
            return None
        repos, noyau, usager = (t.value for t in temps)
        avant = memoire.get("avant")
        memoire["avant"] = (repos, noyau + usager)
        if not avant or noyau + usager == avant[1]:
            return None
        total = noyau + usager - avant[1]
        return max(0.0, min(1.0, 1 - (repos - avant[0]) / total))
    except (OSError, AttributeError):
        return None


def lire_chaleur():
    """Rend (niveau de 0 à 1, texte à afficher), ou (None, raison)."""
    degres = temperature_carte_graphique()
    if degres is not None:
        niveau = (degres - FROID) / (CHAUD - FROID)
        return max(0.0, min(1.0, niveau)), f"Carte graphique : {degres:.0f} °C"
    charge = charge_processeur()
    if charge is not None:
        return charge, f"Processeur occupé à {charge * 100:.0f} % (température non lisible)"
    return None, "Chaleur non lisible sur cet ordinateur"


def palier_de(niveau, actuel=None):
    """Numéro du palier pour un niveau de 0 à 1. `actuel` évite de clignoter entre
    deux paliers quand la mesure est juste sur la frontière."""
    if niveau is None:
        return 0 if actuel is None else actuel
    exact = niveau * len(PALIERS)
    if actuel is not None and abs(exact - (actuel + 0.5)) < 0.65:
        return actuel
    return max(0, min(len(PALIERS) - 1, int(exact)))


def couleur_chaleur(palier):
    return PALIERS[max(0, min(len(PALIERS) - 1, int(palier or 0)))][1]


# ---------------------------------------------------------------------- son

class NiveauSon:
    """Le volume de ce que l'ordinateur joue en ce moment, de 0 à 1.

    À créer et à utiliser dans le même fil d'exécution (règle de Windows pour COM).
    """

    def __init__(self):
        self.compteur = None
        self.essais = 0

    class _Guid(ctypes.Structure):
        _fields_ = [("octets", ctypes.c_ubyte * 16)]

    @classmethod
    def _guid(cls, texte):
        return cls._Guid((ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(texte).bytes_le))

    @staticmethod
    def _methode(objet, rang, resultat, *arguments):
        """La fonction numéro `rang` d'un objet COM."""
        table = ctypes.cast(objet, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        return ctypes.WINFUNCTYPE(resultat, ctypes.c_void_p, *arguments)(table[rang])

    def _liberer(self, objet):
        if objet:
            self._methode(objet, 2, ctypes.c_ulong)(objet)

    def _ouvrir(self):
        ole32 = ctypes.windll.ole32
        ole32.CoInitializeEx(None, 0)
        ole32.CoCreateInstance.argtypes = [
            ctypes.POINTER(self._Guid), ctypes.c_void_p, ctypes.c_ulong,
            ctypes.POINTER(self._Guid), ctypes.POINTER(ctypes.c_void_p)]
        ole32.CoCreateInstance.restype = ctypes.c_long
        liste = ctypes.c_void_p()
        sortie = ctypes.c_void_p()
        compteur = ctypes.c_void_p()
        try:
            if ole32.CoCreateInstance(
                    ctypes.byref(self._guid("BCDE0395-E52F-467C-8E3D-C4579291692E")), None, 23,
                    ctypes.byref(self._guid("A95664D2-9614-4F35-A746-DE8DB63617E6")),
                    ctypes.byref(liste)) < 0 or not liste:
                return None
            # La sortie audio par défaut (haut-parleurs ou casque), celle de la musique.
            if self._methode(liste, 4, ctypes.c_long, ctypes.c_int, ctypes.c_int,
                             ctypes.POINTER(ctypes.c_void_p))(
                                 liste, 0, 1, ctypes.byref(sortie)) < 0 or not sortie:
                return None
            if self._methode(sortie, 3, ctypes.c_long, ctypes.POINTER(self._Guid), ctypes.c_ulong,
                             ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(
                                 sortie, ctypes.byref(self._guid("C02216F6-8C67-4B5B-9D00-D008E73E0064")),
                                 23, None, ctypes.byref(compteur)) < 0 or not compteur:
                return None
            return compteur
        finally:
            self._liberer(sortie)
            self._liberer(liste)

    def lire(self):
        """Niveau de 0 à 1, ou None si le son n'est pas lisible."""
        if os.name != "nt":
            return None
        try:
            if self.compteur is None:
                if self.essais % 50:            # pas disponible : on réessaie de temps en temps
                    self.essais += 1
                    return None
                self.essais += 1
                self.compteur = self._ouvrir()
                if self.compteur is None:
                    return None
            valeur = ctypes.c_float()
            if self._methode(self.compteur, 3, ctypes.c_long, ctypes.POINTER(ctypes.c_float))(
                    self.compteur, ctypes.byref(valeur)) < 0:
                self.fermer()                   # casque débranché, sortie changée… on rouvrira
                return None
            return max(0.0, min(1.0, float(valeur.value)))
        except (OSError, AttributeError, ValueError):
            self.compteur = None
            return None

    def fermer(self):
        try:
            self._liberer(self.compteur)
        except (OSError, AttributeError):
            pass
        self.compteur = None
