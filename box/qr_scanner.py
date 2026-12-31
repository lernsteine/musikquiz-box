# Musikquiz-Box - liest QR-Codes mit der Kamera und startet die Musik
import fcntl
import glob
import os
import re
import struct
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
import requests
from gpiozero import Button, OutputDevice, RotaryEncoder
from picamera2 import Picamera2
from pyzbar.pyzbar import ZBarSymbol, decode

try:
    from foto import Foto
except Exception as fehler:         # ohne Fotos geht alles andere weiter
    print("Fotos nicht moeglich ->", repr(fehler), flush=True)
    Foto = None

# ---------------- Einstellungen ----------------
API = "http://127.0.0.1:3678"
QUIZ = "http://127.0.0.1:8080/befehl/"  # Radio-Quiz
REGLER_AKTIV = False    # auf True stellen, wenn der Drehregler dran ist
SCHRITT = 5             # Lautstaerke pro Raststufe
BREITE, HOEHE = 2592, 1944  # Volle Kameraaufloesung (fuer den Zoom)
SCAN_PAUSE = 0.3        # Mindestpause zwischen zwei Scans (Sekunden)
PAUSE_SPERRE = 5.0      # So lange muss ein Befehls-Code weg sein, bevor er wieder gilt
AUS_HALTEN = 2.0        # So lange muss der Aus-Code gezeigt werden
CODE_WEG = 3.0          # So lange muss ein Code weg sein, bevor
                        # derselbe Song erneut gestartet wird
USB_BREITE, USB_HOEHE = 1280, 720   # Wunschgroesse der USB-Kamera
# Ohne MJPG teilen sich Kamera und Soundkarte den USB-Anschluss. Kommen bei
# Musik keine ganzen Bilder an, wird die naechste, sparsamere Stufe versucht.
USB_STUFEN = [(640, 480, 15), (640, 480, 10), (640, 480, 5), (352, 288, 10), (320, 240, 10)]
USB_PAUSE = 0.03        # Kurze Pause zwischen zwei USB-Bildern (Sekunden)
KAMERATEST = "/dev/shm/alpha-kameratest"    # Solange frisch: Messwerte ausgeben
# -----------------------------------------------

os.nice(10)             # Musik hat Vorrang vor diesem Programm
cv2.setNumThreads(1)

ORDNER = os.path.dirname(os.path.abspath(__file__))
ende = threading.Event()
knopf_gedrueckt = threading.Event()


def spiele_ton(datei):
    # Laeuft nebenher, damit der Song nicht warten muss
    pfad = os.path.join(ORDNER, datei)
    try:
        subprocess.Popen(["timeout", "5", "aplay", "-q", "-D", "alpha", pfad])
    except OSError as fehler:
        print("Ton nicht moeglich ->", fehler, flush=True)


def melde_bereit():
    # Wartet, bis die Musik spielen kann
    while not ende.is_set():
        try:
            if requests.get(QUIZ.replace("/befehl/", "/zustand"), timeout=3).status_code == 200:
                print("Musik ist bereit.", flush=True)
                spiele_ton("ton_bereit.wav")
                return
        except requests.RequestException:
            pass
        ende.wait(2)


def sende(http, pfad, daten=None, timeout=3):
    try:
        antwort = http.post(API + pfad, json=daten, timeout=timeout)
        antwort.raise_for_status()
        return True
    except requests.RequestException as fehler:
        print("Fehler bei", pfad, "->", fehler, flush=True)
        return False


def quiz(http, befehl):
    # True, wenn das Radio-Quiz den Befehl angenommen hat
    try:
        return http.post(QUIZ + befehl, timeout=2).status_code == 200
    except requests.RequestException:
        return False


def lies_lautstaerke(http):
    try:
        antwort = http.get(API + "/player/volume", timeout=3)
        antwort.raise_for_status()
        return int(antwort.json()["value"])
    except (requests.RequestException, KeyError, ValueError, TypeError) as fehler:
        print("Lautstaerke nicht lesbar ->", fehler, flush=True)
        return None


