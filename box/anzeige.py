# Musikquiz-Box - Anzeige und Touch fuer das kleine Display
import glob
import io
import json
import math
import mmap
import os
import queue
import random
import re
import struct
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np
import fredki
import mikro
import szenen
from PIL import Image, ImageDraw, ImageFont

# ---------------- Einstellungen ----------------
DREHEN = 0              # 180, falls das Bild auf dem Kopf steht
QUIZ = "http://127.0.0.1:8080"
B, H = 480, 320
# -----------------------------------------------

ORDNER = os.path.dirname(os.path.abspath(__file__))
KALIBRIERUNG = os.path.join(ORDNER, "touch.json")
# Farben: Hintergrund, Schrift, Taste, hervorgehobene Taste
FARBEN = {"hell": ("#f8f3e8", "#1b1712", "#e3d5ba", "#e0a93e"),
          "dunkel": ("#101626", "#ffffff", "#26345a", "#3c63bd"),
          "birke": ("#ecd5a8", "#24170b", "#fbf0d8", "#e79a4a"),
          "retro": ("#fbf0d6", "#2a1a12", "#f3d79f", "#f08a4b"),
          "bunt": ("#dff1fb", "#14202e", "#ffffff", "#ffcf3f")}
DESIGNS = (("hell", "Hell"), ("dunkel", "Dunkel"), ("birke", "Birke"), ("retro", "Retro"), ("bunt", "Bunt"))
KACHELN = {"retro": ("#f2b544", "#8fc7b8", "#f09a6a", "#d9c08a"),     # die grossen Tasten, reihum
           "bunt": ("#a8e6a1", "#ffc7dc", "#ffe27a", "#a9d8ff", "#d9c6ff", "#ffcfa3")}
ECKEN = {"birke": 5, "retro": 18, "bunt": 14}
RAENDER = {"birke": "#a8763e"}
AUSSEHEN = os.path.join(ORDNER, "aussehen.json")
grundbilder = {}


def setze_farben(name):
    global GRUND, TINTE, FLAECHE, AKTIV, aussehen
    GRUND, TINTE, FLAECHE, AKTIV = FARBEN[name]
    aussehen = name


def grundbild():
    # Leeres Blatt, bei manchen Designs mit Muster
    if aussehen not in grundbilder:
        bild = Image.new("RGB", (B, H), GRUND)
        d = ImageDraw.Draw(bild)
        if aussehen == "birke":         # Maserung
            for i in range(27):
                ton = ("#e2c793", "#e6cc9b", "#f2dfb8")[i * 7 % 3]
                d.line([(x, i * 12 + 4 + 3.5 * math.sin(x / 70 + i * 0.9) + 2 * math.sin(x / 23 + i * 2.3)) for x in range(-8, B + 9, 8)],
                       fill=ton, width=1 + i % 3)
        elif aussehen == "retro":       # Streifen am oberen Rand
            for i, ton in enumerate(("#d9552b", "#f08a4b", "#f2b544")):
                d.rectangle((0, i * 2, B, i * 2 + 1), fill=ton)
        grundbilder.clear()
        grundbilder[aussehen] = bild
    return grundbilder[aussehen].copy()


def kachel(i):
    farben = KACHELN.get(aussehen)
    return farben[i % len(farben)] if farben else FLAECHE


