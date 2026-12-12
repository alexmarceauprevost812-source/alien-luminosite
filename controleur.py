"""Parle directement au contrôleur de lumières Alienware AW-ELC (USB 187c:0550).

Aucun logiciel Dell ni AlienFX requis : on envoie des rapports HID de 33 octets
au boîtier, avec les outils fournis par Windows (hid.dll, setupapi.dll).

Le protocole est celui décrit publiquement par les projets OpenRGB,
AlienFX-SDK et alien-lights (merci à eux). On n'utilise que l'emplacement
d'animation « volatile » (0xFFFF) : rien n'est écrit dans la mémoire du boîtier.
"""

import time

ID_VENDEUR = 0x187C
ID_PRODUIT = 0x0550
TAILLE = 33                      # taille d'un rapport, selon le protocole
ZONES_PAR_PAQUET = TAILLE - 5
ZONES_PAR_DEFAUT = 70            # Aurora ACT1250

CMD_RAPPORT = 0x20
CMD_ANIMATION = 0x21
CMD_ZONES = 0x23
CMD_ACTION = 0x24
CMD_LUMINOSITE = 0x26
ANIM_NOUVELLE = 0x0001
ANIM_JOUER = 0x0003
EMPLACEMENT_VOLATILE = 0xFFFF

MODE_COULEUR = 0x00
MODE_PULSE = 0x01
MODE_FONDU = 0x02


class ErreurControleur(RuntimeError):
    pass


