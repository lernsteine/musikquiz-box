"""Prueft Liederliste und Quizkarten: Jeder gedruckte Code muss lesbar sein und zum richtigen Lied fuehren.

Aufruf: python3 tests/test_karten.py   (braucht qrcode, pillow, pyzbar)
"""
import os
import subprocess
import sys
import tempfile
import wave

from pyzbar.pyzbar import ZBarSymbol, decode

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "karten"))
import karten_drucken as k
import lieder


def ton(pfad):
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    with wave.open(pfad, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(bytes(16000))


def lies(blatt):
    # Wie der Scanner in mehreren Groessen suchen
    grau = blatt.convert("L")
    return {c.data.decode() for n in (2, 3, 4) for c in decode(grau.reduce(n), symbols=[ZBarSymbol.QRCODE])}


def drucke(ordner, *werte):
    return subprocess.run([sys.executable, k.__file__, "--musik", ordner, "-o", os.path.join(ordner, "k.pdf"), *werte],
                          capture_output=True, text=True)


with tempfile.TemporaryDirectory() as o:
    assert drucke(o).returncode, "leerer Ordner muss gemeldet werden"
    ton(o + "/Die Band - Erstes Lied.wav")
    ton(o + "/Sampler/02 Ännchen - Größe zählt.wav")
    lauf = drucke(o)
    assert "2 neue Lieder" in lauf.stdout and "es fehlt jahr" in lauf.stdout, lauf
    liste = lieder.lies_liste(o)
    assert [(z["nr"], z["interpret"], z["titel"]) for z in liste] == [
        ("1", "Die Band", "Erstes Lied"), ("2", "Ännchen", "Größe zählt")], liste
    # Wie in Excel ausfuellen und als ANSI speichern
    text = "nr;titel;interpret;jahr;datei\r\n" + "".join(
        "%s;%s;%s;%d;%s\r\n" % (z["nr"], z["titel"], z["interpret"], 1980 + i, z["datei"].replace("/", "\\")) for i, z in enumerate(liste))
    with open(o + "/lieder.csv", "wb") as f:
        f.write(text.encode("cp1252"))
    ton(o + "/AAA - Spaeter dazu.wav")
    lauf = drucke(o)
    assert "1 neue Lieder" in lauf.stdout and "2 Karten" in lauf.stdout, lauf
    assert [z["nr"] for z in lieder.lies_liste(o)] == ["1", "2", "3"], "alte Nummern muessen bleiben"
    assert lieder.finde("2", o)["titel"] == "Größe zählt" and lieder.finde("2", o)["jahr"] == "1981"
    assert lieder.finde("02", o) and not lieder.finde("9", o) and not lieder.finde("x", o)
    assert "2 Karten" not in drucke(o, "--ab", "2").stdout
    # Nichts ausserhalb des Musikordners abspielen
    assert lieder.pfad_von("../../../etc/passwd", o) is None and lieder.pfad_von("/etc/passwd", o) is None
    gelesen = lies(k.bogen([k.qr_seite("alpha:lied:%d" % n) for n in range(1, 13)]))
    assert gelesen == {"alpha:lied:%d" % n for n in range(1, 13)}, gelesen

assert lies(k.bogen([k.qr_seite(*b) for b in k.BEFEHLE])) == {b[0] for b in k.BEFEHLE}
print("OK: Liederliste, 12 Liedkarten und %d Befehlskarten" % len(k.BEFEHLE))
