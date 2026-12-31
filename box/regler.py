# Musikquiz-Box - Drehregler KY-040: drehen = Lautstaerke, druecken = Stopp / Weiter
import json
import threading
import time
import urllib.error
import urllib.request

from gpiozero import Button, OutputDevice, RotaryEncoder

# ---------------- Einstellungen ----------------
SCHRITT = 4             # Lautstaerke pro Raststufe
RICHTUNG = 1            # -1, falls Rechtsdrehen leiser macht
# Stifte: CLK=29 (GPIO5), DT=31 (GPIO6), SW=33 (GPIO13), +=35 (GPIO19), GND=39
CLK, DT, SW, PLUS = 5, 6, 13, 19
# -----------------------------------------------
QUIZ = "http://127.0.0.1:8080"
SPOTIFY = "http://127.0.0.1:3678"


def frage(url, daten=None):
    # daten=None liest, sonst wird gesendet. Liefert (Statuscode, Text), 0 = keine Verbindung
    anfrage = urllib.request.Request(url, data=daten, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(anfrage, timeout=3) as antwort:
            return antwort.status, antwort.read()
    except urllib.error.HTTPError as fehler:
        return fehler.code, b""
    except OSError:
        return 0, b""


def quiz_laeuft():
    code, text = frage(QUIZ + "/zustand")
    return code == 200 and json.loads(text)["phase"] in ("suche", "spielt", "gestoppt", "aufgeloest", "hoeren")


def drehe(stufen):
    schritt = stufen * SCHRITT
    if quiz_laeuft():
        frage("%s/befehl/%s:%d" % (QUIZ, "lauter" if schritt > 0 else "leiser", abs(schritt)), b"")
        print("Radio-Quiz %+d" % schritt, flush=True)
        return
    code, text = frage(SPOTIFY + "/player/volume")
    if code == 200:
        neu = max(0, min(100, int(json.loads(text)["value"]) + schritt))
        frage(SPOTIFY + "/player/volume", json.dumps({"volume": neu}).encode())
        print("Spotify auf %d" % neu, flush=True)


def druecke():
    # Das Quiz antwortet nur mit 200, wenn dort gerade ein Lied laeuft
    if frage(QUIZ + "/befehl/pause", b"")[0] != 200:
        frage(SPOTIFY + "/player/playpause", b"")
    print("Knopf gedrueckt", flush=True)


def main():
    gedrueckt = threading.Event()
    versorgung = OutputDevice(PLUS, initial_value=True)     # speist den Regler
    time.sleep(0.1)
    regler = RotaryEncoder(CLK, DT, max_steps=0)
    knopf = Button(SW, bounce_time=0.05)
    knopf.when_pressed = gedrueckt.set
    print("Drehregler bereit", flush=True)
    letzte = regler.steps
    while versorgung.value:
        time.sleep(0.1)
        try:
            stellung = regler.steps             # schnelles Drehen zusammenfassen
            if stellung != letzte:
                stufen, letzte = stellung - letzte, stellung
                drehe(stufen * RICHTUNG)
            if gedrueckt.is_set():
                gedrueckt.clear()
                druecke()
        except (ValueError, KeyError, TypeError) as fehler:
            print("Fehler:", fehler, flush=True)


if __name__ == "__main__":
    main()
