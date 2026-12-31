# Musikquiz-Box - macht auf Wunsch des Displays ein scharfes Foto, sobald die Huelle ruhig vor der Kamera ist.
# Bis dahin liegt das laufende Kamerabild klein im Speicher, damit das Display es zeigen kann
import json
import os
import struct
import time

import cv2
import numpy as np

AUFTRAG = "/dev/shm/alpha-foto-auftrag"     # vom Display: {"nr", "drehen", "jetzt"}
FOTO = "/dev/shm/alpha-foto.jpg"
FERTIG = "/dev/shm/alpha-foto-fertig"       # ans Display: {"nr"}
LIVE = "/dev/shm/alpha-live"                # ans Display: Breite, Hoehe, Zustand, dann ein Byte je Bildpunkt
LEER, BEWEGT, RUHIG, FINSTER = range(4)     # Zustand
FRUEHESTENS, SPAETESTENS = 1.5, 20          # Sekunden nach dem Tippen
RUHE, RUHE_LEER = 1.2, 8                    # so lange ruhig: mit neuer Huelle im Bild, ohne Veraenderung
LIVE_B, LIVE_H = 320, 268                   # groesstes Livebild


def klein(bild):
    k = cv2.resize(bild, (64, 48), interpolation=cv2.INTER_AREA).astype(np.float32)
    return (k - k.mean()) / (k.std() + 8)


def loesche(datei):
    try:
        os.remove(datei)
    except OSError:
        pass


class Foto:
    def __init__(self):
        self.nr, self.seit, self.drehen = None, 0.0, 0
        self.neu_an()
        loesche(LIVE)

    def neu_an(self):
        self.erstes = self.vorher = self.bestes = self.still_seit = self.knopf = self.letztes = None

    @staticmethod
    def wartet():
        return os.path.exists(AUFTRAG)

    def sieh(self, bild):
        # Wird bei jedem Kamerabild gerufen und tut nur etwas, wenn ein Auftrag da ist
        try:
            with open(AUFTRAG) as f:
                a = json.load(f)
        except (OSError, ValueError):
            if self.nr is not None:
                loesche(LIVE)
            self.nr = None
            return
        jetzt = time.monotonic()
        if a.get("nr") != self.nr:
            self.nr, self.seit = a.get("nr"), jetzt
            self.neu_an()
        if a.get("drehen", 0) != self.drehen:
            self.drehen, self.seit, self.still_seit = a.get("drehen", 0), jetzt, None
        if a.get("jetzt") and self.knopf is None:
            self.knopf, self.bestes = jetzt, None
        if bild is None or bild is self.letztes:
            return
        self.letztes = bild
        h, b = bild.shape
        if b > 1600:                            # Pi-Kamera: nur die Mitte, dort ist die Huelle
            bild = bild[h // 6:h * 5 // 6, b // 6:b * 5 // 6]
        muster, dauer, finster = klein(bild), jetzt - self.seit, bild.std() < 8
        if self.erstes is None:
            self.erstes = muster
        still = self.vorher is not None and float(np.abs(muster - self.vorher).mean()) < 0.12
        neues = float(np.abs(muster - self.erstes).mean()) > 0.3
        self.vorher = muster
        if not still or finster:
            self.still_seit = None
            if self.knopf is None:
                self.bestes = None              # das ruhige Bild von eben zeigt etwas anderes
        elif self.still_seit is None:
            self.still_seit = jetzt
        ruhe = jetzt - self.still_seit if self.still_seit is not None else 0
        self.zeige(bild, FINSTER if finster else RUHIG if still and neues else BEWEGT if neues else LEER)
        if still or self.knopf is not None or dauer > SPAETESTENS:
            schaerfe = float(cv2.Laplacian(cv2.resize(bild, (640, 480), interpolation=cv2.INTER_AREA), cv2.CV_32F).var())
            if self.bestes is None or schaerfe > self.bestes[0]:
                self.bestes = schaerfe, bild.copy()
        if self.knopf is not None:
            fertig = jetzt - self.knopf > 0.6       # das Tippen wackelt, kurz das schaerfste Bild suchen
        else:
            fertig = dauer > SPAETESTENS or (dauer > FRUEHESTENS and ruhe >= (RUHE if neues else RUHE_LEER))
        if fertig and self.bestes:
            self.speichere(self.bestes[1])

    def zeige(self, bild, zustand):
        h, b = bild.shape
        if self.drehen % 2:
            h, b = b, h
        f = min(LIVE_B / b, LIVE_H / h)
        ziel = (round(h * f), round(b * f)) if self.drehen % 2 else (round(b * f), round(h * f))
        k = np.ascontiguousarray(np.rot90(cv2.resize(bild, ziel, interpolation=cv2.INTER_AREA), -self.drehen))
        with open(LIVE + ".neu", "wb") as f:
            f.write(struct.pack("<HHH", k.shape[1], k.shape[0], zustand) + k.tobytes())
        os.replace(LIVE + ".neu", LIVE)

    def speichere(self, bild):
        if bild.shape[1] > 1280:
            bild = cv2.resize(bild, (1280, round(bild.shape[0] * 1280 / bild.shape[1])), interpolation=cv2.INTER_AREA)
        cv2.imwrite(FOTO, np.ascontiguousarray(np.rot90(bild, -self.drehen)), [cv2.IMWRITE_JPEG_QUALITY, 85])
        with open(FERTIG + ".neu", "w") as f:
            json.dump({"nr": self.nr}, f)
        os.replace(FERTIG + ".neu", FERTIG)
        print("Foto fuer FredKI gemacht", flush=True)
        loesche(AUFTRAG)
