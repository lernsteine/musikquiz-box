"""Spielt Quizkarten mit dem echten Quiz-Programm und mpv durch, ohne Ton. Dauert etwa 20 Sekunden.

Aufruf: python3 tests/test_quiz.py   (braucht mpv)
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
import wave

HIER = os.path.dirname(os.path.abspath(__file__))
PORT = 18117
offen = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def zustand():
    return json.load(offen.open("http://127.0.0.1:%d/zustand" % PORT, timeout=3))


def befehl(text, phase, **werte):
    # Schickt den Befehl und wartet, bis der Zustand passt
    offen.open(urllib.request.Request("http://127.0.0.1:%d/befehl/%s" % (PORT, text), data=b""), timeout=3)
    ende = time.monotonic() + 15
    while time.monotonic() < ende:
        z = zustand()
        if z["phase"] == phase and all(z[k] == w for k, w in werte.items()):
            print("OK   ", text, "->", phase)
            return z
        time.sleep(0.1)
    raise AssertionError("%s: erwartet %s %s, ist %s" % (text, phase, werte, zustand()))


def ton(pfad, sekunden):
    with wave.open(pfad, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(bytes(16000 * sekunden))


with tempfile.TemporaryDirectory() as o:
    ton(o + "/a.wav", 60)
    ton(o + "/kurz.wav", 2)
    with open(o + "/kaputt.mp3", "w") as f:
        f.write("das ist keine Musik")
    with open(o + "/lieder.csv", "w", encoding="utf-8") as f:
        f.write("nr;titel;interpret;jahr;datei\n1;Erstes Lied;Die Band;1980;a.wav\n2;Kurzes;Andere;1999;kurz.wav\n"
                "3;Kaputt;Niemand;2000;kaputt.mp3\n4;Weg;Niemand;2001;weg.mp3\n")
    prozess = subprocess.Popen([sys.executable, "-u", os.path.join(HIER, "..", "box", "quiz.py")], env={
        **os.environ, "ALPHA_PORT": str(PORT), "ALPHA_AUSGABE": "--ao=null", "MUSIKQUIZ_ORDNER": o},
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                zustand()
                break
            except OSError:
                time.sleep(0.1)
        z = befehl("lied:1", "spielt", laeuft=True, sender="Karte 1")
        assert z["loesung"] is None and "Erstes" not in json.dumps(z), "Loesung verraten"
        befehl("pause", "gestoppt", laeuft=False)
        befehl("pause", "spielt", laeuft=True)
        z = befehl("aufloesung", "aufgeloest", laeuft=False)
        assert (z["loesung"]["titel"], z["loesung"]["interpret"], z["loesung"]["jahr"]) == ("Erstes Lied", "Die Band", "1980"), z
        befehl("pause", "aufgeloest", laeuft=True)
        befehl("weiter", "karte", laeuft=False, loesung=None, hinweis="")
        befehl("lied:2", "spielt", sender="Karte 2")
        time.sleep(5)
        assert zustand()["phase"] == "gestoppt", "am Ende des Liedes anhalten"
        befehl("pause", "spielt", laeuft=True)
        befehl("lied:1", "spielt", sender="Karte 1")
        befehl("lied:4", "karte", hinweis="Zu Karte 4 fehlt das Lied")
        befehl("lied:3", "karte", hinweis="Karte 3 lässt sich nicht abspielen")
        befehl("lied:1", "spielt", sender="Karte 1", hinweis="")
        befehl("stopp", "bereit", laeuft=False)
    finally:
        prozess.send_signal(2)
        prozess.wait(10)
print("OK: Quizkarten mit mpv")