class TransportWindows:
    """Ouvre le contrôleur comme périphérique HID et échange des rapports."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes

        self.ctypes = ctypes
        self.hid = ctypes.WinDLL("hid", use_last_error=True)
        self.setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
        self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.poignee = None
        self.taille_sortie = 0
        self.produit = ""                 # numéro USB du contrôleur ouvert
        self.taille_entree = 0
        self.collections = []      # ce que Windows expose, pour le diagnostic
        self.methode = None        # façon d'envoyer qui a fonctionné
        self.lecture = None        # façon de lire la réponse qui a fonctionné
        self.echecs = []           # essais ratés, pour le diagnostic

        class GUID(ctypes.Structure):
            _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD),
                        ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

        class DonneesInterface(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("guid", GUID),
                        ("flags", wintypes.DWORD), ("reserve", ctypes.c_void_p)]

        class Chevauchement(ctypes.Structure):   # OVERLAPPED
            _fields_ = [("interne", ctypes.c_void_p), ("interne_haut", ctypes.c_void_p),
                        ("position", wintypes.DWORD), ("position_haut", wintypes.DWORD),
                        ("evenement", ctypes.c_void_p)]

        class Capacites(ctypes.Structure):
            _fields_ = [("usage", wintypes.USHORT), ("page", wintypes.USHORT),
                        ("entree", wintypes.USHORT), ("sortie", wintypes.USHORT),
                        ("fonction", wintypes.USHORT), ("reste", wintypes.USHORT * 27)]

        self.GUID, self.DonneesInterface, self.Capacites = GUID, DonneesInterface, Capacites
        self.Chevauchement = Chevauchement

        vp, dw, bo = ctypes.c_void_p, wintypes.DWORD, wintypes.BOOL
        s, h, k = self.setupapi, self.hid, self.kernel32
        h.HidD_GetHidGuid.argtypes = [ctypes.POINTER(GUID)]
        h.HidD_GetHidGuid.restype = None
        s.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(GUID), vp, vp, dw]
        s.SetupDiGetClassDevsW.restype = vp
        s.SetupDiEnumDeviceInterfaces.argtypes = [
            vp, vp, ctypes.POINTER(GUID), dw, ctypes.POINTER(DonneesInterface)]
        s.SetupDiEnumDeviceInterfaces.restype = bo
        s.SetupDiGetDeviceInterfaceDetailW.argtypes = [
            vp, ctypes.POINTER(DonneesInterface), vp, dw, ctypes.POINTER(dw), vp]
        s.SetupDiGetDeviceInterfaceDetailW.restype = bo
        s.SetupDiDestroyDeviceInfoList.argtypes = [vp]
        k.CreateFileW.argtypes = [wintypes.LPCWSTR, dw, dw, vp, dw, dw, vp]
        k.CreateFileW.restype = vp
        k.CloseHandle.argtypes = [vp]
        h.HidD_GetPreparsedData.argtypes = [vp, ctypes.POINTER(vp)]
        h.HidD_GetPreparsedData.restype = ctypes.c_ubyte
        h.HidD_FreePreparsedData.argtypes = [vp]
        h.HidP_GetCaps.argtypes = [vp, ctypes.POINTER(Capacites)]
        h.HidP_GetCaps.restype = ctypes.c_long
        h.HidD_SetOutputReport.argtypes = [vp, vp, ctypes.c_ulong]
        h.HidD_SetOutputReport.restype = ctypes.c_ubyte
        h.HidD_GetInputReport.argtypes = [vp, vp, ctypes.c_ulong]
        h.HidD_GetInputReport.restype = ctypes.c_ubyte
        h.HidD_SetFeature.argtypes = [vp, vp, ctypes.c_ulong]
        h.HidD_SetFeature.restype = ctypes.c_ubyte
        for fonction in (k.WriteFile, k.ReadFile):
            fonction.argtypes = [vp, vp, dw, ctypes.POINTER(dw), ctypes.POINTER(Chevauchement)]
            fonction.restype = bo
        k.CreateEventW.argtypes = [vp, bo, bo, vp]
        k.CreateEventW.restype = vp
        k.ResetEvent.argtypes = [vp]
        k.WaitForSingleObject.argtypes = [vp, dw]
        k.WaitForSingleObject.restype = dw
        k.CancelIo.argtypes = [vp]
        k.GetOverlappedResult.argtypes = [
            vp, ctypes.POINTER(Chevauchement), ctypes.POINTER(dw), bo]
        k.GetOverlappedResult.restype = bo
        self.evenement = k.CreateEventW(None, True, False, None)

        self._ouvrir()

    def _chemins(self):
        ctypes = self.ctypes
        guid = self.GUID()
        self.hid.HidD_GetHidGuid(ctypes.byref(guid))
        liste = self.setupapi.SetupDiGetClassDevsW(ctypes.byref(guid), None, None, 0x12)
        if not liste or liste == ctypes.c_void_p(-1).value:
            return []
        chemins = []
        # Tous les contrôleurs Alienware : le bon est reconnu ensuite à la taille
        # de ses rapports (33 octets), peu importe le modèle du boîtier.
        motif = "vid_%04x&pid_" % ID_VENDEUR
        index = 0
        try:
            while True:
                interface = self.DonneesInterface()
                interface.cbSize = ctypes.sizeof(self.DonneesInterface)
                if not self.setupapi.SetupDiEnumDeviceInterfaces(
                        liste, None, ctypes.byref(guid), index, ctypes.byref(interface)):
                    break
                index += 1
                besoin = ctypes.c_ulong(0)
                self.setupapi.SetupDiGetDeviceInterfaceDetailW(
                    liste, ctypes.byref(interface), None, 0, ctypes.byref(besoin), None)
                if besoin.value < 8:
                    continue
                tampon = ctypes.create_string_buffer(besoin.value)
                ctypes.cast(tampon, ctypes.POINTER(ctypes.c_ulong))[0] = (
                    8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6)
                if not self.setupapi.SetupDiGetDeviceInterfaceDetailW(
                        liste, ctypes.byref(interface), tampon, besoin, None, None):
                    continue
                chemin = ctypes.wstring_at(ctypes.addressof(tampon) + 4)
                if motif in chemin.lower():
                    chemins.append(chemin)
        finally:
            self.setupapi.SetupDiDestroyDeviceInfoList(liste)
        connu = "pid_%04x" % ID_PRODUIT          # le modèle déjà vérifié passe en premier
        chemins.sort(key=lambda chemin: connu not in chemin.lower())
        return chemins

    def _ouvrir(self):
        ctypes = self.ctypes
        chemins = self._chemins()
        if not chemins:
            raise ErreurControleur(
                "Aucun contrôleur de lumières Alienware trouvé sur cet ordinateur.")
        invalide = ctypes.c_void_p(-1).value
        for chemin in chemins:
            poignee = self.kernel32.CreateFileW(
                chemin, 0xC0000000, 0x3, None, 3, 0x40000000, None)
            if not poignee or poignee == invalide:
                continue
            donnees = ctypes.c_void_p()
            capacites = self.Capacites()
            if self.hid.HidD_GetPreparsedData(poignee, ctypes.byref(donnees)):
                self.hid.HidP_GetCaps(donnees, ctypes.byref(capacites))
                self.hid.HidD_FreePreparsedData(donnees)
            self.collections.append(
                "page 0x%04x usage 0x%04x : entrée %d, sortie %d, fonction %d" % (
                    capacites.page, capacites.usage, capacites.entree,
                    capacites.sortie, capacites.fonction))
            if (self.poignee is None and capacites.sortie in (TAILLE, TAILLE + 1)
                    and capacites.entree in (TAILLE, TAILLE + 1)):
                self.poignee = poignee
                trouve = chemin.lower().find("pid_")
                self.produit = chemin[trouve + 4:trouve + 8].lower() if trouve >= 0 else ""
                self.taille_sortie = capacites.sortie
                self.taille_entree = capacites.entree
                continue
            self.kernel32.CloseHandle(poignee)
        if self.poignee is not None:
            return
        raise ErreurControleur(
            "Un appareil Alienware est là, mais pas un contrôleur de lumières que l'app "
            "connaît, ou bien il est occupé. "
            "Ferme AlienFX Control et Alienware Command Center, puis réessaie.")

    def _fichier(self, fonction, tampon, taille, attente_ms):
        """WriteFile ou ReadFile avec un délai maximum, pour ne jamais rester figé."""
        ctypes = self.ctypes
        chevauchement = self.Chevauchement()
        chevauchement.evenement = self.evenement
        self.kernel32.ResetEvent(self.evenement)
        transferes = ctypes.c_ulong(0)
        ctypes.set_last_error(0)
        if fonction(self.poignee, tampon, taille, ctypes.byref(transferes),
                    ctypes.byref(chevauchement)):
            return True, 0
        code = ctypes.get_last_error()
        if code != 997:                      # 997 = opération en cours
            return False, code
        if self.kernel32.WaitForSingleObject(self.evenement, attente_ms) != 0:
            self.kernel32.CancelIo(self.poignee)
            self.kernel32.GetOverlappedResult(
                self.poignee, ctypes.byref(chevauchement), ctypes.byref(transferes), True)
            return False, 1460               # délai dépassé
        if not self.kernel32.GetOverlappedResult(
                self.poignee, ctypes.byref(chevauchement), ctypes.byref(transferes), False):
            return False, ctypes.get_last_error()
        return True, 0

    def _ecrire(self, methode, tampon):
        ctypes = self.ctypes
        ctypes.set_last_error(0)
        if methode == "ecriture":
            return self._fichier(self.kernel32.WriteFile, tampon, self.taille_sortie, 2000)
        if methode == "rapport":
            reussi = self.hid.HidD_SetOutputReport(self.poignee, tampon, self.taille_sortie)
        else:
            reussi = self.hid.HidD_SetFeature(self.poignee, tampon, self.taille_sortie)
        return bool(reussi), ctypes.get_last_error()

    def _lire(self, methode, tampon):
        ctypes = self.ctypes
        ctypes.set_last_error(0)
        if methode == "lecture":
            return self._fichier(self.kernel32.ReadFile, tampon, self.taille_entree, 500)
        reussi = self.hid.HidD_GetInputReport(self.poignee, tampon, self.taille_entree)
        return bool(reussi), ctypes.get_last_error()

    def echanger(self, charge, delai):
        ctypes = self.ctypes
        # Sans identifiant de rapport, Windows veut un octet 0 devant les 33 octets.
        sortie = ctypes.create_string_buffer(self.taille_sortie)
        decalage = self.taille_sortie - TAILLE
        ctypes.memmove(ctypes.addressof(sortie) + decalage, bytes(charge), len(charge))
        # Selon le boîtier, Windows accepte l'une ou l'autre façon d'envoyer.
        methodes = [self.methode] if self.methode else ["rapport", "ecriture", "fonction"]
        echecs = []
        for methode in methodes:
            reussi, code = self._ecrire(methode, sortie)
            if reussi:
                self.methode = methode
                break
            echecs.append("%s : erreur Windows %d" % (methode, code))
        self.echecs += ["envoi " + echec for echec in echecs]
        if not self.methode or len(echecs) == len(methodes):
            raise ErreurControleur("Envoi refusé par le contrôleur (%s)." % " ; ".join(echecs))
        time.sleep(delai)
        for methode in ([self.lecture] if self.lecture else ["rapport", "lecture"]):
            entree = ctypes.create_string_buffer(self.taille_entree)
            reussi, code = self._lire(methode, entree)
            if reussi:
                self.lecture = methode
                return entree.raw[self.taille_entree - TAILLE:]
            self.echecs.append("lecture %s : erreur Windows %d" % (methode, code))
        del self.echecs[:-20]
        return b""

    def fermer(self):
        if self.poignee:
            self.kernel32.CloseHandle(self.poignee)
            self.poignee = None
        if self.evenement:
            self.kernel32.CloseHandle(self.evenement)
            self.evenement = None


class Controleur:
    """Commandes de haut niveau. `transport` doit offrir echanger() et fermer()."""

    def __init__(self, transport=None):
        self.transport = transport or TransportWindows()
        self.journal = []          # derniers échanges, pour le diagnostic

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.fermer()

    def fermer(self):
        self.transport.fermer()

    def _envoyer(self, charge, delai=0.07):
        charge = bytes(charge)
        if not 1 <= len(charge) <= TAILLE:
            raise ErreurControleur("Rapport de taille invalide.")
        reponse = self.transport.echanger(charge, delai)
        self.journal.append((charge.hex(), reponse.hex()))
        del self.journal[:-40]
        return reponse

    def _rapport(self, sous_commande):
        reponse = self._envoyer((0x03, CMD_RAPPORT, sous_commande))
        debut = reponse.find(bytes((0x03, CMD_RAPPORT, sous_commande)))
        return reponse[debut:] if debut >= 0 else b""

    def nombre_zones(self):
        reponse = self._rapport(0x02)
        if len(reponse) >= 6 and 1 <= reponse[5] <= 255:
            return reponse[5]
        return ZONES_PAR_DEFAUT

    def micrologiciel(self):
        reponse = self._rapport(0x00)
        if len(reponse) >= 6:
            return "%d.%d.%d" % (reponse[3], reponse[4], reponse[5])
        return "inconnu"

    def _animation(self, sous_commande):
        self._envoyer(
            (0x03, CMD_ANIMATION, sous_commande >> 8, sous_commande & 0xFF,
             EMPLACEMENT_VOLATILE >> 8, EMPLACEMENT_VOLATILE & 0xFF, 0, 0),
            delai=1.0 if sous_commande == ANIM_JOUER else 0.07,
        )

    def _choisir_zones(self, zones):
        self._envoyer(bytes((0x03, CMD_ZONES, 0x01, 0, len(zones))) + bytes(zones))

    def _ajouter_actions(self, actions):
        """actions : liste de (mode, durée, tempo, (r, g, b)), 3 par paquet."""
        for debut in range(0, len(actions), 3):
            charge = bytearray((0x03, CMD_ACTION))
            for mode, duree, tempo, (r, g, b) in actions[debut:debut + 3]:
                charge += bytes((mode, duree >> 8, duree & 0xFF,
                                 tempo >> 8, tempo & 0xFF, r, g, b))
            self._envoyer(charge)

    def regler_luminosite(self, pourcent, zones, delai=0.07):
        attenuation = 100 - max(0, min(100, int(pourcent)))
        zones = list(zones)
        for debut in range(0, len(zones), ZONES_PAR_PAQUET):
            paquet = zones[debut:debut + ZONES_PAR_PAQUET]
            self._envoyer(bytes((0x03, CMD_LUMINOSITE, attenuation, 0, len(paquet)))
                          + bytes(paquet), delai)

    def appliquer(self, groupes, luminosite=100):
        """groupes : liste de (zones, actions). Toutes les zones du boîtier
        doivent y figurer : une animation remplace tout ce qui jouait avant."""
        toutes = []
        self._animation(ANIM_NOUVELLE)
        for zones, actions in groupes:
            zones = sorted(set(zones))
            toutes += zones
            for debut in range(0, len(zones), ZONES_PAR_PAQUET):
                self._choisir_zones(zones[debut:debut + ZONES_PAR_PAQUET])
                self._ajouter_actions(actions)
        self._animation(ANIM_JOUER)
        self.regler_luminosite(luminosite, toutes)


def couleur_fixe(couleur):
    return [(MODE_COULEUR, 1, 2, tuple(int(c) for c in couleur))]