def kasten(d, x1, y1, x2, y2, farbe, ecken=8):
    d.rounded_rectangle((x1, y1, x2, y2), min(ECKEN.get(aussehen, ecken), (y2 - y1) // 2), fill=farbe,
                        outline=RAENDER.get(aussehen), width=2)


try:
    with open(AUSSEHEN) as f:
        setze_farben(json.load(f))
except (OSError, ValueError, KeyError, TypeError):
    setze_farben("hell")
SCHRIFT = "/usr/share/fonts/truetype/dejavu/DejaVuSans%s.ttf"
RUBRIKEN = [("Gemischt", "gemischt"), ("80er / 90er", "8090"), ("2000 - 2025", "2000"), ("Indie", "indie")]
schriften = {}
try:
    ORTSZEIT = ZoneInfo("Europe/Berlin")
except Exception:
    ORTSZEIT = None         # dann gilt die Zeitzone des Systems


def schrift(groesse, fett=True):
    if (groesse, fett) not in schriften:
        schriften[groesse, fett] = ImageFont.truetype(SCHRIFT % ("-Bold" if fett else ""), groesse)
    return schriften[groesse, fett]


# ---------------- Bild zeichnen ----------------
def umbruch(text, f, breite, zeilen):
    fertig, zeile, worte = [], "", text.split()
    for i, wort in enumerate(worte):
        probe = (zeile + " " + wort).strip()
        if f.getlength(probe) <= breite or not zeile:
            zeile = probe
            continue
        if len(fertig) == zeilen - 1:
            while zeile and f.getlength(zeile + " ...") > breite:
                zeile = zeile.rpartition(" ")[0]
            return fertig + [zeile + " ..."]
        fertig.append(zeile)
        zeile = wort
    return fertig + [zeile] if zeile else fertig


def passend(text, groesse, kleinste, breite, zeilen):
    # Groesste Schrift, bei der nichts abgeschnitten wird
    while True:
        teile = umbruch(text, schrift(groesse), breite, zeilen)
        if groesse <= kleinste or (not teile[-1].endswith(" ...") and all(schrift(groesse).getlength(t) <= breite for t in teile)):
            return groesse, teile
        groesse -= 2


def zeichne(z, frage_aus=False, lesen=False, ohne_netz=False):
    # Liefert das Bild und die Tasten [(x1, y1, x2, y2, Befehl)]
    bild = grundbild()
    d = ImageDraw.Draw(bild)
    tasten = []

    def taste(x1, y1, x2, y2, text, befehl, farbe=None, groesse=20):
        kasten(d, x1, y1, x2, y2, farbe or AKTIV, 10)
        d.text(((x1 + x2) / 2, (y1 + y2) / 2), text, font=schrift(groesse), anchor="mm", fill=TINTE)
        tasten.append((x1, y1, x2, y2, befehl))

    phase = z.get("phase") if z else None
    if not z:
        d.text((B / 2, H / 2), "Musikbox startet ...", font=schrift(26), fill=TINTE, anchor="mm")
        return bild, tasten
    if phase == "aus":
        d.text((B / 2, 120), "Bis bald!", font=schrift(36), fill=TINTE, anchor="mm")
        d.text((B / 2, 180), "Strom erst trennen, wenn", font=schrift(20, False), fill=TINTE, anchor="mm")
        d.text((B / 2, 208), "die grüne Lampe aus bleibt.", font=schrift(20, False), fill=TINTE, anchor="mm")
        return bild, tasten
    if frage_aus:
        d.text((B / 2, 90), "Wirklich ausschalten?", font=schrift(30), fill=TINTE, anchor="mm")
        taste(20, 170, 230, 270, "Ja, aus", "aus", AKTIV, 26)
        taste(250, 170, 460, 270, "Nein", "zurueck", FLAECHE, 26)
        return bild, tasten
    if phase in ("bereit", "nichts"):
        taste(8, 8, 84, 62, "Menü", "m_start", FLAECHE, 19)
        d.text((240, 28), "Radio-Quiz", font=schrift(32), fill=TINTE, anchor="mm")
        unten = "Kein Lied gefunden, bitte noch einmal" if phase == "nichts" else "%d Lieder vorbereitet" % z.get("vorrat", 0)
        if ohne_netz:
            unten = "Kein WLAN: bitte in den Einstellungen verbinden"
        d.text((240, 62), unten, font=schrift(16, False), fill=TINTE, anchor="mm")
        for i, (name, kennung) in enumerate(RUBRIKEN):
            x, y = 12 + (i % 2) * 234, 92 + (i // 2) * 112
            taste(x, y, x + 222, y + 100, name, "radio:" + kennung, kachel(i), 26)
        return bild, tasten

    # Kopfzeile: zurueck, Sender, Lautstaerke
    taste(8, 8, 74, 58, "Menü", "stopp", FLAECHE, 17)
    taste(346, 8, 406, 58, "-", "leiser", FLAECHE, 30)
    taste(412, 8, 472, 58, "+", "lauter", FLAECHE, 30)
    d.text((210, 23), z.get("rubrik", ""), font=schrift(17), fill=TINTE, anchor="mm")
    f = schrift(14, False)
    d.text((210, 45), (umbruch(z.get("sender", ""), f, 250, 1) or [""])[0], font=f, fill=TINTE, anchor="mm")

    l = z.get("loesung")
    karten = z.get("rubrik") == "Quizkarten"
    if phase == "karte":
        d.text((B / 2, 150), "Nächste Karte zeigen", font=schrift(30), fill=TINTE, anchor="mm")
        d.text((B / 2, 195), z.get("hinweis") or "Den QR-Code ruhig vor die Kamera halten", font=schrift(18, False), fill=TINTE, anchor="mm")
    elif phase == "aufgeloest" and l:
        info = l.get("info", "")
        quelle = "Wikipedia, übersetzt von FredKI" if l.get("uebersetzt") else "Wikipedia"
        if lesen and info:          # Text gross ueber das ganze Display
            bild = grundbild()
            d = ImageDraw.Draw(bild)
            tasten.clear()
            for groesse in (22, 20, 18):
                zeilen = umbruch(info + " (%s)" % quelle, schrift(groesse, False), 456, 99)
                if len(zeilen) * (groesse + 5) <= 244:
                    break
            for i, zeile in enumerate(zeilen[:244 // (groesse + 5)]):
                d.text((12, 8 + i * (groesse + 5)), zeile, font=schrift(groesse, False), fill=TINTE)
            taste(120, 260, 360, 314, "Zurück", "zurueck", AKTIV)
            return bild, tasten
        jahr = l.get("jahr") or ("Jahr wird gesucht ..." if l.get("sucht") else "Jahr unbekannt")
        d.text((B / 2, 84), jahr, font=schrift(42 if len(jahr) < 6 else 24), fill=TINTE, anchor="mm")
        groesse, teile = passend(l["titel"], 23, 16, 456, 1)
        d.text((B / 2, 119), teile[0], font=schrift(groesse), fill=TINTE, anchor="mm")
        groesse, teile = passend(l["interpret"], 18, 14, 456, 1)
        d.text((B / 2, 143), teile[0], font=schrift(groesse), fill=TINTE, anchor="mm")
        if info:
            f = schrift(18, False)
            for i, zeile in enumerate(umbruch(info, f, 460, 3)):
                d.text((B / 2, 171 + i * 22), zeile, font=f, fill=TINTE, anchor="mm")
            d.text((B / 2, 240), "Text antippen zum Weiterlesen (%s)" % quelle, font=schrift(13, False), fill=TINTE, anchor="mm")
            tasten.append((0, 158, 480, 248, "lesen"))
        elif l.get("dolmetscht"):
            d.text((B / 2, 200), "FredKI übersetzt den Text ...", font=schrift(18, False), fill=TINTE, anchor="mm")
        taste(8, 256, 236, 312, "Stopp" if z.get("laeuft") else "Weiterhören", "pause", FLAECHE)
        taste(244, 256, 472, 312, "Nächste Karte" if karten else "Nächstes Lied", "weiter")
    elif phase in ("spielt", "gestoppt"):
        d.text((B / 2, 140), "?", font=schrift(100), fill=TINTE, anchor="mm")
        frage = "Gestoppt - jetzt raten!" if phase == "gestoppt" else "Wer singt? Welches Lied? Welches Jahr?"
        d.text((B / 2, 212), frage, font=schrift(18, False), fill=TINTE, anchor="mm")
        taste(8, 240, 158, 312, "Weiter" if phase == "gestoppt" else "Stopp", "pause")
        taste(165, 240, 315, 312, "Auflösung", "aufloesung")
        taste(322, 240, 472, 312, "Nächste" if karten else "Nächstes", "weiter", FLAECHE)
    else:
        text = "Einen Moment ..." if phase == "nachschlagen" else "Suche ein Lied ..."
        d.text((B / 2, 175), text, font=schrift(28), fill=TINTE, anchor="mm")
    return bild, tasten


def zeichne_kreuz(x, y, nummer):
    bild = Image.new("RGB", (B, H), GRUND)
    d = ImageDraw.Draw(bild)
    d.text((B / 2, 135), "Touch einrichten (%d von 4)" % nummer, font=schrift(24), fill=TINTE, anchor="mm")
    d.text((B / 2, 170), "Bitte genau auf das Kreuz tippen", font=schrift(18, False), fill=TINTE, anchor="mm")
    d.line((x - 18, y, x + 18, y), fill=TINTE, width=3)
    d.line((x, y - 18, x, y + 18), fill=TINTE, width=3)
    return bild


# ---------------- Display und Touch ----------------
def finde(muster, name):
    for datei in sorted(glob.glob(muster)):
        try:
            with open(datei) as f:
                if name in f.read().lower():
                    return datei
        except OSError:
            pass
    return None


def rgb565(bild):
    a = np.asarray(bild, dtype=np.uint16)
    return (((a[..., 0] >> 3) << 11) | ((a[..., 1] >> 2) << 5) | (a[..., 2] >> 3)).astype("<u2")


def sende_bild(bild, geraet):
    if DREHEN:
        bild = bild.rotate(DREHEN)
    with open(geraet, "r+b", buffering=0) as f:
        f.write(rgb565(bild).tobytes())


class Schnellbild:
    # Schickt beim Scrollen nur den Bereich der Liste und wartet, bis er wirklich zu sehen ist
    def __init__(self, geraet):
        self.datei = open(geraet, "r+b", buffering=0)
        try:
            self.speicher = mmap.mmap(self.datei.fileno(), B * H * 2)
        except (OSError, ValueError):
            self.datei.close()
            raise
        self.feld = np.frombuffer(self.speicher, dtype="<u2").reshape(H, B)

    def zeige(self, liste):
        # liste: Bildpunkte ab Zeile OBEN bis zum unteren Rand
        if liste is None:
            return
        if DREHEN:
            self.feld[:H - OBEN] = liste[::-1, ::-1]
        else:
            self.feld[OBEN:] = liste
        self.warte()

    def warte(self):
        try:
            os.fsync(self.datei.fileno())
        except OSError:
            time.sleep(0.1)

    def schliesse(self):
        self.feld = None
        self.speicher.close()
        self.datei.close()


beruehrt = queue.Queue()


class Zug:
    # Eine Beruehrung auf einer Seite zum Scrollen. Laeuft mit, solange der Finger liegt
    def __init__(self):
        self.punkte, self.unten = [], True      # (Zeit, x, y), Messwerte roh


scrollt = threading.Event()     # gesetzt, solange eine Liste zum Scrollen zu sehen ist


def mitte(werte):
    return tuple(sorted(w[i] for w in werte)[len(werte) // 2] for i in (0, 1))


def lies_touch(strom):
    # Meldet pro Beruehrung einmal den mittleren Messwert (roh), auf Listen einen Zug
    format_ = "llHHi"
    groesse = struct.calcsize(format_)
    x = y = None
    unten, gemeldet, werte, zug = False, False, [], None
    while True:
        daten = strom.read(groesse)
        if not daten or len(daten) < groesse:
            return
        _, _, art, code, wert = struct.unpack(format_, daten)
        if art == 3 and code == 0:
            x = wert
        elif art == 3 and code == 1:
            y = wert
        elif art == 1 and code == 0x14A:
            if wert:
                unten, gemeldet, werte = True, False, []
                zug = Zug() if scrollt.is_set() else None
            else:
                if zug:
                    if werte and not zug.punkte:        # ganz kurz angetippt
                        zug.punkte.append((time.monotonic(),) + mitte(werte))
                        beruehrt.put(zug)
                    zug.unten = False
                elif werte and not gemeldet:
                    beruehrt.put(tuple(np.median(werte, axis=0)))
                unten = False
        elif art == 0 and unten and x is not None and y is not None:
            werte.append((x, y))
            if zug:
                if len(werte) >= 4:     # Mittelwert gegen das Zittern der Messwerte
                    werte = werte[-5:]
                    zug.punkte.append((time.monotonic(),) + mitte(werte[1:]))
                    if not gemeldet:
                        gemeldet = True
                        beruehrt.put(zug)
            elif len(werte) >= 5 and not gemeldet:
                beruehrt.put(tuple(np.median(werte[1:], axis=0)))
                gemeldet = True


def berechne(roh, ziele):
    # Umrechnung Messwert -> Bildpunkt, egal wie das Display gedreht ist
    m = np.array([[x, y, 1] for x, y in roh], float)
    k, *_ = np.linalg.lstsq(m, np.array(ziele, float), rcond=None)
    return k, float(np.abs(m @ k - np.array(ziele)).max())


def richte_ein(geraet):
    ziele = [(40, 40), (440, 40), (440, 280), (40, 280)]
    while True:
        roh = []
        for i, (x, y) in enumerate(ziele):
            sende_bild(zeichne_kreuz(x, y, i + 1), geraet)
            time.sleep(0.6)
            while not beruehrt.empty():
                beruehrt.get()
            roh.append(beruehrt.get())
        k, abweichung = berechne(roh, ziele)
        print("Touch eingerichtet, Abweichung %.0f Punkte" % abweichung, flush=True)
        if abweichung < 25:
            with open(KALIBRIERUNG, "w") as f:
                json.dump(k.tolist(), f)
            return k


# ---------------- Einstellungen: WLAN und Spotify ----------------
SPOTIFY = "http://127.0.0.1:3678"
SPOTIFY_ORDNER = os.path.expanduser("~/.config/go-librespot")
SPOTIFY_DA = os.path.exists(os.path.join(SPOTIFY_ORDNER, "config.yml"))    # Spotify ist freiwillig
WLAN_HELFER = ["sudo", "-n", "/usr/local/sbin/alpha-wlan"]
WLAN_MODUS = "/dev/shm/alpha-wlan-modus"    # frisch = Scanner darf WLAN-Codes annehmen
WLAN_CODE = "/dev/shm/alpha-wlan-code"
EBENEN = {
    "klein": ("1234567890", "qwertzuiop", "asdfghjkl-", "yxcvbnm"),
    "gross": ("1234567890", "QWERTZUIOP", "ASDFGHJKL_", "YXCVBNM"),
    "zeichen": ("!\"#$%&'()*", "+,-./:;<=>", "?@[\\]^_`{|", "}~"),
}


def hat_netz():
    try:
        with open("/proc/net/route") as f:
            return any(zeile.split()[1:2] == ["00000000"] for zeile in f)
    except OSError:
        return True


def lies_wlan_code(text):
    # WIFI:T:WPA;S:Name;P:Passwort;; - Sonderzeichen sind mit \ geschuetzt
    if not text.upper().startswith("WIFI:"):
        return None
    werte = {}
    for feld in re.findall(r"((?:\\.|[^;\\])+)", text[5:], re.S):
        art, _, wert = feld.partition(":")
        werte[art.upper()] = re.sub(r"\\(.)", r"\1", wert, flags=re.S)
    if not werte.get("S"):
        return None
    offen = werte.get("T", "").lower() in ("", "nopass")
    return {"ssid": werte["S"], "passwort": "" if offen else werte.get("P", ""),
            "versteckt": werte.get("H", "").lower() == "true"}


def wlan_helfer(auftrag, zeit=100):
    # Das Passwort geht ueber die Eingabe, nicht ueber die Befehlszeile
    try:
        lauf = subprocess.run(WLAN_HELFER, input=json.dumps(auftrag), capture_output=True, text=True, timeout=zeit)
        return json.loads(lauf.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired) as fehler:
        print("WLAN-Helfer:", type(fehler).__name__, flush=True)
        return {"ok": False, "grund": "Der WLAN-Dienst antwortet nicht"}


def spotify_dienst(befehl):
    return subprocess.run(["sudo", "-n", "/usr/bin/systemctl", befehl, "alpha-player"], check=False).returncode == 0


def spotify_frage(pfad, zeit=3):
    # None = keine Antwort oder nichts vorhanden
    try:
        with urllib.request.urlopen(SPOTIFY + pfad, timeout=zeit) as r:
            return json.load(r) if r.status == 200 else None
    except (OSError, ValueError):
        return None


def spotify_angemeldet(datei):
    try:
        with open(os.path.join(SPOTIFY_ORDNER, datei)) as f:
            return bool((json.load(f).get("credentials") or {}).get("username"))
    except (OSError, ValueError, AttributeError):
        return False


def spotify_zurueck():
    # Abgebrochener Kontowechsel: die alte Anmeldung wieder einsetzen
    alt, neu = (os.path.join(SPOTIFY_ORDNER, n) for n in ("state_wechsel.json", "state.json"))
    if not os.path.exists(alt):
        return
    if spotify_angemeldet("state.json"):
        os.remove(alt)              # Wechsel war erfolgreich
        return
    spotify_dienst("stop")
    os.replace(alt, neu)
    spotify_dienst("start")


def spotify_neu():
    spotify_dienst("stop")
    if spotify_angemeldet("state.json"):
        os.replace(os.path.join(SPOTIFY_ORDNER, "state.json"), os.path.join(SPOTIFY_ORDNER, "state_wechsel.json"))
    spotify_dienst("start")


def qr_bild(text, groesse):
    try:
        import qrcode
    except ImportError:
        return None
    code = qrcode.QRCode(border=4, error_correction=qrcode.constants.ERROR_CORRECT_L)
    code.add_data(text)
    code.make(fit=True)
    felder = code.get_matrix()
    n = len(felder)
    bild = Image.new("L", (n, n), 255)
    bild.putdata([0 if feld else 255 for zeile in felder for feld in zeile])
    return bild.resize((n * (groesse // n),) * 2, Image.NEAREST).convert("RGB")


class Einstellungen:
    def __init__(self, feier):
        self.feier = feier
        self.seite = None           # None = zu
        self.stand = 0              # zaehlt hoch, wenn neu gezeichnet werden muss
        self.netz = {}
        self.netze, self.grund = None, ""
        self.blatt = 0
        self.wahl = None
        self.passwort, self.ebene = "", "klein"
        self.ergebnis = {}
        self.konto = self.code = None
        self.wechsel = False
        self.tastaturen = {}
        self.sperre = threading.Lock()  # nur ein Auftrag am Player gleichzeitig
        threading.Thread(target=self.wache, daemon=True).start()

    def gehe(self, seite):
        self.seite = seite
        self.stand += 1

    def nebenher(self, funktion, *werte):
        def lauf():
            try:
                funktion(*werte)
            except Exception as fehler:
                print("Einstellungen:", type(fehler).__name__, fehler, flush=True)
                self.gehe("menue")
        threading.Thread(target=lauf, daemon=True).start()

    # ---- im Hintergrund ----
    def wache(self):
        with self.sperre:
            spotify_zurueck()       # falls beim Kontowechsel der Strom weg war
        while True:
            time.sleep(1)
            try:
                if self.seite == "wlan":
                    with open(WLAN_MODUS, "w"):
                        pass
                    os.utime(WLAN_MODUS)
                    if os.path.exists(WLAN_CODE):
                        with open(WLAN_CODE) as f:
                            wlan = lies_wlan_code(f.read())
                        os.remove(WLAN_CODE)
                        if wlan:
                            self.verbinde(wlan)
                elif self.seite == "spotify":
                    self.sieh_nach_spotify()
            except Exception as fehler:
                print("Einstellungen:", type(fehler).__name__, fehler, flush=True)

    def sieh_nach_spotify(self):
        with self.sperre:
            konto = spotify_frage("/status")
            code = None if konto else spotify_frage("/auth/code")
            if konto and self.wechsel and spotify_angemeldet("state.json"):
                self.wechsel = False
                spotify_zurueck()   # raeumt die alte Anmeldung weg
        konto = konto and (konto.get("username") or "?")
        if (konto, code) != (self.konto, self.code):
            self.konto, self.code = konto, code
            self.stand += 1

    def hole_wlan_stand(self):
        self.netz = wlan_helfer({"art": "stand"}, 15)
        self.stand += 1

    def suche_netze(self):
        self.netze, self.blatt = None, 0
        self.gehe("netze")
        antwort = wlan_helfer({"art": "liste"}, 100)
        self.grund = antwort.get("grund", "Bitte noch einmal suchen.")
        self.netze = antwort.get("netze", [])
        self.stand += 1

    def verbinde(self, wlan):
        self.wahl = wlan
        self.gehe("verbinde")
        self.nebenher(self.verbinde_wirklich, wlan)

    def verbinde_wirklich(self, wlan):
        self.ergebnis = wlan_helfer({"art": "verbinde", **wlan}, 240)
        self.passwort = ""
        self.gehe("ergebnis")

    def wechsle_konto(self):
        with self.sperre:
            self.wechsel = True
            self.konto = self.code = None
            spotify_neu()
        self.stand += 1

    def brich_wechsel_ab(self):
        with self.sperre:
            self.wechsel = False
            self.konto = self.code = None
            spotify_zurueck()

    # ---- Tasten ----
    def taste(self, befehl):
        art, _, wert = befehl.partition(":")
        self.stand += 1
        if art == "e_zu":
            self.seite = None
        elif art == "e_menue":
            if self.wechsel:
                self.nebenher(self.brich_wechsel_ab)
            self.gehe("menue")
        elif art == "e_farben":
            setze_farben(wert)
            schreibe_liste(AUSSEHEN, aussehen)
            self.tastaturen.clear()
            self.feier.musik.farben_neu()
            wetterbilder.clear()
        elif art in ("e_ende", "e_standby", "e_bilder", "e_aussehen"):
            self.gehe(art[2:])
        elif art == "e_ruhe":
            self.feier.musik.standby.waehle(int(wert))
        elif art == "e_ruhebild":
            self.feier.musik.standby.waehle_bild(wert)
        elif art == "e_ansehen":
            self.seite = None
            self.feier.musik.ruhe()
        elif art == "e_feier":
            self.feier.waehle(wert)
        elif art == "e_wlan":
            for datei in (WLAN_CODE,):
                if os.path.exists(datei):
                    os.remove(datei)
            self.netz = {}
            self.gehe("wlan")
            self.nebenher(self.hole_wlan_stand)
        elif art == "e_netze":
            self.nebenher(self.suche_netze)
        elif art == "e_blatt":
            self.blatt += 1
        elif art == "e_netz" and int(wert) < len(self.netze or []):
            netz = self.netze[int(wert)]
            self.wahl = {"ssid": netz["ssid"], "passwort": "", "versteckt": False}
            if netz["offen"]:
                self.verbinde(self.wahl)
            else:
                self.passwort, self.ebene = "", "klein"
                self.gehe("tastatur")
        elif art == "e_nochmal":
            self.passwort, self.ebene = "", "klein"
            self.gehe("tastatur")
        elif art == "e_ebene":
            self.ebene = wert
        elif art == "e_z":
            self.passwort = (self.passwort + befehl[4:])[:63]
            if self.ebene == "gross":
                self.ebene = "klein"
        elif art == "e_weg":
            self.passwort = self.passwort[:-1]
        elif art == "e_ok" and len(self.passwort) >= 8:
            self.verbinde({**self.wahl, "passwort": self.passwort})
        elif art == "e_spotify":
            self.konto = self.code = None
            self.gehe("spotify")
        elif art == "e_konto":
            self.gehe("konto")
        elif art == "e_konto_ja":
            self.wechsel, self.konto, self.code = True, None, None
            self.gehe("spotify")
            self.nebenher(self.wechsle_konto)

    # ---- Bilder ----
    def tastatur(self):
        # Der feste Teil wird nur einmal je Ebene gezeichnet, das spart Zeit
        if self.ebene not in self.tastaturen:
            m = Maler()
            for r, zeichen in enumerate(EBENEN[self.ebene]):
                x0 = 72 if r == 3 else 0
                for i, z in enumerate(zeichen):
                    m.taste(x0 + i * 48 + 2, 52 + r * 53, x0 + i * 48 + 46, 101 + r * 53, z, "e_z:" + z, FLAECHE, 22)
            m.taste(2, 211, 70, 260, "abc" if self.ebene == "gross" else "ABC",
                    "e_ebene:" + ("klein" if self.ebene == "gross" else "gross"), AKTIV, 18)
            m.taste(412, 211, 478, 260, "<-", "e_weg", AKTIV, 22)
            m.taste(2, 266, 118, 316, "Abbrechen", "e_wlan", FLAECHE, 16)
            andere = "klein" if self.ebene == "zeichen" else "zeichen"
            m.taste(122, 266, 208, 316, "abc" if andere == "klein" else "!?#", "e_ebene:" + andere, AKTIV, 18)
            m.taste(212, 266, 338, 316, "Leerzeichen", "e_z: ", FLAECHE, 15)
            m.taste(342, 266, 478, 316, "Verbinden", "e_ok", AKTIV, 19)
            self.tastaturen[self.ebene] = m
        fest = self.tastaturen[self.ebene]
        m = Maler(fest.bild.copy())
        m.tasten = fest.tasten
        m.text(240, 11, "Passwort für " + self.wahl["ssid"] + (" (mindestens 8 Zeichen)" if len(self.passwort) < 8 else ""), 13, False)
        m.d.rectangle((4, 21, 476, 48), outline=TINTE, width=2)
        f, sichtbar = schrift(18), self.passwort + "|"
        while f.getlength(sichtbar) > 460:
            sichtbar = sichtbar[1:]
        m.d.text((10, 35), sichtbar, font=f, fill=TINTE, anchor="lm")
        return m

    def zeichne(self):
        m, seite = Maler(), self.seite
        if seite == "tastatur":
            m = self.tastatur()
        elif seite == "menue":
            m.text(240, 26, "Einstellungen", 28)
            f, ruhe = self.feier, self.feier.musik.standby
            m.taste(12, 50, 236 if SPOTIFY_DA else 468, 132, "WLAN", "e_wlan", FLAECHE, 24)
            if SPOTIFY_DA:
                m.taste(244, 50, 468, 132, "Spotify", "e_spotify", FLAECHE, 24)
            for x, text, wert, befehl in ((12, "Nach der Geschichte", dict(ENDEN)[f.art], "e_ende"), (244, "Standby", ruhe.text(), "e_standby")):
                m.taste(x, 140, x + 224, 222, "", befehl, FLAECHE)
                m.text(x + 112, 168, text, 20, True, 212)
                m.text(x + 112, 198, wert, 17, False, 212)
            m.taste(12, 238, 236, 312, "Zurück", "e_zu", FLAECHE)
            m.taste(244, 238, 468, 312, "Aussehen: " + dict(DESIGNS)[aussehen], "e_aussehen", FLAECHE, 19)
        elif seite == "aussehen":
            m.text(240, 26, "Aussehen", 28)
            for i, (name, text) in enumerate(DESIGNS):
                x, y, farben = 12 + i % 3 * 154, 54 + i // 3 * 130, FARBEN[name]
                m.tasten.append((x, y, x + 148, y + 120, "e_farben:" + name))
                m.d.rounded_rectangle((x, y, x + 148, y + 120), ECKEN.get(name, 8), fill=farben[0], outline=TINTE, width=5 if name == aussehen else 1)
                m.d.text((x + 74, y + 30), text, font=schrift(21), fill=farben[1], anchor="mm")
                for k, ton in enumerate(KACHELN.get(name, (farben[2], farben[3], farben[2]))[:3]):
                    m.d.rounded_rectangle((x + 14 + k * 42, y + 54, x + 50 + k * 42, y + 84), min(ECKEN.get(name, 8), 12), fill=ton, outline=RAENDER.get(name), width=2)
                if name == aussehen:
                    m.d.text((x + 74, y + 101), "gewählt", font=schrift(14), fill=farben[1], anchor="mm")
            m.taste(320, 184, 468, 304, "Zurück", "e_menue", FLAECHE)
        elif seite == "ende":
            f = self.feier
            m.text(240, 40, "Wenn die Geschichte zu Ende ist", 24)
            for i, (art, text) in enumerate(ENDEN):
                m.taste(12 + i * 154, 84, 160 + i * 154, 164, text, "e_feier:" + art, AKTIV if f.art == art else FLAECHE, 19)
            for i, zeile in enumerate(umbruch({"aus": "Die Box geht nach einer Minute von allein aus.",
                                               "wetter": "Dunkles Bild mit Uhrzeit und Wetter, die Box bleibt an." if f.hat_ort()
                                               else "Dunkles Bild mit Uhrzeit. Für das Wetter bitte noch den Ort wählen."}.get(f.art, "Es ändert sich nichts."),
                                              schrift(18, False), 440, 2)):
                m.text(240, 194 + i * 25, zeile, 18, False)
            m.taste(120, 248, 360, 312, "Zurück", "e_menue", FLAECHE)
        elif seite == "standby":
            ruhe = self.feier.musik.standby
            m.text(240, 24, "Standby", 26)
            m.text(240, 52, "Wenn nichts läuft und niemand tippt, nach:", 16, False)
            for i, (zeit, text) in enumerate(RUHEZEITEN):
                m.taste(12 + i % 3 * 154, 66 + i // 3 * 50, 160 + i % 3 * 154, 110 + i // 3 * 50, text, "e_ruhe:%d" % zeit, AKTIV if ruhe.zeit == zeit else FLAECHE, 19)
            m.text(240, 180, "Das ist dann zu sehen (tippen zum Ändern):", 16, False)
            m.taste(12, 194, 468, 244, dict(RUHEBILDER)[ruhe.bild], "e_bilder", AKTIV, 22)
            m.taste(12, 258, 237, 314, "Zurück", "e_menue", FLAECHE)
            m.taste(243, 258, 468, 314, "Ansehen", "e_ansehen", FLAECHE)
        elif seite == "bilder":
            ruhe = self.feier.musik.standby
            m.text(240, 24, "Bildschirmschoner", 26)
            for i, (bild, text) in enumerate(RUHEBILDER):
                x, y = 12 + i % 2 * 231, 48 + i // 2 * 51
                m.taste(x, y, x + 225, y + 46, text, "e_ruhebild:" + bild, AKTIV if ruhe.bild == bild else FLAECHE, 19)
            m.taste(12, 258, 237, 314, "Zurück", "e_standby", FLAECHE)
            m.taste(243, 258, 468, 314, "Ansehen", "e_ansehen", FLAECHE)
        elif seite == "wlan":
            m.text(240, 24, "WLAN", 28)
            n = self.netz
            stand = "..." if not n else "Verbunden mit " + n["ssid"] if n.get("ssid") else "Nicht verbunden"
            m.text(240, 56, stand, 18)
            m.text(240, 78, "Adresse: " + n["adresse"] if n.get("adresse") else "", 14, False)
            for i, zeile in enumerate(("Am einfachsten mit dem Handy:", "In den WLAN-Einstellungen das Netz teilen,",
                                       "dann erscheint ein QR-Code. Diesen Code", "etwa 40 cm vor die Kamera halten.")):
                m.text(240, 112 + i * 24, zeile, 18, i == 0)
            m.text(240, 222, "Die Kamera wartet auf den Code ...", 16, False)
            m.taste(8, 248, 200, 312, "Zurück", "e_menue", FLAECHE)
            m.taste(208, 248, 472, 312, "Netz auswählen", "e_netze")
        elif seite == "netze":
            m.text(240, 24, "WLAN auswählen", 26)
            if self.netze is None:
                m.text(240, 150, "Suche Netze ...", 24)
            else:
                seiten = max(1, -(-len(self.netze) // 4))
                beginn = (self.blatt % seiten) * 4
                if not self.netze:
                    m.text(240, 110, "Kein WLAN gefunden", 24)
                    for i, zeile in enumerate(umbruch(self.grund, schrift(18, False), 440, 3)):
                        m.text(240, 150 + i * 25, zeile, 18, False)
                for i, netz in enumerate(self.netze[beginn:beginn + 4]):
                    y = 48 + i * 50
                    m.taste(8, y, 472, y + 46, "", "e_netz:%d" % (beginn + i), FLAECHE)
                    m.d.text((22, y + 23), umbruch(netz["ssid"], schrift(20), 340, 1)[0], font=schrift(20), fill=TINTE, anchor="lm")
                    m.d.text((460, y + 23), "%d %%" % netz["staerke"], font=schrift(15, False), fill=TINTE, anchor="rm")
                m.taste(164, 256, 316, 312, "Neu suchen", "e_netze", FLAECHE, 18)
                if seiten > 1:
                    m.taste(324, 256, 472, 312, "Weitere", "e_blatt", FLAECHE, 18)
            m.taste(8, 256, 156, 312, "Zurück", "e_wlan", FLAECHE, 18)
        elif seite == "verbinde":
            m.text(240, 110, "Verbinde mit", 24, False)
            m.text(240, 150, self.wahl["ssid"], 28)
            m.text(240, 200, "Das kann eine Minute dauern.", 18, False)
        elif seite == "ergebnis":
            e = self.ergebnis
            m.text(240, 50, "Verbunden!" if e.get("ok") else "Das hat nicht geklappt", 30)
            m.text(240, 95, self.wahl["ssid"], 22)
            if e.get("ok"):
                m.text(240, 140, "Quiz am Handy öffnen:", 18, False)
                m.text(240, 168, "http://%s:8080" % e.get("adresse", ""), 20)
                m.taste(120, 240, 360, 312, "Fertig", "e_zu")
            else:
                for i, zeile in enumerate(umbruch(e.get("grund", ""), schrift(18, False), 440, 4)):
                    m.text(240, 134 + i * 25, zeile, 18, False)
                m.taste(8, 248, 236, 312, "Zurück", "e_wlan", FLAECHE)
                m.taste(244, 248, 472, 312, "Passwort eingeben", "e_nochmal", AKTIV, 17)
        elif seite == "konto":
            m.text(240, 50, "Anderes Konto verbinden?", 26)
            for i, zeile in enumerate(("Die Box meldet sich beim jetzigen Konto ab.", "Brichst du ab, gilt das alte Konto wieder.",
                                       "Das neue Konto braucht Spotify Premium.")):
                m.text(240, 100 + i * 28, zeile, 18, False)
            m.taste(8, 220, 236, 300, "Abbrechen", "e_menue", FLAECHE, 22)
            m.taste(244, 220, 472, 300, "Ja, weiter", "e_konto_ja", AKTIV, 22)
        elif seite == "spotify" and self.konto:
            m.text(240, 34, "Spotify", 30)
            m.text(240, 100, "Verbunden", 26)
            m.text(240, 136, "Konto: " + self.konto, 17, False)
            m.taste(8, 240, 236, 312, "Zurück", "e_menue", FLAECHE)
            m.taste(244, 240, 472, 312, "Anderes Konto", "e_konto")
        elif seite == "spotify" and self.code:
            qr = qr_bild(self.code["url"], 236)
            if qr:
                m.bild.paste(qr, (6 + (236 - qr.width) // 2, 6 + (236 - qr.height) // 2))
            x = 362 if qr else 240
            for y, zeile, groesse, fett in ((30, "Spotify", 26, True), (66, "Code mit dem", 17, False), (88, "Handy scannen und", 17, False),
                                            (110, "dort bestätigen.", 17, False), (146, "Oder im Browser:", 15, False),
                                            (168, "spotify.com/pair", 17, True), (206, self.code["code"], 30, True)):
                m.text(x, y, zeile, groesse, fett, 230)
            m.taste(120, 256, 360, 314, "Abbrechen" if self.wechsel else "Zurück", "e_menue", FLAECHE)
        elif seite == "spotify":
            m.text(240, 34, "Spotify", 30)
            ohne = not hat_netz()
            m.text(240, 130, "Kein WLAN" if ohne else "Einen Moment ...", 24)
            m.text(240, 170, "Bitte zuerst das WLAN einrichten." if ohne else "Der Player meldet sich gleich.", 18, False)
            if self.wechsel or ohne:
                m.taste(120, 248, 360, 312, "Abbrechen" if self.wechsel else "Zurück", "e_menue", FLAECHE)
            else:                   # Anmeldung abgelaufen: neu koppeln
                m.text(240, 210, "Klappt es nicht, bitte neu anmelden.", 18, False)
                m.taste(8, 248, 236, 312, "Zurück", "e_menue", FLAECHE)
                m.taste(244, 248, 472, 312, "Neu anmelden", "e_konto_ja")
        return m.bild, m.tasten


# ---------------- Standby: Uhrzeit und Wetter, wenn nichts passiert ----------------
STANDBY = os.path.join(ORDNER, "standby.json")
RUHEZEITEN = ((30, "30 Sekunden"), (60, "1 Minute"), (120, "2 Minuten"), (300, "5 Minuten"), (600, "10 Minuten"), (0, "Aus"))
RUHEBILDER = (("uhr", "Uhr und Wetter"), ("fische", "Aquarium"), ("uboote", "U-Boote"), ("wale", "Wale"), ("segeln", "Segelboote"),
              ("mars", "Mars"), ("wiese", "Blumenwiese"), ("wechsel", "Abwechselnd"))
WECHSEL = 600                           # Abwechselnd: nach so vielen Sekunden kommt das naechste Bild


class Standby:
    def __init__(self):
        self.zeit, self.bild = 60, "uhr"    # Sekunden, 0 = aus
        try:
            with open(STANDBY) as f:
                d = json.load(f)
            self.zeit = d["sekunden"] if d["sekunden"] in dict(RUHEZEITEN) else 60
            self.bild = d.get("bild") if d.get("bild") in dict(RUHEBILDER) else "uhr"
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
        self.wach = time.monotonic()    # wann zuletzt etwas passiert ist

    def text(self):
        return dict(RUHEZEITEN)[self.zeit] + ", " + ("Uhr" if self.bild == "uhr" else dict(RUHEBILDER)[self.bild]) if self.zeit else "aus"

    def waehle(self, zeit):
        self.zeit = zeit
        self.merke()

    def waehle_bild(self, bild):
        self.bild = bild
        self.merke()
        becken.bereite_vor(self)

    def merke(self):
        schreibe_liste(STANDBY, {"sekunden": self.zeit, "bild": self.bild})

    def pruefe(self, musik, einst, bereit):
        # True, wenn gerade in den Standby gewechselt wurde
        radio = bool(musik.sender and musik.sender[2])
        if radio and musik.seite == "nacht" and musik.von_allein:
            musik.gehe("hoeren")        # Radio am Drehregler oder Handy gestartet
        if (not bereit or radio or (musik.status or {}).get("spielt") or musik.phase in QUIZ_PHASEN[:5] + ("aus",)
                or einst.seite not in (None, "menue", "ende", "standby", "bilder", "aussehen") or musik.seite == "nacht" or musik.lernt()):
            self.wach = time.monotonic()
        if not self.zeit or time.monotonic() - self.wach < self.zeit:
            return False
        print("Standby", flush=True)
        einst.seite = None
        musik.ruhe()
        return True


class Becken:
    # Zeigt die bewegten Bilder, bis jemand tippt oder die Hauptschleife wieder nachsehen will
    def __init__(self):
        self.fertig, self.sperre = {}, threading.Lock()     # am Tag hell, nachts gedimmt
        self.schirm, self.zuletzt, self.bilder, self.seit = None, 0.0, 0, 0.0
        self.gezeigt, self.dran, self.naechste, self.beginn = None, "fische", None, 0.0

    def stelle_ein(self, standby):
        # Welches Bild ist dran? Bei Abwechselnd das vorbereitete
        if standby.bild in szenen.SZENEN:
            self.dran, self.naechste = standby.bild, None
        elif standby.bild == "wechsel":
            self.dran = self.naechste or self.lose()
            self.naechste = self.lose()
        self.beginn = time.monotonic()

    def lose(self):
        return random.choice([n for n in szenen.SZENEN if n != self.dran])

    def hole(self, dunkel, name=None):
        name = name or self.dran
        with self.sperre:
            if (name, dunkel) not in self.fertig:
                behalten = {k: v for k, v in self.fertig.items() if k == (self.dran, dunkel) and v is self.gezeigt}
                behalten[name, dunkel] = szenen.SZENEN[name](dunkel)
                self.fertig = behalten      # nie mehr als zwei im Speicher
            return self.fertig[name, dunkel]

    def bereite_vor(self, standby):
        # Das Zeichnen dauert auf dem Pi ein paar Sekunden
        if standby.bild == "wechsel" and not self.naechste:
            self.naechste = self.lose()
        name = self.naechste if standby.bild == "wechsel" else standby.bild
        if name in szenen.SZENEN:
            threading.Thread(target=self.hole, args=(nachts(), name), daemon=True).start()

    def wechsle(self, standby, dunkel):
        # Abwechselnd: nach einer Weile das naechste Bild, sobald es fertig gezeichnet ist
        if standby.bild != "wechsel" or not self.naechste or time.monotonic() - self.beginn < WECHSEL:
            return
        if (self.naechste, dunkel) in self.fertig:
            self.stelle_ein(standby)
        elif not self.sperre.locked():
            self.bereite_vor(standby)

    def lauf(self, geraet, dunkel, dauer=1.0):
        # -> Beruehrung oder None
        a, ende = self.hole(dunkel), time.monotonic() + dauer
        if self.schirm is None:
            self.seit, self.bilder = time.monotonic(), 0
            try:
                self.schirm = Schnellbild(geraet)
            except (OSError, ValueError) as fehler:
                print("Bildschirmschoner nur langsam:", fehler, flush=True)
                self.schirm = False
        while True:
            jetzt = time.monotonic()
            stellen = a.weiter(jetzt - self.zuletzt)
            self.zuletzt = jetzt
            if self.schirm:
                # Beim ersten Bild alles, danach nur, was sich bewegt hat
                a.male(self.schirm.feld, stellen if self.gezeigt is a else [(0, 0, B, H)], DREHEN)
                self.gezeigt = a
                self.schirm.warte()
            else:
                sende_bild(Image.fromarray(a.bild), geraet)
                self.gezeigt = a
            self.bilder += 1
            if self.bilder == 200:
                print("Bildschirmschoner %s: %.1f Bilder/s" % (self.dran, 200 / (time.monotonic() - self.seit)), flush=True)
            try:
                return beruehrt.get(timeout=max(0.01, 0.08 - (time.monotonic() - jetzt)))
            except queue.Empty:
                if time.monotonic() > ende:
                    return None

    def ende(self, standby):
        if self.schirm:
            self.schirm.schliesse()
        if self.gezeigt and standby.bild == "wechsel":
            self.bereite_vor(standby)       # damit das naechste Bild sofort da ist
        self.schirm = self.gezeigt = None


becken = Becken()


class Livebild:
    # Zeigt, was die Kamera gerade sieht, solange jemand eine Huelle vorhaelt
    X, Y, BREIT, HOCH = 4, 4, 328, 312
    TEXTE = ("Hülle vor die Kamera halten", "Jetzt ruhig halten ...", "Gut so, das Foto kommt", "Es ist zu dunkel")

    def __init__(self):
        self.schirm = self.stempel = None
        self.bilder, self.seit = 0, 0.0

    def lies(self):
        # -> Bildfeld als RGB, None = noch kein Kamerabild
        try:
            with open(LIVE, "rb") as f:
                roh = f.read()
            breite, hoehe, zustand = struct.unpack_from("<HHH", roh)
            grau = np.frombuffer(roh, np.uint8, breite * hoehe, 6).reshape(hoehe, breite)
            text = self.TEXTE[zustand]
        except (OSError, ValueError, struct.error, IndexError):
            return None
        feld = grundbild().crop((self.X, self.Y, self.X + self.BREIT, self.Y + self.HOCH))
        d, farbe = ImageDraw.Draw(feld), "#2fae5a" if zustand == 2 else AKTIV
        x, y = (self.BREIT - breite) // 2, (276 - hoehe) // 2
        d.rectangle((x - 4, y - 4, x + breite + 3, y + hoehe + 3), fill=farbe)
        feld.paste(Image.fromarray(grau), (x, y))
        d.rounded_rectangle((0, 282, self.BREIT - 1, self.HOCH - 1), 8, fill=farbe)
        d.text((self.BREIT // 2, 296), text, font=schrift(17), fill="#101010" if zustand == 2 or aussehen != "dunkel" else TINTE, anchor="mm")
        return feld

    def neu(self):
        try:
            stempel = os.stat(LIVE).st_mtime_ns
        except OSError:
            return False
        anders, self.stempel = stempel != self.stempel, stempel
        return anders

    def lauf(self, geraet, sichtbar, dauer=1.0):
        # -> Beruehrung oder None
        ende = time.monotonic() + dauer
        if self.schirm is None:
            self.bilder, self.seit = 0, time.monotonic()
            try:
                self.schirm = Schnellbild(geraet)
            except (OSError, ValueError) as fehler:
                print("Kamerabild geht nicht:", fehler, flush=True)
                self.schirm = False
        while sichtbar() and time.monotonic() < ende:
            feld = self.lies() if self.schirm and self.neu() else None
            if feld:
                ziel = self.schirm.feld[::-1, ::-1] if DREHEN else self.schirm.feld
                ziel[self.Y:self.Y + self.HOCH, self.X:self.X + self.BREIT] = rgb565(feld)
                self.schirm.warte()
                self.bilder += 1
            try:
                return beruehrt.get(timeout=0.02)
            except queue.Empty:
                pass
        return None

    def ende(self):
        if self.schirm:
            self.schirm.schliesse()
            if self.bilder:
                print("Kamerabild: %.1f Bilder/s" % (self.bilder / (time.monotonic() - self.seit)), flush=True)
        self.schirm = None


livebild = Livebild()


def nachts():
    return not uhrzeit() or not 7 <= int(uhrzeit()[:2]) < 20


# ---------------- Nach der Geschichte: ausschalten oder Nachtuhr zeigen ----------------
FEIERABEND = os.path.join(ORDNER, "feierabend.json")
ENDEN = (("aus", "Ausschalten"), ("wetter", "Nachtuhr"), ("nichts", "Bleibt so"))
FRIST = 60              # Sekunden zwischen Ende und Ausschalten
GESCHICHTE_AB = 8 * 60  # So lange am Stueck dasselbe Album = Geschichte, kein Musikmix


def spotify_sende(pfad, daten=None, zeit=3):
    try:
        urllib.request.urlopen(urllib.request.Request(
            SPOTIFY + pfad, data=json.dumps(daten).encode() if daten else b"", method="POST",
            headers={"Content-Type": "application/json"}), timeout=zeit).close()
        return True
    except OSError as fehler:
        print("Spotify", pfad, "->", fehler, flush=True)
        return False


class Feierabend:
    def __init__(self, musik=None):
        self.musik = musik
        try:
            with open(FEIERABEND) as f:
                d = json.load(f)
                # Aeltere Fassungen kannten nur "an" fuer das Ausschalten
                self.art = d.get("art") or ("aus" if d.get("an") else "nichts")
        except (OSError, ValueError, AttributeError):
            self.art = "nichts"
        self.aus_um = None          # Zeitpunkt, zu dem die Box ausgeht
        self.angehalten = False     # True: es ginge noch weiter, wir haben gestoppt
        self.vergiss()
        threading.Thread(target=self.wache, daemon=True).start()

    def vergiss(self):
        self.scharf = False         # erst wenn etwas gespielt hat, zaehlt das Ende
        self.kontext = self.album = None
        self.albumzeit, self.zuletzt, self.rest = 0.0, None, None

    def hat_ort(self):
        return bool(self.musik and self.musik.wetter.ort)

    def waehle(self, art):
        self.art = art
        self.aus_um = None
        self.vergiss()
        with open(FEIERABEND + ".neu", "w") as f:
            json.dump({"art": art, "an": art == "aus"}, f)
        os.replace(FEIERABEND + ".neu", FEIERABEND)

    def bleibe_an(self):
        weiter, self.aus_um, self.angehalten = self.angehalten, None, False
        self.vergiss()
        if weiter:
            spotify_sende("/player/resume")

    def ende(self, jetzt, anhalten):
        self.angehalten = anhalten and spotify_sende("/player/pause")
        self.vergiss()
        if self.art == "wetter":
            self.angehalten = False
            print("Geschichte zu Ende, die Nachtuhr erscheint", flush=True)
            self.musik.zeige_nacht()
            return
        self.seit = jetzt
        self.aus_um = jetzt + FRIST
        print("Geschichte zu Ende, Box geht gleich aus", flush=True)

    def wache(self):
        while True:
            time.sleep(2)
            if self.art != "nichts":
                try:
                    self.pruefe(spotify_frage("/status"), hole_zustand(), time.monotonic())
                except Exception as fehler:
                    print("Feierabend:", type(fehler).__name__, fehler, flush=True)

    def pruefe(self, s, quiz, jetzt):
        quiz_laeuft = bool(quiz) and quiz.get("phase") not in ("bereit", "nichts", "karte")
        spielt = bool(s) and not s.get("stopped") and not s.get("paused")
        if self.aus_um is not None:
            # Neue Karte, Knopf oder Radio-Quiz: Box wird wieder gebraucht
            if quiz_laeuft or (spielt and jetzt - self.seit > 3):
                self.aus_um, self.angehalten = None, False
            return
        if quiz_laeuft:
            self.vergiss()
            return
        if not s:
            return
        # Nur ein wirklich zu Ende gelaufener Titel zaehlt, kein Stopp durch
        # Weiterdruecken oder eine abgerissene Verbindung
        ausgelaufen = self.scharf and self.rest is not None and self.rest < 10000
        if s.get("stopped"):
            if ausgelaufen:
                self.ende(jetzt, False)
            self.zuletzt = None
            return
        if not spielt:
            self.zuletzt = None
            return
        kontext, titel = s.get("context_uri") or "", s.get("track") or {}
        album = titel.get("album_name")
        if kontext.startswith("spotify:station:"):      # Spotify haengt aehnliche Lieder an
            if ausgelaufen:
                self.ende(jetzt, True)
            else:
                self.vergiss()
            return
        if not kontext or kontext.startswith("spotify:track:"):     # einzelnes Lied
            self.vergiss()
            return
        if kontext != self.kontext:
            self.vergiss()
            self.kontext, self.album = kontext, album
        elif album and album != self.album:
            if ausgelaufen and self.albumzeit >= GESCHICHTE_AB:
                self.ende(jetzt, True)
                return
            self.album, self.albumzeit = album, 0.0
        if self.zuletzt is not None:
            self.albumzeit += min(jetzt - self.zuletzt, 10)
        self.zuletzt = jetzt
        self.scharf = True
        if titel.get("duration"):
            self.rest = titel["duration"] - titel.get("position", 0)

    def sekunden(self):
        # In Zehnerschritten, damit das Display nicht staendig neu zeichnet
        aus_um = self.aus_um
        return None if aus_um is None else max(0, -int(-(aus_um - time.monotonic()) // 10)) * 10

    def zeichne(self, sekunden):
        m = Maler()
        if sekunden <= 0:
            m.text(240, 130, "Gute Nacht!", 40)
            return m.bild, []
        m.text(240, 50, "Die Geschichte ist zu Ende", 28)
        m.text(240, 100, "Gute Nacht!", 24, False)
        m.text(240, 140, "Die Box geht in %d Sekunden aus." % sekunden, 20, False)
        m.taste(8, 200, 236, 300, "Weiterhören" if self.angehalten else "Anbleiben", "f_bleiben", AKTIV, 24)
        m.taste(244, 200, 472, 300, "Jetzt aus", "f_aus", FLAECHE, 24)
        return m.bild, m.tasten

    def schalte_aus(self):
        # Bewusst ohne Ton, es schlaeft vielleicht schon jemand
        if subprocess.run(["sudo", "-n", "/usr/bin/systemctl", "poweroff"], check=False).returncode:
            print("Ausschalten nicht erlaubt", flush=True)
            self.aus_um = None
            return
        time.sleep(60)


# ---------------- Startseite, Spotify und Internetradio ----------------
SENDER = os.path.join(ORDNER, "meine_sender.json")
FOTO_AUFTRAG, FOTO_FERTIG, FOTO = "/dev/shm/alpha-foto-auftrag", "/dev/shm/alpha-foto-fertig", "/dev/shm/alpha-foto.jpg"
LIVE = "/dev/shm/alpha-live"                        # laufendes Kamerabild, solange ein Foto bestellt ist
KAMERA = os.path.join(ORDNER, "kamera.json")        # wie oft das Kamerabild um 90 Grad gedreht wird
KOPF = {"User-Agent": "MusikquizBox/1.0 (private Musikbox)"}
QUIZ_PHASEN = ("suche", "nachschlagen", "spielt", "gestoppt", "aufgeloest", "nichts", "aus")


def kuerze(text, f, breite):
    if f.getlength(text) <= breite:
        return text
    while text and f.getlength(text + "...") > breite:
        text = text[:-1]
    return text.rstrip() + "..."


def suche_sender(**frage):
    # Senderverzeichnis radio-browser.info, beliebte zuerst. None = nicht erreichbar
    frage = {"order": "votes", "reverse": "true", "hidebroken": "true", "limit": 60, **frage}
    for server in ("de1", "de2", "all"):
        try:
            anfrage = urllib.request.Request("https://%s.api.radio-browser.info/json/stations/search?%s"
                                             % (server, urllib.parse.urlencode(frage)), headers=KOPF)
            with urllib.request.urlopen(anfrage, timeout=8) as r:
                liste = json.load(r)
        except (OSError, ValueError) as fehler:
            print("Senderverzeichnis %s: %s" % (server, fehler), flush=True)
            continue
        gefunden = {}
        for s in liste:
            name, adresse = " ".join(s.get("name", "").split()), s.get("url_resolved") or ""
            if name and adresse.startswith("http") and ".m3u8" not in adresse:
                gefunden.setdefault(name.lower(), {"text": name, "neben": "", "sender": [name, adresse]})
        return list(gefunden.values())
    return None


def spotify_eintrag(e, art=""):
    wer = ", ".join(e.get("artist_names") or [])
    return {"text": e.get("name") or "ohne Namen", "neben": " - ".join(t for t in (art, wer) if t), "uri": e["uri"]}


def lies_liste(datei):
    try:
        with open(datei) as f:
            return [list(e) for e in json.load(f)]
    except (OSError, ValueError, TypeError):
        return []


def schreibe_liste(datei, liste):
    with open(datei + ".neu", "w") as f:
        json.dump(liste, f)
    os.replace(datei + ".neu", datei)


def loesche(datei):
    try:
        os.remove(datei)
    except OSError:
        pass


# ---------------- Wetter (open-meteo.com, ohne Anmeldung) ----------------
ORT = os.path.join(ORDNER, "wetter_ort.json")
ORTE = os.path.join(ORDNER, "wetter_verlauf.json")
WETTER = {0: ("klar", "Klar"), 1: ("klar", "Meist klar"), 2: ("heiter", "Teils bewölkt"), 3: ("wolke", "Bewölkt"),
          45: ("nebel", "Nebel"), 48: ("nebel", "Nebel mit Reif"),
          51: ("niesel", "Leichter Niesel"), 53: ("niesel", "Nieselregen"), 55: ("niesel", "Starker Niesel"),
          56: ("niesel", "Gefrierender Niesel"), 57: ("niesel", "Gefrierender Niesel"),
          61: ("niesel", "Leichter Regen"), 63: ("regen", "Regen"), 65: ("regen", "Starker Regen"),
          66: ("regen", "Gefrierender Regen"), 67: ("regen", "Gefrierender Regen"),
          71: ("schnee", "Leichter Schneefall"), 73: ("schnee", "Schneefall"), 75: ("schnee", "Starker Schneefall"), 77: ("schnee", "Schneegriesel"),
          80: ("schauer", "Leichte Schauer"), 81: ("schauer", "Regenschauer"), 82: ("regen", "Starke Schauer"),
          85: ("schnee", "Schneeschauer"), 86: ("schnee", "Starke Schneeschauer"),
          95: ("gewitter", "Gewitter"), 96: ("gewitter", "Gewitter mit Hagel"), 97: ("gewitter", "Starkes Gewitter"), 99: ("gewitter", "Gewitter mit Hagel")}
TAGE = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
wetterbilder = {}


def wetterbild(name, tag, groesse):
    # Farbiges Bild auf 100 x 100 Feldern, vierfach gezeichnet fuer glatte Raender
    if (name, tag, groesse) not in wetterbilder:
        f = groesse * 4 / 100
        bild = Image.new("RGBA", (groesse * 4,) * 2, (0, 0, 0, 0))
        d = ImageDraw.Draw(bild)
        hell = aussehen != "dunkel"
        gelb, weiss, grau, blau = ("#f0a010", "#ffffff", "#a9b3c1", "#1f78d1") if hell else ("#ffc83d", "#eef2fa", "#aab6cc", "#58b4ff")

        def kreis(x, y, r, farbe):
            d.ellipse([w * f for w in (x - r, y - r, x + r, y + r)], fill=farbe)

        def strich(x1, y1, x2, y2, farbe, breite):
            d.line([w * f for w in (x1, y1, x2, y2)], fill=farbe, width=int(breite * f))
            kreis(x1, y1, breite / 2, farbe)
            kreis(x2, y2, breite / 2, farbe)

        def himmel(x, y, r):
            if tag:
                for i in range(8):
                    w = math.pi * i / 4
                    strich(x + 1.35 * r * math.cos(w), y + 1.35 * r * math.sin(w), x + 1.75 * r * math.cos(w), y + 1.75 * r * math.sin(w), gelb, r / 3.5)
                kreis(x, y, r, gelb)
            else:                   # Mondsichel
                maske = Image.new("L", bild.size, 0)
                m = ImageDraw.Draw(maske)
                m.ellipse([w * f for w in (x - r * 1.3, y - r * 1.3, x + r * 1.3, y + r * 1.3)], fill=255)
                m.ellipse([w * f for w in (x - r * 0.55, y - r * 1.65, x + r * 1.85, y + r * 0.75)], fill=0)
                bild.paste(gelb, (0, 0), maske)

        def wolke(y, farbe):
            # Auf hellem Grund braucht die Wolke einen Rand
            for rand, ton in ((3, "#56606e"), (0, farbe)) if hell else ((0, farbe),):
                kreis(30, y + 14, 17 + rand, ton)
                kreis(50, y, 23 + rand, ton)
                kreis(72, y + 12, 19 + rand, ton)
                d.rounded_rectangle([w * f for w in (13 - rand, y + 10 - rand, 91 + rand, y + 31 + rand)], (10 + rand) * f, fill=ton)
        if name == "klar":
            himmel(50, 50, 24)
        elif name == "heiter":
            himmel(66, 33, 17)
            wolke(56, weiss)
        elif name == "wolke":
            wolke(46, weiss)
        elif name == "nebel":
            wolke(30, grau)
            for i, (a, b) in enumerate(((16, 84), (26, 92), (12, 76))):
                strich(a, 70 + i * 11, b, 70 + i * 11, "#56606e" if hell else weiss, 5)
        else:
            if name == "schauer":
                himmel(70, 24 if tag else 20, 14)
            wolke(38, grau if name in ("regen", "gewitter") else weiss)
            if name in ("niesel", "schauer", "regen"):
                for x in ((32, 52, 72) if name != "regen" else (26, 42, 58, 74)):
                    strich(x + 3, 76, x - 3, 92, blau, 5)
            elif name == "schnee":
                for x, y in ((30, 80), (50, 90), (70, 80)):
                    for i in range(3):
                        w = math.pi * i / 3
                        strich(x - 7 * math.cos(w), y - 7 * math.sin(w), x + 7 * math.cos(w), y + 7 * math.sin(w), blau if hell else "#bfe3ff", 2.5)
            elif name == "gewitter":
                d.polygon([w * f for w in (54, 62, 36, 84, 49, 84, 43, 99, 66, 77, 52, 77, 60, 62)], fill=gelb)
        wetterbilder[name, tag, groesse] = bild.resize((groesse,) * 2, Image.LANCZOS)
    return wetterbilder[name, tag, groesse]


def suche_ort(wort):
    # Name oder Postleitzahl, zuerst in Deutschland
    for land in ({"countryCode": "DE"}, {}):
        frage = {"name": wort, "count": 20, "language": "de", "format": "json", **land}
        try:
            with urllib.request.urlopen(urllib.request.Request(
                    "https://geocoding-api.open-meteo.com/v1/search?" + urllib.parse.urlencode(frage), headers=KOPF), timeout=10) as r:
                orte = json.load(r).get("results") or []
        except (OSError, ValueError) as fehler:
            print("Ortssuche:", fehler, flush=True)
            return [], "Die Ortssuche antwortet nicht. Bitte WLAN prüfen."
        if orte:
            return [{"text": o["name"], "neben": ", ".join(dict.fromkeys(o[k] for k in ("admin3", "admin1", "country") if o.get(k))),
                     "ort": [o["name"], round(o["latitude"], 2), round(o["longitude"], 2)]} for o in orte], ""
    return [], "Kein Ort gefunden. Es geht auch mit der Postleitzahl."


class Wetter:
    def __init__(self, geaendert):
        self.geaendert = geaendert  # wird gerufen, wenn neu gezeichnet werden muss
        self.daten, self.geholt, self.fehlt = None, 0.0, False
        self.neu = threading.Event()
        try:
            with open(ORT) as f:
                name, breite, laenge = json.load(f)
                self.ort = [str(name), float(breite), float(laenge)]
        except (OSError, ValueError, TypeError):
            self.ort = None
        self.orte = [e for e in lies_liste(ORTE) if len(e) == 4] or ([self.ort + [""]] if self.ort else [])
        threading.Thread(target=self.wache, daemon=True).start()

    def verlauf(self):
        return [{"text": "Neuen Ort suchen", "neben": "", "befehl": "m_suche:wetter", "aktiv": True}] + \
            [{"text": n, "neben": neben, "ort": [n, b, l]} for n, b, l, neben in self.orte]

    def setze_ort(self, ort, neben=""):
        self.ort, self.daten = ort, None
        self.orte = ([ort + [neben]] + [e for e in self.orte if e[1:3] != ort[1:]])[:20]
        schreibe_liste(ORTE, self.orte)
        with open(ORT + ".neu", "w") as f:
            json.dump(ort, f)
        os.replace(ORT + ".neu", ORT)
        self.neu.set()

    def wache(self):
        while True:
            geklappt = False
            if self.ort:
                try:
                    geklappt = self.hole()
                except Exception as fehler:
                    print("Wetter:", type(fehler).__name__, fehler, flush=True)
                if self.fehlt == geklappt:
                    self.fehlt = not geklappt
                    self.geaendert()
                if self.daten and not geklappt and time.monotonic() - self.geholt > 3 * 3600:
                    self.daten = None       # lieber nichts als ein altes Wetter
                    self.geaendert()
            self.neu.wait(1800 if geklappt else 60)
            self.neu.clear()

    def hole(self):
        ort = self.ort
        with urllib.request.urlopen(urllib.request.Request("https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode({
                "latitude": ort[1], "longitude": ort[2], "current": "temperature_2m,weather_code,is_day",
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                "timezone": "auto", "forecast_days": 4}), headers=KOPF), timeout=15) as r:
            a = json.load(r)
        jetzt, t = a["current"], a["daily"]
        daten = {"grad": round(jetzt["temperature_2m"]), "art": jetzt["weather_code"], "tag": bool(jetzt["is_day"]), "tage": [
            {"tag": TAGE[datetime.fromisoformat(datum).weekday()], "art": art, "max": round(hoch), "min": round(tief), "regen": regen}
            for datum, art, hoch, tief, regen in zip(t["time"], t["weather_code"], t["temperature_2m_max"], t["temperature_2m_min"],
                                                     t["precipitation_probability_max"])]}
        if ort is self.ort:         # sonst wurde gerade ein anderer Ort gewaehlt
            self.daten, self.geholt = daten, time.monotonic()
            self.geaendert()
        return ort is self.ort

    @staticmethod
    def nass(art):
        return "Schnee" if WETTER.get(art, ("", ""))[0] == "schnee" else "Regen"

    def bild(self, m, art, tag, x, y, groesse):
        b = wetterbild(WETTER.get(art, ("wolke", ""))[0], tag, groesse)
        m.bild.paste(b, (int(x - groesse / 2), int(y - groesse / 2)), b)

    def taste(self, m, x1, y1, x2, y2):
        # Taste auf der Startseite: zeigt gleich das Wetter von jetzt
        w, x = self.daten, (x1 + x2) / 2
        m.taste(x1, y1, x2, y2, "", "m_wetter", kachel(4))
        self.bild(m, w["art"] if w else 2, w["tag"] if w else True, x, y1 + 62, 76)
        m.text(x, y1 + 132, "%d°" % w["grad"] if w else "Wetter", 24 if w else 19, True, x2 - x1 - 8)
        if w:
            m.text(x, y1 + 154, "Wetter", 13, False)

    def nacht(self, m, dunkel=True):
        # Nachts schwarz mit gedimmter Schrift, damit das Zimmer dunkel bleibt. Tippen weckt die Box
        w, uhr = self.daten, uhrzeit()
        warm, blass = ("#b5742c", "#8a6238") if dunkel else (TINTE, TINTE)
        if dunkel:
            m.d.rectangle((0, 0, B, H), fill="#000000")
        m.tasten.append((0, 0, B, H, "m_wecken"))
        m.d.text((240, 112), uhr or "Gute Nacht", font=schrift(140 if uhr else 60), fill=warm, anchor="mm")
        if not w or not w["tage"]:
            return
        b = wetterbild(WETTER.get(w["art"], ("wolke", ""))[0], w["tag"], 76)
        if dunkel:
            m.bild.paste(Image.composite(b.convert("RGB"), Image.new("RGB", b.size), b.getchannel("A").point(lambda x: int(x * 0.42))), (58, 212))
        else:
            self.bild(m, w["art"], w["tag"], 96, 250, 76)
        m.d.text((150, 236), "%d°  %s" % (w["grad"], WETTER.get(w["art"], ("", ""))[1]), font=schrift(24), fill=warm, anchor="lm")
        if len(w["tage"]) > 1:
            t = w["tage"][1]
            m.d.text((150, 272), "Morgen %d° bis %d°, %s" % (t["min"], t["max"], WETTER.get(t["art"], ("", ""))[1]),
                     font=schrift(15, False), fill=blass, anchor="lm")

    def seite(self, m):
        w = self.daten
        m.taste(8, 8, 84, 58, "Menü", "m_start", FLAECHE, 18)
        m.taste(396, 8, 472, 58, "Ort", "m_orte", FLAECHE, 18)
        m.text(240, 33, kuerze(self.ort[0], schrift(22), 290), 22, True, 300)
        if not w or not w["tage"]:
            m.text(240, 170, "Der Wetterdienst antwortet gerade nicht" if self.fehlt else "Hole das Wetter ...", 24)
            return
        heute = w["tage"][0]
        self.bild(m, w["art"], w["tag"], 78, 124, 116)
        m.d.text((150, 108), "%d°" % w["grad"], font=schrift(56), fill=TINTE, anchor="lm")
        m.text(362, 88, WETTER.get(w["art"], ("", ""))[1], 19, True, 216)
        m.text(362, 118, "Heute %d° bis %d°" % (heute["min"], heute["max"]), 17, False, 216)
        if heute["regen"] is not None:
            m.text(362, 144, "%s: %d %%" % (self.nass(heute["art"]), heute["regen"]), 17, False, 216)
        for i, t in enumerate(w["tage"][1:4]):
            x = 8 + i * 157
            kasten(m.d, x, 188, x + 150, 300, kachel(i))
            m.text(x + 75, 203, "Morgen" if i == 0 else t["tag"], 16, True, 140)
            self.bild(m, t["art"], True, x + 40, 250, 62)
            m.text(x + 108, 238, "%d°" % t["max"], 24, True, 70)
            m.text(x + 108, 262, "%d°" % t["min"], 17, False, 70)
            if t["regen"] is not None:
                m.text(x + 75, 289, "%s %d %%" % (self.nass(t["art"]), t["regen"]), 13, False, 140)
        m.text(240, 311, "Wetterdaten: open-meteo.com", 12, False)


ZEILE, OBEN, SICHT = 50, 60, H - 60       # Zeilenhoehe, Beginn und Hoehe der Listen


class Musik:
    def __init__(self):
        self.seite = "start"        # start, quiz, spotify, auswahl, liste, tasten, hoeren, radio, wetter, nacht, frage
        self.stand = 0
        self.liste, self.titel, self.grund, self.rolle, self.quelle = [], "", "", 0, "auswahl"
        self.zeilenbilder = {}
        self.eingabe, self.suchart = "", "spotify"
        self.tastenbild = None
        self.status, self.lief, self.kontext = None, False, None
        self.cover, self.cover_url = None, None
        self.phase, self.sender = "", None
        self.davor = None           # Liste, aus der die Liederliste geoeffnet wurde
        self.blick = threading.Lock()
        self.getippt = -99.0        # wann zuletzt jemand getippt hat
        self.von_allein = False     # True: die Uhr kam von allein, nach der Geschichte oder als Standby
        self.standby = Standby()
        self.zurueck, self.tagsueber = "start", False   # Seite nach dem Wecken; am Tag ein helles Bild
        self.fische = False         # True: bewegtes Bild statt Uhr
        becken.bereite_vor(self.standby)
        self.frage = {}             # was FredKI gerade herausfinden soll
        try:
            with open(KAMERA) as f:
                self.kamera_drehen = int(json.load(f)["drehen"]) % 4
        except (OSError, ValueError, KeyError, TypeError):
            self.kamera_drehen = 0
        self.auftrag = 0            # nur die juengste Suche darf die Liste fuellen
        try:
            with open(SENDER) as f:
                self.meine = [[str(n), str(a)] for n, a in json.load(f)]
        except (OSError, ValueError, TypeError):
            self.meine = []
        self.wetter = Wetter(self.auffrischen)
        self.auftraege = queue.Queue()
        for ziel in (self.arbeite, self.wache):
            threading.Thread(target=ziel, daemon=True).start()

    def gehe(self, seite):
        self.seite, self.von_allein = seite, False
        self.stand += 1

    def zeige_nacht(self):
        # Niemandem die Seite wegnehmen, der gerade etwas aussucht
        if time.monotonic() - self.getippt > 20:
            self.gehe("nacht")
            self.von_allein, self.zurueck, self.tagsueber, self.fische = True, "start", False, False

    def ruhe(self):
        zurueck = "start" if self.seite == "frage" else self.seite
        self.gehe("nacht")
        self.von_allein, self.zurueck, self.tagsueber, self.fische = True, zurueck, True, self.bewegt()

    def dunkel(self):
        return not self.tagsueber or nachts()

    def bewegt(self):
        # True: bewegtes Bild statt Uhr
        if self.standby.bild == "uhr":
            return False
        becken.stelle_ein(self.standby)
        return True

    def aquarium(self):
        return self.seite == "nacht" and self.fische

    def auffrischen(self):
        self.stand += 1

    # ---- im Hintergrund ----
    def arbeite(self):
        # Alles der Reihe nach, damit schnelles Tippen nicht durcheinander kommt
        while True:
            funktion, werte = self.auftraege.get()
            try:
                funktion(*werte)
            except Exception as fehler:
                print("Musik:", type(fehler).__name__, fehler, flush=True)

    def tu(self, funktion, *werte):
        self.auftraege.put((funktion, werte))

    def wache(self):
        while True:
            time.sleep(0.4 if (self.status or {}).get("laedt") else 1)
            try:
                self.sieh_nach(spotify_frage("/status"))
            except Exception as fehler:
                print("Musik:", type(fehler).__name__, fehler, flush=True)

    def sieh_nach(self, s):
        with self.blick:            # wird von zwei Seiten aufgerufen
            self.werte_aus(s)

    def steuere(self, pfad):
        spotify_sende(pfad)
        time.sleep(0.3)             # gleich nachsehen statt auf die naechste Runde zu warten
        self.sieh_nach(spotify_frage("/status"))

    def werte_aus(self, s):
        spielt = bool(s) and not s.get("stopped") and not s.get("paused")
        titel = (s or {}).get("track") or {}
        neu = None
        if s and not s.get("stopped") and not titel:
            # Beim Weiterschalten nennt der Player kurz kein Lied: Seite stehen lassen
            leer = dict.fromkeys(("uri", "bild"), None) | dict.fromkeys(("name", "wer", "album", "datum"), "")
            neu = {**leer, **(self.status or {}), "spielt": spielt, "kontext": s.get("context_uri") or "", "laedt": True}
        elif s and not s.get("stopped"):
            neu = {"laedt": False, "spielt": spielt, "uri": titel.get("uri"), "kontext": s.get("context_uri") or "",
                   "name": titel.get("name") or "", "wer": ", ".join(titel.get("artist_names") or []),
                   "album": titel.get("album_name") or "", "datum": str(titel.get("release_date") or ""),
                   "bild": titel.get("album_cover_url")}
        if neu != self.status:
            self.status = neu
            self.stand += 1
        if spielt:
            if not self.lief and self.phase == "hoeren" and self.sender and self.sender[2]:
                sende_befehl("stopp")       # am Handy gestartet: Radio aus
            anders, self.kontext = neu["kontext"] != self.kontext, neu["kontext"]
            # Neue Karte gleich zeigen. Haengt Spotify nur aehnliche Lieder an, niemanden beim Suchen stoeren
            if anders and not neu["kontext"].startswith("spotify:station:"):
                self.gehe("spotify")
            elif not self.lief and (self.seite in ("quiz", "hoeren") or self.von_allein):
                self.gehe("spotify")
        self.lief = spielt
        if neu and not neu["laedt"] and neu["bild"] != self.cover_url:
            self.cover_url, self.cover = neu["bild"], None
            threading.Thread(target=self.hole_cover, args=(neu["bild"],), daemon=True).start()

    def hole_cover(self, url):
        if not (url or "").startswith("https://"):
            return
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=KOPF), timeout=5) as r:
                bild = Image.open(io.BytesIO(r.read(3000000))).convert("RGB")
            bild = bild.resize((150, 150), Image.BILINEAR)
            if url == self.cover_url:       # sonst laeuft schon das naechste Lied
                self.cover = bild
                self.stand += 1
        except (OSError, ValueError) as fehler:
            print("Bild:", fehler, flush=True)

    def merke(self, z):
        phase = z.get("phase")
        self.sender = (z.get("sender", ""), z.get("adresse", ""), z.get("laeuft")) if phase == "hoeren" else None
        if phase != self.phase:
            self.phase = phase
            if phase in QUIZ_PHASEN:
                self.gehe("quiz")
            elif phase == "hoeren":
                self.gehe("hoeren")
            elif self.seite == "hoeren":
                self.gehe("start")

    # ---- FredKI: Huelle zeigen oder sprechen, dann bei Spotify suchen ----
    def lernt(self):
        return self.seite == "frage" and self.frage.get("stand") in ("schau", "hoert", "denkt")

    def frage_fredki(self, art):
        self.brich_ab()
        self.auftrag += 1
        f = self.frage = {"nr": time.time_ns(), "art": art, "stand": "schau" if art == "bild" else "hoert"}
        self.gehe("frage")
        threading.Thread(target=self.beantworte, args=(f,), daemon=True).start()

    def brich_ab(self):
        f, self.frage = self.frage, {}
        loesche(FOTO_AUFTRAG)
        if f.get("weiter"):
            self.tu(f.pop("weiter"))

    def gilt(self, f):
        return self.frage is f and self.seite == "frage"

    def melde(self, f, **neu):
        if self.gilt(f):
            f.update(neu)
            self.stand += 1

    def beantworte(self, f):
        try:
            if not fredki.zugang():
                raise fredki.Fehler("FredKI ist noch nicht verbunden. Das geht beim Einrichten am Computer.")
            wort, folge = self.sieh_huelle(f) if f["art"] == "bild" else self.hoere_zu(f)
            if not self.gilt(f):
                return
            self.melde(f, wort=wort, stand="denkt", text="Suche bei Spotify:")
            liste, grund = self.suche_spotify(wort)
            if f["art"] == "bild":              # eine Huelle ist nie ein einzelnes Lied
                liste = [e for e in liste if ":track:" not in e["uri"]]
            if not self.gilt(f):
                return
            if not liste:
                raise fredki.Fehler("Bei Spotify habe ich das nicht gefunden." if grund.startswith("Nichts") else grund)
            bester, sicher = fredki.waehle(liste, wort, folge)
            f.pop("weiter", None)               # es laeuft gleich etwas Neues
            if sicher:
                print("FredKI spielt:", bester["text"], flush=True)
                self.tu(self.spiele, bester)
            else:
                self.titel, self.quelle, self.rolle = "Meinst du das?", "auswahl", 0
                self.liste = fredki.ordne(liste, wort)
                self.gehe("liste")
        except fredki.Fehler as fehler:
            self.scheitere(f, str(fehler))
        except Exception as fehler:
            print("FredKI:", type(fehler).__name__, fehler, flush=True)
            self.scheitere(f, "Da ist etwas schiefgegangen. Bitte noch einmal versuchen.")
        finally:
            weiter = f.pop("weiter", None)
            if weiter:
                self.tu(weiter)

    def scheitere(self, f, grund):
        self.melde(f, stand="fehler", grund=grund)

    def bestelle_foto(self, f, **mehr):
        f["ende"] = time.monotonic() + 27
        schreibe_liste(FOTO_AUFTRAG, {"nr": f["nr"], "drehen": self.kamera_drehen, **mehr})

    def schaut(self):
        return self.seite == "frage" and self.frage.get("stand") == "schau"

    def sieh_huelle(self, f):
        loesche(FOTO_FERTIG)
        loesche(LIVE)
        self.bestelle_foto(f)
        beginn, gesehen = time.monotonic(), False
        while True:
            time.sleep(0.2)
            if not self.gilt(f):
                return "", None
            try:
                with open(FOTO_FERTIG) as g:
                    if json.load(g).get("nr") == f["nr"]:
                        break
            except (OSError, ValueError):
                pass
            gesehen = gesehen or os.path.exists(LIVE)
            if time.monotonic() > (f["ende"] if gesehen else beginn + 12):
                loesche(FOTO_AUFTRAG)
                raise fredki.Fehler("Die Kamera hat kein Bild geliefert. Ist sie angeschlossen und frei?")
        with open(FOTO, "rb") as g:
            bild = g.read()
        self.melde(f, stand="denkt", text="FredKI liest die Hülle ...", bild=bild)
        h = fredki.lies_huelle(bild)
        if not h["titel"]:
            raise fredki.Fehler("FredKI konnte keinen Titel lesen. Bitte näher heran und für mehr Licht sorgen.")
        return " ".join(t for t in (h["titel"], str(h["folge"] or ""), h["folgentitel"]) if t), h["folge"]

    def hoere_zu(self, f):
        geraet = mikro.finde()
        if not geraet:
            raise fredki.Fehler("Ich finde kein Mikrofon.")
        # Musik anhalten, sonst hoert FredKI nur die. Kommt nichts dabei heraus, geht sie weiter
        if self.sender and self.sender[2]:
            sende_befehl("pause")
            f["weiter"] = lambda: self.phase == "hoeren" and not (self.sender or (0, 0, 1))[2] and sende_befehl("pause")
        elif (self.status or {}).get("spielt"):
            spotify_sende("/player/pause")
            f["weiter"] = lambda: self.steuere("/player/resume")
        self.melde(f, bereit=True)
        ton = mikro.nimm_auf(geraet, lambda: self.gilt(f), lambda: bool(f.get("fertig")))
        if not self.gilt(f):
            return "", None
        if not ton:
            raise fredki.Fehler("Ich habe nichts gehört.")
        self.melde(f, stand="denkt", text="FredKI hört sich das an ...")
        text = fredki.lies_sprache(ton)
        if not text:
            raise fredki.Fehler("FredKI hat nichts verstanden. Bitte noch einmal.")
        return fredki.suchwort(text), None

    def zeichne_frage(self, m):
        f = self.frage
        stand, bild = f.get("stand"), f.get("art") == "bild"
        if stand == "schau":
            feld = livebild.lies()
            if feld:
                m.bild.paste(feld, (livebild.X, livebild.Y))
            else:
                m.symbol("kassette", 168, 130, 110)
                m.text(168, 214, "Kamera startet ...", 19, False, 320)
            m.text(406, 28, "Kassette", 20, True, 130)
            m.text(406, 52, "zeigen", 20, True, 130)
            for i, zeile in enumerate(("Ruhig halten, dann", "kommt das Foto", "von allein.")):
                m.text(406, 80 + i * 19, zeile, 13, False, 134)
            m.taste(340, 136, 472, 200, "Foto", "m_f_foto", AKTIV, 23)
            m.taste(340, 206, 472, 256, "Drehen", "m_f_drehen", FLAECHE, 18)
            m.taste(340, 262, 472, 314, "Abbrechen", "m_f_zu", FLAECHE, 18)
            return
        m.text(240, 34, "Kassette zeigen" if bild else "Sprechen", 28)
        if stand == "fehler":
            m.text(240, 82, kuerze("„%s“" % f["wort"], schrift(20), 450) if f.get("wort") else "Das hat nicht geklappt", 20)
            for i, zeile in enumerate(umbruch(f.get("grund", ""), schrift(19, False), 440, 4)):
                m.text(240, 122 + i * 28, zeile, 19, False)
            m.taste(8, 246, 156, 312, "Menü", "m_f_zu", FLAECHE, 20)
            m.taste(164, 246, 316, 312, "Eintippen", "m_f_selbst", FLAECHE, 19)
            m.taste(324, 246, 472, 312, "Noch einmal", "m_frage:" + f["art"], AKTIV, 19)
            return
        if f.get("bild"):
            try:
                foto = Image.open(io.BytesIO(f["bild"])).convert("RGB")
                foto.thumbnail((220, 165))
                m.bild.paste(foto, (240 - foto.width // 2, 142 - foto.height // 2))
            except (OSError, ValueError):
                pass
        else:
            m.symbol("kassette" if bild else "mikro", 240, 116, 96)
        if stand == "hoert":
            m.text(240, 186, "Jetzt sprechen" if f.get("bereit") else "Einen Moment ...", 24)
            m.text(240, 218, "zum Beispiel: Die kleine Hexe, Teil 1", 17, False)
        elif stand == "denkt":
            m.text(240, 238 if f.get("bild") and not f.get("wort") else 186 if not f.get("bild") else 236,
                   f.get("text", "") if not f.get("wort") else kuerze(f["text"] + " " + f["wort"], schrift(18), 456), 18)
        if stand == "hoert" and f.get("bereit"):
            m.taste(8, 256, 236, 314, "Abbrechen", "m_f_zu", FLAECHE, 20)
            m.taste(244, 256, 472, 314, "Fertig", "m_f_fertig", AKTIV, 22)
        else:
            m.taste(120, 256, 360, 314, "Abbrechen", "m_f_zu", FLAECHE, 20)

    def fuelle(self, titel, quelle, funktion, *werte):
        self.auftrag += 1
        nummer = self.auftrag
        self.titel, self.quelle, self.liste, self.rolle, self.grund = titel, quelle, None, 0, ""
        self.gehe("liste")

        def lauf():
            try:
                liste, grund = funktion(*werte)
            except Exception as fehler:
                print("Liste:", type(fehler).__name__, fehler, flush=True)
                liste, grund = [], "Das hat nicht geklappt. Bitte noch einmal versuchen."
            if nummer == self.auftrag:
                self.liste, self.grund = liste, grund
                self.stand += 1
        threading.Thread(target=lauf, daemon=True).start()

    # ---- Listen ----
    def hole_playlists(self):
        antwort = spotify_frage("/library/playlists?limit=200", 20)
        if antwort is None:
            return [], "Spotify antwortet nicht. Bitte in den Einstellungen die Anmeldung prüfen."
        liste = [spotify_eintrag(e) for e in antwort.get("items") or []]
        konto = (spotify_frage("/status") or {}).get("username")
        if konto:
            liste.insert(0, {"text": "Lieblingslieder", "neben": "", "uri": "spotify:user:%s:collection" % konto})
        return liste, "Noch keine Playlists vorhanden."

    def hole_alben(self):
        antwort = spotify_frage("/library/albums?limit=200", 20)
        if antwort is None:
            return [], "Spotify antwortet nicht. Bitte in den Einstellungen die Anmeldung prüfen."
        return [spotify_eintrag(e) for e in antwort.get("items") or []], \
            "Noch keine Alben gespeichert. In der Spotify-App bei einem Album auf das Plus tippen."

    def suche_spotify(self, wort):
        frage = "?limit=12&q=" + urllib.parse.quote(wort)
        arten = (("albums", "Album"), ("tracks", "Lied"), ("playlists", "Playlist"))
        with ThreadPoolExecutor(3) as helfer:
            antworten = list(helfer.map(lambda a: spotify_frage("/search/" + a[0] + frage, 20), arten))
        if all(x is None for x in antworten):
            return [], "Die Spotify-Suche antwortet nicht. Playlists und Alben gehen trotzdem."
        spalten = [[spotify_eintrag(e, art) for e in (x or {}).get("items") or []] for x, (_, art) in zip(antworten, arten)]
        return [s[i] for i in range(12) for s in spalten if i < len(s)], "Nichts gefunden."

    def hole_sender(self, *fragen):
        for frage in fragen:
            liste = suche_sender(**frage)
            if liste is None:
                return [], "Das Senderverzeichnis antwortet nicht. Bitte WLAN prüfen."
            if liste:
                return liste, ""
        return [], "Kein Sender gefunden."

    def zeige_lieder(self, titel, kontext, quelle, einzeln):
        # Lieder einer Playlist oder eines Albums; der Player liefert die Namen nach und nach
        self.auftrag += 1
        nummer = self.auftrag
        self.titel, self.quelle, self.liste, self.rolle, self.grund = titel, quelle, None, 0, ""
        self.gehe("liste")

        def lauf():
            alles = {"text": "Alles von vorn abspielen", "neben": "", "uri": kontext, "alles": True}
            ende, gesucht, stand = time.monotonic() + 60, False, None
            while nummer == self.auftrag and time.monotonic() < ende:
                a = spotify_frage("/context/tracks?uri=" + urllib.parse.quote(kontext), 10)
                if a is None or (not a.get("ready") and time.monotonic() > ende - 40):
                    break
                if a.get("ready") and a.get("cached", 0) != stand:
                    stand, liste = a.get("cached", 0), [alles]
                    for i, e in enumerate(a.get("tracks") or []):
                        lied = e.get("track") or {}
                        liste.append({"text": lied.get("name") or "Lied %d" % (i + 1), "uri": e["uri"], "in": kontext,
                                      "neben": ", ".join(lied.get("artist_names") or [])})
                    if (stand or not liste[1:]) and nummer == self.auftrag:
                        jetzt = (self.status or {}).get("uri")
                        if not gesucht:     # beim laufenden Lied aufschlagen
                            self.rolle = max(0, next((i for i, e in enumerate(liste) if e.get("in") and e["uri"] == jetzt), 0) - 1) * ZEILE
                            gesucht = True
                        self.liste = liste
                        self.stand += 1
                    if stand >= a.get("length", 0):
                        return
                time.sleep(0.7)
            if self.liste is None and nummer == self.auftrag:
                if einzeln:                 # keine Liederliste zu bekommen: wenigstens abspielen
                    self.tu(self.spiele, alles)
                else:
                    self.liste, self.grund = [], "Die Lieder lassen sich gerade nicht anzeigen."
                    self.stand += 1
        threading.Thread(target=lauf, daemon=True).start()

    def eigene_sender(self):
        return [{"text": n, "neben": "", "sender": [n, a]} for n, a in self.meine], \
            "Noch leer. Einen Sender anhören und dann auf Merken tippen."

    # ---- Auftraege ----
    def spiele(self, eintrag):
        if eintrag.get("sender"):
            sende_befehl("hoeren:" + json.dumps(eintrag["sender"]))
            self.gehe("hoeren")
            return
        if self.phase not in ("bereit", ""):
            sende_befehl("stopp")
        auftrag = {"uri": eintrag["in"], "skip_to_uri": eintrag["uri"]} if eintrag.get("in") else {"uri": eintrag["uri"]}
        if spotify_sende("/player/play", auftrag, 20):
            self.sieh_nach(spotify_frage("/status"))
            self.gehe("spotify")
        else:
            self.titel, self.liste, self.grund = "Spotify", [], "Das lässt sich gerade nicht abspielen."
            self.gehe("liste")

    def lauter(self, schritt):
        if self.sender:
            sende_befehl("%s:%d" % ("lauter" if schritt > 0 else "leiser", abs(schritt)))
            return
        stand = spotify_frage("/player/volume")
        if stand:
            spotify_sende("/player/volume", {"volume": max(0, min(100, int(stand["value"]) + schritt))})

    def merke_sender(self):
        if not self.sender:
            return
        name, adresse, _ = self.sender
        if any(a == adresse for _, a in self.meine):
            self.meine = [e for e in self.meine if e[1] != adresse]
        else:
            self.meine = self.meine + [[name, adresse]]
        with open(SENDER + ".neu", "w") as f:
            json.dump(self.meine, f)
        os.replace(SENDER + ".neu", SENDER)

    # ---- Tasten ----
    def taste(self, befehl):
        self.getippt = time.monotonic()
        art, _, wert = befehl.partition(":")
        self.stand += 1
        if art in ("m_start", "m_quiz", "m_auswahl", "m_radio"):
            self.auftrag += 1
            self.gehe(art[2:])
        elif art == "m_wetter":
            self.auftrag += 1
            self.eingabe, self.suchart = "", "wetter"
            self.gehe("wetter" if self.wetter.ort else "tasten")
        elif art == "m_nacht":
            self.gehe("nacht")
            self.zurueck, self.fische = "start", self.bewegt()
            self.tagsueber = self.fische    # die Uhr ist hier immer die dunkle Nachtuhr
        elif art == "m_wecken":
            self.gehe(self.zurueck)
        elif art == "m_frage":
            self.frage_fredki(wert)
        elif art == "m_f_fertig":
            self.frage["fertig"] = True
        elif art == "m_f_foto" and self.schaut():
            self.bestelle_foto(self.frage, jetzt=True)
        elif art == "m_f_drehen" and self.schaut():
            self.kamera_drehen = (self.kamera_drehen + 1) % 4
            schreibe_liste(KAMERA, {"drehen": self.kamera_drehen})
            self.bestelle_foto(self.frage)
        elif art == "m_f_zu":
            self.brich_ab()
            self.gehe("start")
        elif art == "m_f_selbst":
            wort = self.frage.get("wort", "")
            self.brich_ab()
            self.taste("m_suche:spotify")
            self.eingabe = wort[:40]
        elif art == "m_orte":
            if not self.wetter.orte:
                self.taste("m_suche:wetter")
                return
            self.auftrag += 1
            self.titel, self.quelle, self.liste, self.rolle = "Welcher Ort?", "wetter", self.wetter.verlauf(), 0
            self.gehe("liste")
        elif art == "m_spotify":
            self.gehe("spotify" if self.status else "auswahl")
        elif art == "m_internet":
            self.gehe("hoeren" if self.phase == "hoeren" else "radio")
        elif art == "m_lieder" and self.status:
            self.zeige_lieder("Lieder", self.status["kontext"], "spotify", False)
        elif art == "m_liste" and self.davor:
            self.auftrag += 1
            self.titel, self.quelle, self.liste, self.rolle = self.davor
            self.gehe("liste")
        elif art == "m_playlists":
            self.fuelle("Playlists", "auswahl", self.hole_playlists)
        elif art == "m_alben":
            self.fuelle("Alben", "auswahl", self.hole_alben)
        elif art == "m_meine":
            self.fuelle("Meine Sender", "radio", self.eigene_sender)
        elif art == "m_beliebt":
            self.fuelle("Beliebte Sender", "radio", self.hole_sender, {"countrycode": "DE"})
        elif art == "m_kinder":
            self.fuelle("Für Kinder", "radio", self.hole_sender, {"tag": "kinder", "countrycode": "DE"}, {"tag": "kinder"})
        elif art == "m_suche":
            self.eingabe, self.suchart = "", wert
            self.gehe("tasten")
        elif art == "m_z":
            self.eingabe = (self.eingabe + befehl[4:])[:40]
        elif art == "m_weg":
            self.eingabe = self.eingabe[:-1]
        elif art == "m_ok" and self.eingabe.strip():
            wort = self.eingabe.strip()
            if self.suchart == "radio":
                self.fuelle("Suche: " + wort, "radio", self.hole_sender, {"name": wort, "countrycode": "DE"}, {"name": wort})
            elif self.suchart == "wetter":
                self.fuelle("Welcher Ort?", "suche:wetter", suche_ort, wort)
            else:
                self.fuelle("Suche: " + wort, "auswahl", self.suche_spotify, wort)
        elif art == "m_nimm" and int(wert) < len(self.liste or []):
            eintrag = self.liste[int(wert)]
            print("Auswahl:", eintrag["text"], flush=True)
            if "ort" in eintrag:
                self.wetter.setze_ort(eintrag["ort"], eintrag["neben"])
                self.gehe("wetter")
                return
            if "uri" in eintrag and not eintrag.get("alles") and "in" not in eintrag and ":track:" not in eintrag["uri"]:
                self.davor = self.titel, self.quelle, self.liste, self.rolle
                self.zeige_lieder(eintrag["text"], eintrag["uri"], "liste", True)
                return
            self.auftrag += 1           # Namen nicht mehr nachladen
            self.titel, self.liste = "Einen Moment ...", None
            self.tu(self.spiele, eintrag)
        elif art == "m_pause":
            if self.seite == "hoeren":
                self.tu(sende_befehl, "pause")
            else:
                self.tu(self.steuere, "/player/playpause")
        elif art in ("m_next", "m_prev"):
            self.tu(self.steuere, "/player/" + art[2:])
        elif art == "m_laut":
            self.tu(self.lauter, int(wert))
        elif art == "m_merken":
            self.merke_sender()

    # ---- Bilder ----
    def zustaendig(self, z):
        return bool(z) and z.get("phase") not in QUIZ_PHASEN[:5] + ("aus",) and self.seite != "quiz"

    def ansicht(self):
        return self.seite, self.titel, self.liste is None, self.status is None

    def schluessel(self, z):
        if self.aquarium():
            return "aquarium", self.dunkel(), becken.dran
        return self.seite, self.stand, uhrzeit() if self.seite in ("start", "nacht") else "", z.get("sender"), z.get("titel"), z.get("laeuft"), z.get("stoerung")

    def kopf(self, m, text):
        m.taste(8, 8, 84, 58, "Menü", "m_start", FLAECHE, 18)
        m.taste(346, 8, 406, 58, "-", "m_laut:-6", FLAECHE, 30)
        m.taste(412, 8, 472, 58, "+", "m_laut:6", FLAECHE, 30)
        m.text(215, 33, text, 22, True, 240)

    # ---- Listen zum Scrollen ----
    def farben_neu(self):
        self.tastenbild = None
        self.zeilenbilder.clear()
        self.stand += 1

    def zeilen(self):
        return self.liste if self.seite == "liste" else None

    def hoehe(self):
        return len(self.zeilen() or []) * ZEILE + 4

    def rolle_auf(self, ziel):
        ziel = int(max(0, min(ziel, self.hoehe() - SICHT)))
        bewegt, self.rolle = ziel != self.rolle, ziel
        return bewegt

    def zeilenbild(self, e, aktiv, breite):
        schluessel = e["text"], e["neben"], e.get("rechts"), e.get("wechsel"), aktiv, breite
        if schluessel not in self.zeilenbilder:
            if len(self.zeilenbilder) > 150:
                self.zeilenbilder.clear()
            bild = Image.new("RGB", (breite, ZEILE - 4), GRUND)
            d = ImageDraw.Draw(bild)
            kasten(d, 0, 0, breite - 1, ZEILE - 5, AKTIV if aktiv else FLAECHE)
            platz, oben = breite - 24, 15 if e["neben"] else 23
            if e.get("rechts"):
                platz -= 170
                d.text((breite - 12, 15 if e["wechsel"] else 23), e["rechts"], font=schrift(18), fill=TINTE, anchor="rm")
                d.text((breite - 12, 34), e["wechsel"], font=schrift(14), fill=e["farbe"], anchor="rm")
            d.text((12, oben), kuerze(e["text"], schrift(19), platz), font=schrift(19), fill=TINTE, anchor="lm")
            if e["neben"]:
                d.text((12, 34), kuerze(e["neben"], schrift(13, False), platz), font=schrift(13, False), fill=TINTE, anchor="lm")
            self.zeilenbilder[schluessel] = bild, rgb565(bild)
        return self.zeilenbilder[schluessel]

    @staticmethod
    def hervor(e, s):
        return bool(e.get("aktiv") or e.get("alles") or (s and e.get("in") and e["in"] == s["kontext"] and e["uri"] == s["uri"]))

    def griff(self, ganz):
        laenge = max(44, SICHT * SICHT // ganz)
        return (SICHT - laenge) * self.rolle // (ganz - SICHT), laenge

    def schnell(self):
        # Dasselbe wie zeichne_liste, nur aus fertigen Zeilen zusammengesetzt: spart dem Pi die meiste Arbeit
        liste, s = self.zeilen(), self.status
        if not liste:
            return None             # gerade ist eine andere Seite an der Reihe
        ganz = len(liste) * ZEILE + 4
        self.rolle = rolle = int(max(0, min(self.rolle, ganz - SICHT)))
        breite = 428 if ganz > SICHT else 464
        grund = rgb565(Image.new("RGB", (1, 1), GRUND))[0, 0]
        bild = np.full((SICHT, B), grund, dtype="<u2")
        for i in range(rolle // ZEILE, min(len(liste), (rolle + SICHT) // ZEILE + 1)):
            zeile, y = self.zeilenbild(liste[i], self.hervor(liste[i], s), breite)[1], i * ZEILE - rolle
            oben, unten = max(0, y), min(SICHT, y + ZEILE - 4)
            if unten > oben:
                bild[oben:unten, 8:8 + breite] = zeile[oben - y:unten - y]
        if ganz > SICHT:
            y, laenge = self.griff(ganz)
            rand = Image.new("RGB", (18, SICHT), GRUND)
            d = ImageDraw.Draw(rand)
            d.rounded_rectangle((1, 0, 17, SICHT - 3), 8, fill=FLAECHE)
            d.rounded_rectangle((1, y, 17, y + laenge - 4), 8, fill=TINTE)
            bild[:, 449:467] = rgb565(rand)
        return bild

    def zeichne_liste(self, m, s):
        # Nur die sichtbaren Zeilen, damit es auch auf dem alten Pi fluessig bleibt
        liste = self.zeilen()
        if liste is None:
            m.text(240, 170, "Einen Moment ...", 24)
            return
        if not liste:
            for i, zeile in enumerate(umbruch(self.grund, schrift(19, False), 430, 4)):
                m.text(240, 130 + i * 28, zeile, 19, False)
            return
        ganz = len(liste) * ZEILE + 4
        self.rolle = rolle = int(max(0, min(self.rolle, ganz - SICHT)))
        breite = 428 if ganz > SICHT else 464
        m.d.rectangle((0, OBEN, B, H), fill=GRUND)
        for i in range(rolle // ZEILE, min(len(liste), (rolle + SICHT) // ZEILE + 1)):
            e, y = liste[i], OBEN + i * ZEILE - rolle
            aktiv = self.hervor(e, s)
            m.bild.paste(self.zeilenbild(e, aktiv, breite)[0], (8, y))
            if min(y + ZEILE - 4, H) - max(y, OBEN) >= 12:
                m.tasten.append((8, max(y, OBEN), 8 + breite, min(y + ZEILE - 4, H), e.get("befehl") or "m_nimm:%d" % i))
        m.bild.paste(grundbild().crop((0, 0, B, OBEN)), (0, 0))
        if ganz > SICHT:                    # Griff am rechten Rand, fuer lange Listen
            y, laenge = self.griff(ganz)
            m.d.rounded_rectangle((450, OBEN, 466, H - 3), 8, fill=FLAECHE)
            m.d.rounded_rectangle((450, OBEN + y, 466, OBEN + y + laenge - 4), 8, fill=TINTE)

    def tastatur(self):
        if not self.tastenbild:     # nur einmal zeichnen, das spart Zeit
            m = Maler()
            for r, zeichen in enumerate(("1234567890", "qwertzuiop", "asdfghjklö", "yxcvbnmäüß")):
                for i, z in enumerate(zeichen):
                    m.taste(i * 48 + 2, 52 + r * 53, i * 48 + 46, 101 + r * 53, z, "m_z:" + z, FLAECHE, 22)
            m.taste(2, 266, 118, 316, "Abbrechen", "m_zurueck", FLAECHE, 16)
            m.taste(122, 266, 258, 316, "Leerzeichen", "m_z: ", FLAECHE, 15)
            m.taste(262, 266, 334, 316, "<-", "m_weg", AKTIV, 22)
            m.taste(338, 266, 478, 316, "Suchen", "m_ok", AKTIV, 20)
            self.tastenbild = m
        m = Maler(self.tastenbild.bild.copy())
        ziel, frage = {"radio": ("m_radio", "Welcher Sender?"), "wetter": ("m_wetter" if self.wetter.ort else "m_start", "Welcher Ort? Name oder Postleitzahl")}.get(
            self.suchart, ("m_auswahl", "Titel, Geschichte oder Interpret"))
        m.tasten = [t[:4] + (ziel if t[4] == "m_zurueck" else t[4],) for t in self.tastenbild.tasten]
        m.text(240, 11, frage, 13, False)
        m.d.rectangle((4, 21, 476, 48), outline=TINTE, width=2)
        m.d.text((10, 35), self.eingabe + "|", font=schrift(18), fill=TINTE, anchor="lm")
        return m

    def zeichne(self, z, ohne_netz=False):
        m, seite, s = Maler(), self.seite, self.status
        if seite == "spotify" and not s:
            seite = "auswahl"
        if seite == "hoeren" and z.get("phase") != "hoeren":
            seite = "radio"
        if seite == "tasten":
            m = self.tastatur()
        elif seite == "start":
            m.d.text((18, 32), "Musikbox", font=schrift(28), fill=TINTE, anchor="lm")
            if ohne_netz:
                m.text(342, 32, "Kein WLAN", 17, True, 200)
            else:
                m.symbol("wlan", 362 if uhrzeit() else 446, 32, 30)
            m.d.text((464, 32), uhrzeit(), font=schrift(24), fill=TINTE, anchor="rm")
            if aussehen in KACHELN and not ohne_netz:
                farben = ("#d9552b", "#f08a4b", "#f2b544", "#8fc7b8") if aussehen == "retro" else ("#ff7a7a", "#ffcf3f", "#6fcf74", "#5fb4f5")
                for i, ton in enumerate(farben):
                    m.d.rounded_rectangle((200, 20 + i * 6, 330, 24 + i * 6), 2, fill=ton)
            if uhrzeit():                   # Tippen auf die Uhr zeigt die Nachtuhr
                m.tasten.append((388, 4, 476, 56, "m_nacht"))
            an, radio = bool(s and s["spielt"]), z.get("phase") == "hoeren"
            tasten = [("Radio", "radio", "m_internet", radio), ("Quiz", "frage", "m_quiz", False)]
            if SPOTIFY_DA:
                tasten.insert(0, ("Spotify", "note", "m_spotify", an))
            breit = 375 // len(tasten) - 6
            for i, (name, bild, befehl, laeuft) in enumerate(tasten):
                x = 8 + i * (breit + 6)
                mitte = x + breit // 2
                m.taste(x, 62, x + breit, 228, "", befehl, AKTIV if laeuft else kachel(i))
                if laeuft and aussehen in KACHELN:      # zwischen bunten Tasten faellt die Farbe allein nicht auf
                    m.d.rounded_rectangle((x, 62, x + breit, 228), ECKEN[aussehen], outline=TINTE, width=3)
                m.symbol(bild, mitte, 124, 64)
                m.text(mitte, 194, name, 20, True, breit - 5)
                if laeuft:
                    m.text(mitte, 216, "läuft" if aussehen in KACHELN else "läuft gerade", 12, False, breit - 5)
            self.wetter.taste(m, 384, 62, 472, 228)
            tasten = [("Einstellungen", "zahnrad", "e_menue"), ("Ausschalten", "aus", "frage_aus")]
            if SPOTIFY_DA:                  # die Geschichte zur Kassette kommt von Spotify
                tasten.insert(0, ("Kassette", "kassette", "m_frage:bild"))
            breit = 471 // len(tasten) - 7
            for i, (name, bild, befehl) in enumerate(tasten):
                x = 8 + i * (breit + 7)
                m.taste(x, 238, x + breit, 312, "", befehl, FLAECHE if aussehen == "retro" else kachel(i + 5))
                m.symbol(bild, x + breit // 2, 262, 32)
                m.text(x + breit // 2, 296, name, 16, True, breit - 6)
        elif self.aquarium():
            m = Maler(Image.fromarray(becken.hole(self.dunkel()).bild))
            m.tasten.append((0, 0, B, H, "m_wecken"))
        elif seite == "nacht":
            self.wetter.nacht(m, self.dunkel())
        elif seite == "frage":
            self.zeichne_frage(m)
        elif seite == "wetter":
            self.wetter.seite(m)
        elif seite == "auswahl":
            m.text(240, 35, "Spotify", 30, True, 290)
            m.taste(8, 8, 84, 62, "Menü", "m_start", FLAECHE, 19)
            tasten = (("Kassette", "m_frage:bild"), ("Suchen", "m_suche:spotify"), ("Playlists", "m_playlists"), ("Alben", "m_alben"))
            for i, (name, befehl) in enumerate(tasten):
                x, y = 8 + (i % 2) * 235, 72 + (i // 2) * (82 if s else 122)
                m.taste(x, y, x + 229, y + (76 if s else 116), name, befehl, kachel(i), 24)
            if s:
                m.taste(8, 236, 472, 312, "Läuft gerade", "m_spotify", AKTIV, 24)
        elif seite == "radio":
            m.text(240, 35, "Internetradio", 30, True, 290)
            m.taste(8, 8, 84, 62, "Menü", "m_start", FLAECHE, 19)
            if z.get("phase") == "hoeren":
                m.taste(396, 8, 472, 62, "Läuft", "m_internet", AKTIV, 18)
            for i, (name, befehl) in enumerate((("Meine Sender", "m_meine"), ("Beliebte", "m_beliebt"),
                                                ("Für Kinder", "m_kinder"), ("Suchen", "m_suche:radio"))):
                x, y = 12 + (i % 2) * 234, 78 + (i // 2) * 122
                m.taste(x, y, x + 222, y + 110, name, befehl, kachel(i), 26)
        elif seite == "liste":
            self.zeichne_liste(m, s)
            m.taste(8, 6, 96, 52, "Zurück", "m_" + self.quelle, FLAECHE, 18)
            m.text(288, 29, kuerze(self.titel, schrift(22), 350), 22, True, 360)
        elif seite == "spotify":
            self.kopf(m, "")
            m.taste(92, 8, 338, 58, "Kassette zeigen", "m_frage:bild", FLAECHE, 18)
            x, breite = 240, 456
            if s["laedt"]:
                s = {**s, "name": "Einen Moment ...", "wer": "", "album": "Einen Moment ...", "datum": "", "bild": ""}
            if self.cover and self.cover_url == s["bild"]:
                m.bild.paste(self.cover, (12, 74))
                x, breite = 322, 292
            groesse, zeilen = passend(s["name"], 26, 18, breite, 3)
            y = 92
            for zeile in zeilen:
                m.text(x, y, zeile, groesse, True, breite)
                y += groesse + 6
            m.text(x, y + 8, kuerze(s["wer"], schrift(18, False), breite), 18, False, breite)
            jahr = re.search(r"(19|20)\d\d", s["datum"])
            album = s["album"] + (" (%s)" % jahr.group(0) if jahr else "")
            if s["album"] != s["name"] or jahr:
                m.text(x, y + 36, kuerze(album, schrift(15, False), breite), 15, False, breite)
            m.taste(8, 240, 78, 312, "|\u25c0", "m_prev", FLAECHE, 22)
            m.taste(84, 240, 204, 312, "Stopp" if s["spielt"] else "Weiter", "m_pause", AKTIV, 22)
            m.taste(210, 240, 280, 312, "\u25b6|", "m_next", FLAECHE, 22)
            einzeln = s["kontext"].startswith(("spotify:track:", "spotify:station:")) or not s["kontext"]
            if not einzeln:
                m.taste(286, 240, 374, 312, "Lieder", "m_lieder", FLAECHE, 18)
            m.taste(286 if einzeln else 380, 240, 472, 312, "Auswahl", "m_auswahl", FLAECHE, 18)
        elif seite == "hoeren":
            self.kopf(m, "Internetradio")
            groesse, zeilen = passend(z["sender"], 32, 20, 456, 2)
            for i, zeile in enumerate(zeilen):
                m.text(240, 98 + i * (groesse + 8), zeile, groesse)
            text = z.get("titel") or ""
            if z.get("stoerung"):
                text = "Der Sender antwortet nicht. Ich versuche es weiter ..."
            elif not z.get("laeuft"):
                text = "Angehalten"
            for i, zeile in enumerate(umbruch(text, schrift(19, False), 440, 2)):
                m.text(240, 178 + i * 26, zeile, 19, False)
            gemerkt = any(a == z.get("adresse") for _, a in self.meine)
            m.taste(8, 240, 158, 312, "Stopp" if z.get("laeuft") else "Weiter", "m_pause", AKTIV, 24)
            m.taste(165, 240, 315, 312, "Vergessen" if gemerkt else "Merken", "m_merken", AKTIV if gemerkt else FLAECHE, 20)
            m.taste(322, 240, 472, 312, "Sender", "m_radio", FLAECHE, 22)
        return m.bild, m.tasten


def uhrzeit():
    # Leer, solange der Pi die Zeit noch nicht aus dem Internet hat
    return datetime.now(ORTSZEIT).strftime("%H:%M") if os.path.exists("/run/systemd/timesync/synchronized") else ""


symbole = {}


def symbol_maske(name, groesse):
    # Zeichnet auf 100 x 100 Feldern, vierfach vergroessert, damit die Raender glatt werden
    if (name, groesse) not in symbole:
        f = groesse * 4 / 100
        bild = Image.new("L", (groesse * 4,) * 2, 0)
        d = ImageDraw.Draw(bild)

        def p(*w):
            return tuple(x * f for x in w)

        def strich(*w, breite=8):
            d.line(p(*w), fill=255, width=int(breite * f), joint="curve")

        def kreis(x, y, r, breite=0, fuellung=255):
            d.ellipse(p(x - r, y - r, x + r, y + r), fill=None if breite else fuellung, outline=fuellung, width=int(breite * f) or 1)
        if name == "note":
            kreis(28, 76, 14)
            kreis(72, 68, 14)
            strich(38, 76, 38, 22)
            strich(82, 68, 82, 14)
            d.polygon(p(34, 20, 86, 10, 86, 26, 34, 36), fill=255)
        elif name == "radio":
            d.rounded_rectangle(p(8, 36, 92, 86), 9 * f, outline=255, width=int(7 * f))
            strich(24, 36, 76, 12, breite=6)
            kreis(32, 61, 11, 6)
            kreis(68, 61, 11, 6)
        elif name == "frage":
            kreis(50, 50, 42, 7)
            d.text(p(50, 51), "?", font=ImageFont.truetype(SCHRIFT % "-Bold", int(58 * f)), fill=255, anchor="mm")
        elif name == "kassette":
            d.rounded_rectangle(p(4, 18, 96, 84), 9 * f, outline=255, width=int(7 * f))
            d.rounded_rectangle(p(20, 34, 80, 62), 13 * f, outline=255, width=int(5 * f))
            kreis(35, 48, 7)
            kreis(65, 48, 7)
            d.polygon(p(26, 84, 32, 70, 68, 70, 74, 84), fill=255)
        elif name == "mikro":
            d.rounded_rectangle(p(35, 4, 65, 58), 15 * f, fill=255)
            d.arc(p(20, 20, 80, 74), 0, 180, fill=255, width=int(7 * f))
            strich(50, 72, 50, 92, breite=7)
            strich(30, 93, 70, 93, breite=7)
        elif name == "zahnrad":
            for i in range(8):
                w = math.pi * i / 4
                strich(50 + 28 * math.cos(w), 50 + 28 * math.sin(w), 50 + 46 * math.cos(w), 50 + 46 * math.sin(w), breite=16)
            kreis(50, 50, 34)
            kreis(50, 50, 14, fuellung=0)
        elif name == "aus":
            d.arc(p(12, 16, 88, 92), -55, 235, fill=255, width=int(9 * f))
            strich(50, 6, 50, 50, breite=9)
        elif name == "wlan":
            kreis(50, 82, 8)
            for r in (26, 46, 66):
                d.arc(p(50 - r, 82 - r, 50 + r, 82 + r), 225, 315, fill=255, width=int(9 * f))
        symbole[name, groesse] = bild.resize((groesse,) * 2, Image.LANCZOS)
    return symbole[name, groesse]


class Maler:
    def __init__(self, bild=None):
        self.bild = bild or grundbild()
        self.d = ImageDraw.Draw(self.bild)
        self.tasten = []

    def text(self, x, y, text, groesse, fett=True, breite=464):
        if text:
            while groesse > 12 and schrift(groesse, fett).getlength(text) > breite:
                groesse -= 1
            self.d.text((x, y), umbruch(text, schrift(groesse, fett), breite, 1)[0], font=schrift(groesse, fett), fill=TINTE, anchor="mm")

    def symbol(self, name, x, y, groesse):
        self.bild.paste(TINTE, (int(x - groesse / 2), int(y - groesse / 2)), symbol_maske(name, groesse))

    def taste(self, x1, y1, x2, y2, text, befehl, farbe=None, groesse=20):
        kasten(self.d, x1, y1, x2, y2, farbe or AKTIV)
        self.d.text(((x1 + x2) / 2, (y1 + y2) / 2), text, font=schrift(groesse), anchor="mm", fill=TINTE)
        self.tasten.append((x1, y1, x2, y2, befehl))


def finde_taste(x, y, tasten):
    # Die naechstgelegene Taste, hoechstens 6 Punkte daneben
    def abstand(t):
        return max(t[0] - x, x - t[2], t[1] - y, y - t[3], 0)
    naechste = min(tasten, key=abstand, default=None)
    return naechste[4] if naechste and abstand(naechste) <= 6 else None


# ---------------- Verbindung zum Quiz ----------------
def hole_zustand():
    try:
        with urllib.request.urlopen(QUIZ + "/zustand", timeout=3) as r:
            return json.load(r)
    except (OSError, ValueError):
        return None


def sende_befehl(befehl):
    try:
        urllib.request.urlopen(urllib.request.Request(
            QUIZ + "/befehl/" + urllib.parse.quote(befehl), data=b"", method="POST"), timeout=3).close()
    except OSError as fehler:
        print("Befehl", befehl, "->", fehler, flush=True)


def folge(musik, zug, k, zeige, bremst=False):
    # Scrollt mit dem Finger mit. Liefert die getippte Stelle, wenn er sich nicht bewegt hat
    def stelle(punkt):
        return np.array([punkt[1], punkt[2], 1.0]) @ k
    (x0, y0), start, ende = stelle(zug.punkte[0]), musik.rolle, time.monotonic() + 30
    lang = musik.hoehe() > SICHT
    griff = gezogen = lang and x0 >= 443 and y0 >= OBEN
    while musik.zeilen():
        unten = zug.unten and time.monotonic() < ende
        y = stelle(zug.punkte[-1])[1]
        gezogen = gezogen or abs(y - y0) > 12
        ziel = (y - OBEN) / SICHT * musik.hoehe() - SICHT / 2 if griff else start + y0 - y
        if gezogen and (not unten or abs(ziel - musik.rolle) > 2) and musik.rolle_auf(ziel):     # Zittern uebergehen
            zeige()
        elif unten:
            time.sleep(0.02)
        if not unten:
            break
    if not gezogen:
        return None if bremst else (x0, y0)
    # Mit Schwung losgelassen: noch ein Stueck weiterlaufen
    letzter = zug.punkte[-1]
    davor = next(p for p in zug.punkte if letzter[0] - p[0] <= 0.15)
    dauer = letzter[0] - davor[0]
    tempo = 0 if griff or dauer < 0.03 else (stelle(davor)[1] - stelle(letzter)[1]) / dauer
    ort, uhr = float(musik.rolle), time.monotonic()
    while abs(tempo) > 80 and musik.zeilen():
        if not beruehrt.empty():            # neuer Finger haelt die Liste an
            neu = beruehrt.get()
            return folge(musik, neu, k, zeige, True) if isinstance(neu, Zug) else None
        time.sleep(0.02)
        jetzt = time.monotonic()
        ort, tempo, uhr = ort + tempo * (jetzt - uhr), tempo * math.exp(-3.5 * (jetzt - uhr)), jetzt
        if not musik.rolle_auf(ort) and abs(ort - musik.rolle) > 1:
            break                           # Anfang oder Ende erreicht
        zeige()
    return None


def main():
    name = finde("/sys/class/graphics/fb*/name", "ili9486")
    if not name:
        sys.exit("Display nicht gefunden")
    geraet = "/dev/" + name.split("/")[-2]
    touch = finde("/sys/class/input/event*/device/name", "ads7846")
    k = None
    if touch:
        strom = open("/dev/input/" + touch.split("/")[-3], "rb", buffering=0)
        threading.Thread(target=lies_touch, args=(strom,), daemon=True).start()
        try:
            with open(KALIBRIERUNG) as f:
                k = np.array(json.load(f), float)
        except (OSError, ValueError):
            k = richte_ein(geraet)
    else:
        print("Touch nicht gefunden", flush=True)
    print("Anzeige bereit:", geraet, flush=True)

    vorher, tasten = "nichts gezeichnet", []
    geweckt = frage_aus = lesen = False
    alte_ansicht = None
    musik = Musik()
    feier = Feierabend(musik)
    einst = Einstellungen(feier)
    while True:
        sekunden = feier.sekunden()
        if sekunden is not None:
            z = "Feierabend %d" % sekunden
        else:
            z = "Einstellungen %d" % einst.stand if einst.seite else hole_zustand()
            if z and not einst.seite:
                musik.merke(z)
        if musik.standby.pruefe(musik, einst, sekunden is None and bool(z)):
            frage_aus = lesen = False
            continue
        ohne_netz = sekunden is None and not einst.seite and not hat_netz()
        if z and sekunden is None and not einst.seite and not geweckt:       # Vorrat schon einmal fuellen lassen
            geweckt = True
            try:
                urllib.request.urlopen(QUIZ + "/", timeout=3).close()
            except OSError:
                pass
        eigene = sekunden is None and not einst.seite and not frage_aus and musik.zustaendig(z)
        jetzt = musik.schluessel(z) if eigene else z
        if (jetzt, ohne_netz) != vorher:
            if sekunden is not None:
                bild, tasten = feier.zeichne(sekunden)
            elif eigene:
                bild, tasten = musik.zeichne(z, ohne_netz)
            else:
                bild, tasten = einst.zeichne() if einst.seite else zeichne(z, frage_aus, lesen, ohne_netz)
            sende_bild(bild, geraet)
            vorher = jetzt, ohne_netz
            ansicht = sekunden is not None, einst.seite, musik.ansicht(), frage_aus, lesen, z.get("phase") if isinstance(z, dict) else ""
            if ansicht != alte_ansicht:
                # Wer zweimal getippt hat, trifft sonst schon eine Taste der neuen Seite
                alte_ansicht = ansicht
                while not beruehrt.empty():
                    beruehrt.get()
        if eigene and musik.zeilen():
            scrollt.set()
        else:
            scrollt.clear()
        if sekunden == 0:
            feier.schalte_aus()
            continue
        if eigene and musik.aquarium():
            livebild.ende()
            becken.wechsle(musik.standby, musik.dunkel())
            roh = becken.lauf(geraet, musik.dunkel())
        elif eigene and musik.schaut():
            becken.ende(musik.standby)
            roh = livebild.lauf(geraet, musik.schaut)
        else:
            becken.ende(musik.standby)
            livebild.ende()
            try:
                roh = beruehrt.get(timeout=0.4)
            except queue.Empty:
                roh = None
        if roh is None:
            continue
        musik.standby.wach = time.monotonic()
        if isinstance(roh, Zug):
            musik.getippt = time.monotonic()
            schnell = None
            try:
                schnell = Schnellbild(geraet)
            except (OSError, ValueError) as fehler:
                print("Schnelles Scrollen geht nicht:", fehler, flush=True)
            stelle = folge(musik, roh, k, (lambda: schnell.zeige(musik.schnell())) if schnell else
                           lambda: sende_bild(musik.zeichne(z, ohne_netz)[0], geraet))
            if schnell:
                schnell.schliesse()
            if stelle is None:
                vorher = "neu zeichnen"
                continue
            x, y = stelle
        else:
            x, y = np.array([roh[0], roh[1], 1.0]) @ k
        befehl = finde_taste(x, y, tasten)
        if not befehl:
            continue
        if befehl == "f_bleiben":
            feier.bleibe_an()
            frage_aus = lesen = False
            continue
        if befehl == "f_aus":
            feier.aus_um = time.monotonic()
            continue
        if befehl.startswith("e_"):
            einst.taste(befehl)     # nicht mitschreiben, es kann ein Passwort sein
            frage_aus = lesen = False
            vorher = "neu zeichnen"
            continue
        if befehl.startswith("m_"):
            musik.taste(befehl)
            frage_aus = lesen = False
            vorher = "neu zeichnen"
            continue
        print("Taste:", befehl, flush=True)
        frage_aus, lesen = befehl == "frage_aus", befehl == "lesen"
        if befehl in ("frage_aus", "lesen", "zurueck"):
            vorher = "neu zeichnen"
            continue
        sende_befehl(befehl)
        time.sleep(0.15)


if __name__ == "__main__":
    main()