def song_uri(text):
    text = text.strip()
    # Songs, Playlists und Alben von Spotify
    treffer = re.match(
        r"(?:https?://open\.spotify\.com/(?:intl-[a-z-]+/)?|spotify:)"
        r"(track|playlist|album)[/:]([A-Za-z0-9]{22})(?![A-Za-z0-9])",
        text,
    )
    return "spotify:%s:%s" % treffer.groups() if treffer else None


def suche(bild):
    for code in decode(bild, symbols=[ZBarSymbol.QRCODE]):
        if code.data:
            return code.data.decode("utf-8", "replace")
    return ""


def such_klein(bild):
    # Ganzes Bild verkleinert: gut bei Unschaerfe und wenig Licht
    klein = cv2.resize(bild, (640, 480), interpolation=cv2.INTER_AREA)
    return suche(klein) or suche(cv2.bitwise_not(klein))


def such_gross(bild, runde):
    # Abwechselnd Zoom auf die Bildmitte und ganzes Bild,
    # jeweils auch umgekehrt fuer helle Codes auf Schwarz
    h, b = bild.shape
    if runde % 2 == 0:
        teil = bild[h // 4:h * 3 // 4, b // 4:b * 3 // 4]
    else:
        teil = cv2.resize(bild, (1296, 972), interpolation=cv2.INTER_AREA)
    return suche(cv2.bitwise_not(teil) if runde % 4 < 2 else teil)


def lies_code(helfer, bild, runde):
    nebenher = helfer.submit(such_gross, bild, runde)
    text = such_klein(bild)
    return text or nebenher.result()


class PiKamera:
    # Kamera am Flachbandkabel. Ein loses Kabel darf den Scanner nicht anhalten.
    def __init__(self, kamera):
        self.kamera = kamera
        self.holer = ThreadPoolExecutor(max_workers=1)
        self.auftrag = None
        self.gestoert = False

    def bild(self):
        if self.auftrag is None:
            self.auftrag = self.holer.submit(self.kamera.capture_array, "main")
        try:
            # Nach einer Stoerung nur noch kurz nachsehen
            roh = self.auftrag.result(timeout=0.1 if self.gestoert else 2)
        except Exception as fehler:
            if self.auftrag.done():
                self.auftrag = None
            if not self.gestoert:
                print("Pi-Kamera liefert kein Bild ->", repr(fehler), flush=True)
            self.gestoert = True
            return None
        self.auftrag = None
        if self.gestoert:
            print("Pi-Kamera liefert wieder Bilder.", flush=True)
        self.gestoert = False
        # YUV420: die ersten Zeilen sind direkt das Graustufenbild
        return roh[:HOEHE, :BREITE].copy()


def finde_usb_kamera():
    # (Geraet, Name) der ersten USB-Kamera, sonst None
    for pfad in sorted(glob.glob("/sys/class/video4linux/video*")):
        try:
            with open(pfad + "/index") as f:
                erster = f.read().strip() == "0"
            with open(pfad + "/name") as f:
                name = f.read().strip()
        except OSError:
            continue
        if erster and "/usb" in os.path.realpath(pfad):
            return "/dev/" + os.path.basename(pfad), name
    return None


class Bildpruefer:
    # Fehlt ein Teil der Daten, steht unten im Bild noch der Rest eines alten
    # Bildes. Echte Bilder rauschen und sind nie Punkt fuer Punkt gleich.
    def __init__(self):
        self.alte = []

    def ist_ganz(self, bild):
        rand = bild[-bild.shape[0] // 8:].copy()
        kleinster, groesster = int(rand.min()), int(rand.max())
        if kleinster == groesster:
            return kleinster > 250      # ueberbelichtet ja, leerer Speicher nein
        ganz = not any(np.array_equal(rand, alt) for alt in self.alte)
        if ganz:
            self.alte = (self.alte + [rand])[-6:]
        return ganz


def begrenze_belichtung(geraet):
    # Die Kamera soll bei wenig Licht nicht laenger belichten, sonst
    # verwischt der Code. Nicht jede Kamera kennt diese Einstellung.
    try:
        with open(geraet, "rb+", buffering=0) as f:
            # VIDIOC_S_CTRL, V4L2_CID_EXPOSURE_AUTO_PRIORITY = 0
            fcntl.ioctl(f, 0xC008561C, struct.pack("Ii", 0x009A0903, 0))
        return True
    except OSError:
        return False


class UsbKamera(threading.Thread):
    # Darf jederzeit ein- und ausgesteckt werden
    def __init__(self):
        super().__init__(daemon=True)
        self.sperre = threading.Lock()
        self.funde = {}         # gelesene Codes seit dem Abholen
        self.stufe = 0
        self.guete = {}         # Stufe -> Anteil ganzer Bilder
        self.fest_bis = 0.0     # bis dahin bei der besten Stufe bleiben
        self.komprimiert = False
        self.bild = None        # letztes ganzes Bild, fuer Fotos
        self.nur_bild = False   # True: gerade wird eine Huelle gezeigt, keine Codes suchen

    def texte(self):
        with self.sperre:
            funde, self.funde = self.funde, {}
        return list(funde)

    def oeffne(self, geraet):
        quelle = cv2.VideoCapture(geraet, cv2.CAP_V4L2)
        quelle.set(cv2.CAP_PROP_BUFFERSIZE, 2)      # keine alten Bilder stauen
        mjpg = cv2.VideoWriter_fourcc(*"MJPG")
        quelle.set(cv2.CAP_PROP_FOURCC, mjpg)
        gross = int(quelle.get(cv2.CAP_PROP_FOURCC)) == mjpg
        breite, hoehe, takt = (USB_BREITE, USB_HOEHE, 30) if gross else USB_STUFEN[self.stufe]
        quelle.set(cv2.CAP_PROP_FRAME_WIDTH, breite)
        quelle.set(cv2.CAP_PROP_FRAME_HEIGHT, hoehe)
        quelle.set(cv2.CAP_PROP_FPS, takt)
        self.komprimiert = gross
        kurz = begrenze_belichtung(geraet)
        print("USB-Kamera: %s, %d Bilder/s, Belichtung %s" % (
            "MJPG" if gross else "unkomprimiert", takt,
            "begrenzt" if kurz else "nicht einstellbar"), flush=True)
        return quelle

    def naechste_stufe(self, anteil):
        # True, wenn die Kamera mit einer anderen Stufe neu starten soll
        jetzt = time.monotonic()
        if jetzt < self.fest_bis:
            return False
        if self.fest_bis:       # lange genug gewartet: alles neu probieren
            self.fest_bis, self.guete = 0.0, {}
        self.guete[self.stufe] = anteil
        offen = [n for n in range(len(USB_STUFEN)) if n not in self.guete]
        if offen:
            neu = offen[0]
        else:
            neu = max(self.guete, key=self.guete.get)
            self.fest_bis = jetzt + 120
        wechsel, self.stufe = neu != self.stufe, neu
        print("USB-Kamera: nur %d %% ganze Bilder, weiter mit %d x %d, %d Bilder/s" % (
            (anteil * 100,) + USB_STUFEN[neu]), flush=True)
        return wechsel

    def run(self):
        gemeldet = None
        while not ende.is_set():
            gefunden = finde_usb_kamera()
            if gefunden is None:
                gemeldet = None
                ende.wait(3)
                continue
            quelle = None
            try:
                quelle = self.oeffne(gefunden[0])
                if self.lies(quelle, gefunden[1]):
                    continue    # gleich mit der neuen Stufe weiter
                meldung = "USB-Kamera getrennt oder ohne Bild: " + gefunden[1]
            except Exception as fehler:
                meldung = "USB-Kamera gestoert -> " + repr(fehler)
            finally:
                self.texte()    # alte Funde verwerfen
                self.bild = None
                if quelle is not None:
                    quelle.release()
            if meldung != gemeldet:
                print(meldung, flush=True)
                gemeldet = meldung
            ende.wait(5)

    def lies(self, quelle, name):
        erstes = True
        messbeginn = time.monotonic()
        bilder = ganze = kaputt = runde = testbild = 0
        gelesen = set()
        pruefer = Bildpruefer()
        # Jedes Bild einzeln pruefen: Ein ruhiger Moment genuegt
        while not ende.is_set() and quelle.grab():
            ok, bild = quelle.retrieve()
            if not ok:
                kaputt += 1     # einzelne kaputte Bilder ueberspringen
                if kaputt > 30:
                    return False
                continue
            kaputt = 0
            bilder += 1
            if bild.ndim == 3:
                bild = cv2.cvtColor(bild, cv2.COLOR_BGR2GRAY)
            if erstes:
                print("USB-Kamera bereit: %s, %d x %d" % (name, bild.shape[1], bild.shape[0]), flush=True)
                erstes = False
            if self.komprimiert or pruefer.ist_ganz(bild):
                runde += 1
                ganze += 1
                self.bild = bild
                codes = [] if self.nur_bild else lies_usb_codes(bild, runde)
            else:
                codes = []      # im alten Rest koennte noch die letzte Karte stehen
            gelesen.update(codes)
            with self.sperre:
                self.funde.update(dict.fromkeys(codes))
            jetzt = time.monotonic()
            if jetzt - messbeginn >= 3:
                if kameratest():
                    print("Kamera: %.1f Bilder/s, davon ganz %d %%, gelesen: %s" % (
                        bilder / (jetzt - messbeginn), 100 * ganze / bilder,
                        ", ".join(kurzname(c) for c in sorted(gelesen)) or "-"), flush=True)
                    cv2.imwrite("%s-%02d.png" % (KAMERATEST, testbild % 20), bild)
                    testbild += 1
                if ganze < bilder / 2 and self.naechste_stufe(ganze / bilder):
                    return True
                messbeginn, bilder, ganze = jetzt, 0, 0
                gelesen.clear()
            ende.wait(USB_PAUSE)
        return False


def kurzname(code):
    # Ein WLAN-Code enthaelt das Passwort und darf nicht ins Protokoll
    return "WLAN-Code" if code.strip().upper().startswith("WIFI:") else "..." + code.strip()[-12:]


def kameratest():
    try:
        return time.time() - os.path.getmtime(KAMERATEST) < 90
    except OSError:
        return False


def lies_usb_codes(bild, runde):
    # Alle Codes im Bild. Einmal unveraendert, dazu reihum eine Fassung,
    # die bei Schatten, Unschaerfe oder hellen Codes auf Schwarz hilft.
    art = runde % 4
    if art == 0:
        anders = cv2.resize(bild, None, fx=0.75, fy=0.75, interpolation=cv2.INTER_AREA)
    elif art == 2:
        anders = cv2.adaptiveThreshold(
            bild, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 5)
    else:
        anders = cv2.bitwise_not(bild)      # helle Codes auf Schwarz
    codes = {}
    for fassung in (bild, anders):
        for code in decode(fassung, symbols=[ZBarSymbol.QRCODE]):
            if code.data:
                codes[code.data.decode("utf-8", "replace")] = None
    return list(codes)


def waehle(texte, neue):
    # Beide Kameras koennen verschiedene Codes sehen: Aus zuerst, dann neue
    for text in texte:
        if text.strip() == "alpha:aus":
            return text
    for text in texte:
        if text in neue:
            return text
    return texte[0] if texte else ""


def ausschalten(http):
    print("Pi wird ausgeschaltet ...", flush=True)
    sende(http, "/player/pause")
    spiele_ton("ton_aus.wav")
    time.sleep(2)
    ergebnis = subprocess.run(["sudo", "-n", "/usr/bin/systemctl", "poweroff"])
    if ergebnis.returncode != 0:
        print("Ausschalten nicht erlaubt - Regel fehlt.", flush=True)


def merke_wlan(text):
    # Nur annehmen, wenn am Display gerade die WLAN-Seite offen ist
    try:
        offen = time.time() - os.path.getmtime("/dev/shm/alpha-wlan-modus") < 5
    except OSError:
        offen = False
    if offen:
        ziel = "/dev/shm/alpha-wlan-code"
        with open(os.open(ziel + ".neu", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            f.write(text.strip())
        os.replace(ziel + ".neu", ziel)
        spiele_ton("ton_erkannt.wav")
    print("WLAN-Code", "erkannt" if offen else "ignoriert, die WLAN-Seite ist nicht offen", flush=True)
    return offen


def scanner(pi_kamera, usb_kamera):
    http = requests.Session()
    runde = 0
    helfer = ThreadPoolExecutor(max_workers=1)
    letzter_code = None
    zuletzt_gesehen = 0.0
    befehl_gesehen = {}
    gesehen = {}            # Code -> wann zuletzt vor einer der Kameras
    aus_seit = aus_gesehen = -1000.0
    foto = Foto() if Foto else None

    while not ende.is_set():
        start = time.monotonic()
        texte = []
        try:
            usb_kamera.nur_bild = bool(foto) and foto.wartet()
            bild = pi_kamera.bild() if pi_kamera else None
            if usb_kamera.nur_bild:
                # Das Display zeigt das Kamerabild: keine Codes suchen, dann laeuft es fluessiger.
                # Eine Karte, die noch vor der Kamera liegt, gilt danach nicht als neu
                foto.sieh(bild if bild is not None else usb_kamera.bild)
                zuletzt_gesehen = time.monotonic()
                gesehen = dict.fromkeys(gesehen, zuletzt_gesehen)
                ende.wait(0.02)
                continue
            if bild is not None:
                texte.append(lies_code(helfer, bild, runde))
                runde += 1
            texte.extend(usb_kamera.texte())
            if foto:
                foto.sieh(None)
        except cv2.error:
            pass
        except Exception as fehler:
            print("Kamerafehler ->", fehler, flush=True)
            ende.wait(2)
            continue

        jetzt = time.monotonic()
        dauer = jetzt - start
        texte = [t for t in texte if t]
        neue = {t for t in texte if jetzt - gesehen.get(t, -1000.0) > CODE_WEG}
        gesehen = {t: z for t, z in gesehen.items() if jetzt - z <= CODE_WEG}
        gesehen.update(dict.fromkeys(texte, jetzt))
        text = waehle(texte, neue)

        if text.strip() == "alpha:aus":
            if jetzt - aus_gesehen > 3:
                aus_seit = jetzt
            aus_gesehen = jetzt
            if jetzt - aus_seit >= AUS_HALTEN:
                ausschalten(http)
                ende.wait(30)
        elif text.strip().upper().startswith("WIFI:"):
            # Enthaelt das Passwort, deshalb nie mitschreiben
            if text != letzter_code and merke_wlan(text):
                letzter_code = text
            zuletzt_gesehen = time.monotonic()
        elif text.strip().startswith("alpha:"):
            befehl = text.strip()[6:]
            if jetzt - befehl_gesehen.get(befehl, -1000.0) > PAUSE_SPERRE:
                spiele_ton("ton_erkannt.wav")
                if quiz(http, befehl):
                    print("Quiz:", befehl, flush=True)
                elif befehl == "pause" and sende(http, "/player/playpause"):
                    print("Pause / Weiter", flush=True)
            befehl_gesehen[befehl] = zuletzt_gesehen = time.monotonic()
        elif text:
            # Liegt vor jeder Kamera ein anderer Code, zaehlt nur der neue
            if text in neue:
                print("Erkannt (Scan %.2f s): %s" % (dauer, text), flush=True)
                uri = song_uri(text)
                if uri is None:
                    print("Code unbekannt.", flush=True)
                    letzter_code = text
                else:
                    spiele_ton("ton_erkannt.wav")
                    quiz(http, "stopp")     # Radio aus, falls es laeuft
                    if sende(http, "/player/play", {"uri": uri}, timeout=15):
                        print("Gestartet:", uri, flush=True)
                        letzter_code = text
                    else:
                        ende.wait(3)    # kurz warten, dann neu versuchen
                        gesehen.pop(text, None)
            # Startzeit des Songs nicht als "Code weg" zaehlen
            zuletzt_gesehen = time.monotonic()
            for t in texte:
                if t in gesehen:
                    gesehen[t] = zuletzt_gesehen
        elif letzter_code and jetzt - zuletzt_gesehen > CODE_WEG:
            letzter_code = None
            print("Bereit fuer den naechsten Code.", flush=True)

        ende.wait(SCAN_PAUSE)


print("Musikquiz-Box startet ...", flush=True)

regler = None
if REGLER_AKTIV:
    # Pins: CLK=29 (GPIO5), DT=31 (GPIO6), SW=33 (GPIO13),
    #       +=35 (GPIO19 als Versorgung), GND=39
    versorgung = OutputDevice(19, initial_value=True)
    time.sleep(0.1)
    regler = RotaryEncoder(5, 6, max_steps=0)
    knopf = Button(13, bounce_time=0.05)
    knopf.when_pressed = knopf_gedrueckt.set


def starte_pi_kamera():
    # USB-Kameras stehen in derselben Liste und werden hier uebergangen
    nummern = [k["Num"] for k in Picamera2.global_camera_info() if "/usb" not in k["Id"]]
    if not nummern:
        raise RuntimeError("keine Pi-Kamera gefunden")
    kamera = Picamera2(nummern[0])
    kamera.configure(
        kamera.create_video_configuration(
            main={"size": (BREITE, HOEHE), "format": "YUV420"},
            buffer_count=2,
            controls={"FrameRate": 10, "AeExposureMode": 1},  # 1 = kurz belichten
        )
    )
    kamera.start()
    return kamera


try:
    kamera = starte_pi_kamera()
except Exception as fehler:
    if finde_usb_kamera() is None:
        raise               # gar keine Kamera: der Dienst versucht es neu
    print("Pi-Kamera fehlt, nur USB-Kamera ->", fehler, flush=True)
    kamera = None
usb_kamera = UsbKamera()
usb_kamera.start()
time.sleep(2)

scan_thread = threading.Thread(
    target=scanner, args=(PiKamera(kamera) if kamera else None, usb_kamera), daemon=True
)
scan_thread.start()
threading.Thread(target=melde_bereit, daemon=True).start()

print("Bereit! Jetzt einen QR-Code zeigen.", flush=True)
print("Beenden mit STRG + C", flush=True)

http = requests.Session()
letzte_stellung = regler.steps if regler else 0

try:
    while True:
        stellung = regler.steps if regler else 0
        drehung = stellung - letzte_stellung
        letzte_stellung = stellung

        if drehung:
            alt = lies_lautstaerke(http)
            if alt is not None:
                neu = max(0, min(100, alt + drehung * SCHRITT))
                if sende(http, "/player/volume", {"volume": neu}):
                    print("Lautstaerke:", alt, "->", neu, flush=True)

        if knopf_gedrueckt.is_set():
            knopf_gedrueckt.clear()
            if sende(http, "/player/playpause"):
                print("Play / Pause", flush=True)

        time.sleep(0.15)

except KeyboardInterrupt:
    print("Programm wird beendet ...", flush=True)

finally:
    ende.set()
    scan_thread.join(timeout=5)
    usb_kamera.join(timeout=2)
    if kamera:
        kamera.stop()
    print("Beendet.", flush=True)
