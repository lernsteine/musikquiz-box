#!/usr/bin/env python3
"""Macht aus eigenen Musikdateien druckfertige Quizkarten (A4, beidseitig).

    python3 karten_drucken.py              alle Karten
    python3 karten_drucken.py --ab 25      nur neue Karten ab Nummer 25
    python3 karten_drucken.py --befehle    Karten fuer Pause, Ausschalten, Radio-Quiz

Die Musik liegt im Ordner musik. Beim ersten Lauf entsteht dort lieder.csv mit
Titel, Interpret und Jahr zum Nachbessern. Danach noch einmal starten.
Braucht nur: pip install qrcode pillow mutagen
"""
import argparse
import os
import re
import sys

import qrcode
from PIL import Image, ImageDraw, ImageFont

try:
    import mutagen
except ImportError:         # ohne mutagen zaehlt nur der Dateiname
    mutagen = None

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "box"))
import lieder

DPI = 300
SPALTEN, ZEILEN = 3, 4
KARTE = 60              # Kantenlaenge in Millimetern
FARBEN = ["#f2b544", "#8fc7b8", "#f09a6a", "#a9d8ff", "#ffc7dc", "#c9e29a"]
BEFEHLE = [("alpha:pause", "Pause / Weiter", "kurz zeigen und weglegen"),
           ("alpha:aufloesung", "Auflösung", "zeigt Titel und Jahr"),
           ("alpha:weiter", "Nächstes Lied", "Radio-Quiz"),
           ("alpha:stopp", "Stopp", "Quiz beenden"),
           ("alpha:radio:gemischt", "Quiz: Gemischt", "startet das Radio-Quiz"),
           ("alpha:radio:8090", "Quiz: 80er/90er", "startet das Radio-Quiz"),
           ("alpha:radio:2000", "Quiz: ab 2000", "startet das Radio-Quiz"),
           ("alpha:radio:indie", "Quiz: Indie", "startet das Radio-Quiz"),
           ("alpha:aus", "Ausschalten", "3 Sekunden zeigen")]


def mm(wert):
    return round(wert * DPI / 25.4)


def schrift(groesse, fett=True):
    for name in ("/usr/share/fonts/truetype/dejavu/DejaVuSans%s.ttf" % ("-Bold" if fett else ""),
                 "arialbd.ttf" if fett else "arial.ttf", "Arial Bold.ttf" if fett else "Arial.ttf"):
        try:
            return ImageFont.truetype(name, mm(groesse))
        except OSError:
            pass
    return ImageFont.load_default(mm(groesse))


def umbruch(text, art, breite):
    zeilen = [""]
    for wort in text.split():
        probe = (zeilen[-1] + " " + wort).strip()
        if art.getlength(probe) <= breite or not zeilen[-1]:
            zeilen[-1] = probe
        else:
            zeilen.append(wort)
    return zeilen


def schreibe(d, text, y, groesse, fett=True, hoechstens=3):
    # Mittig, bei langen Texten kleiner, bis es passt
    breite = mm(KARTE - 8)
    while True:
        art = schrift(groesse, fett)
        zeilen = umbruch(text, art, breite)
        if groesse <= 2 or (len(zeilen) <= hoechstens and max(map(art.getlength, zeilen)) <= breite):
            break
        groesse -= 0.3
    hoch = mm(groesse * 1.25)
    oben = mm(y) - hoch * (len(zeilen) - 1) / 2
    for i, zeile in enumerate(zeilen):
        d.text((mm(KARTE) / 2, oben + i * hoch), zeile, font=art, fill="black", anchor="mm")


def leere_karte(farbe="white"):
    bild = Image.new("RGB", (mm(KARTE), mm(KARTE)), farbe)
    return bild, ImageDraw.Draw(bild)


def qr_seite(text, unterschrift="", klein=""):
    bild, d = leere_karte()
    q = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=2)
    q.add_data(text)
    q.make(fit=True)
    seite = mm(44 if unterschrift else 52)
    code = q.make_image().get_image().convert("RGB").resize((seite, seite), Image.NEAREST)
    bild.paste(code, ((mm(KARTE) - seite) // 2, mm(2) if unterschrift else (mm(KARTE) - seite) // 2))
    if unterschrift:
        schreibe(d, unterschrift, 49.5, 4.4, hoechstens=1)
        schreibe(d, klein, 55, 2.8, False, 1)
    return bild


def loesung(lied, nummer):
    bild, d = leere_karte(FARBEN[nummer % len(FARBEN)])
    schreibe(d, lied["interpret"], 12, 4.2, False, 2)
    schreibe(d, lied["jahr"], 30, 15, hoechstens=1)
    schreibe(d, lied["titel"], 46, 4.6, True, 2)
    d.text((mm(KARTE - 3), mm(KARTE - 2.5)), lied["nr"], font=schrift(2.4, False), fill="black", anchor="rs")
    return bild


def bogen(karten, gespiegelt=False):
    blatt = Image.new("RGB", (mm(210), mm(297)), "white")
    d = ImageDraw.Draw(blatt)
    k = mm(KARTE)
    links, oben = (blatt.width - SPALTEN * k) // 2, (blatt.height - ZEILEN * k) // 2
    for i, karte in enumerate(karten):
        spalte = SPALTEN - 1 - i % SPALTEN if gespiegelt else i % SPALTEN
        blatt.paste(karte, (links + spalte * k, oben + i // SPALTEN * k))
    # Schnittmarken nur am Rand, damit sie auf keiner Karte stehen
    rechts, unten, luft, lang = links + SPALTEN * k, oben + ZEILEN * k, mm(1), mm(6)
    for s in range(SPALTEN + 1):
        x = links + s * k
        d.line((x, oben - lang, x, oben - luft), fill="black", width=2)
        d.line((x, unten + luft, x, unten + lang), fill="black", width=2)
    for z in range(ZEILEN + 1):
        y = oben + z * k
        d.line((links - lang, y, links - luft, y), fill="black", width=2)
        d.line((rechts + luft, y, rechts + lang, y), fill="black", width=2)
    return blatt


def merkmale(pfad):
    # Titel, Interpret und Jahr aus der Datei, sonst aus einem Namen wie "Interpret - Titel.mp3"
    werte = {}
    if mutagen:
        try:
            marken = mutagen.File(pfad, easy=True) or {}
            for spalte, feld in (("titel", "title"), ("interpret", "artist"), ("jahr", "date")):
                werte[spalte] = " ".join((marken.get(feld) or [""])[0].split())
        except Exception as fehler:         # beschaedigte Angaben sind kein Grund aufzuhoeren
            print("Angaben nicht lesbar in %s: %s" % (os.path.basename(pfad), fehler))
    name = re.sub(r"^\d+[\s._-]+", "", os.path.splitext(os.path.basename(pfad))[0]).replace("_", " ")
    vorn, _, hinten = name.partition(" - ")
    jahr = re.search(r"(19|20)\d\d", werte.get("jahr", ""))
    return {"titel": werte.get("titel") or (hinten or vorn).strip(),
            "interpret": werte.get("interpret") or (vorn.strip() if hinten else ""),
            "jahr": jahr.group(0) if jahr else ""}


def ergaenze_liste(ordner):
    # Neue Dateien anhaengen. Vergebene Nummern bleiben, sonst passen gedruckte Karten nicht mehr
    zeilen = lieder.lies_liste(ordner)
    for z in zeilen:
        if not z["nr"].isdigit():
            sys.exit("In lieder.csv fehlt eine Nummer bei: %s" % (z["titel"] or z["datei"]))
    nummern = [int(z["nr"]) for z in zeilen]
    if len(set(nummern)) < len(nummern):
        sys.exit("In lieder.csv kommt eine Nummer doppelt vor: %d" % max(nummern, key=nummern.count))
    bekannt = {z["datei"].replace("\\", "/") for z in zeilen}
    neu = []
    for wo, _, dateien in os.walk(ordner):
        for datei in dateien:
            name = os.path.relpath(os.path.join(wo, datei), ordner).replace(os.sep, "/")
            if datei.lower().endswith(lieder.ENDUNGEN) and not datei.startswith(".") and name not in bekannt:
                neu.append(name)
    for nr, name in enumerate(sorted(neu, key=str.lower), max(nummern, default=0) + 1):
        zeilen.append({"nr": str(nr), "datei": name, **merkmale(os.path.join(ordner, name))})
    if neu:
        lieder.schreibe_liste(zeilen, ordner)
        print("%d neue Lieder in lieder.csv eingetragen" % len(neu))
    return zeilen, len(neu)


def fertige(zeilen, ordner):
    gut = []
    for z in zeilen:
        fehlt = [s for s in ("titel", "interpret", "jahr") if not z[s]]
        if not lieder.pfad_von(z["datei"], ordner):
            fehlt.append("die Datei " + z["datei"])
        if fehlt:
            print("Karte %s (%s): es fehlt %s" % (z["nr"], z["titel"] or z["datei"], ", ".join(fehlt)))
        else:
            gut.append(z)
    return gut


def main():
    p = argparse.ArgumentParser(description="Quizkarten mit QR-Code als PDF")
    p.add_argument("--musik", default=lieder.MUSIK, help="Ordner mit den Musikdateien und lieder.csv")
    p.add_argument("--ab", type=int, default=1, help="nur Karten ab dieser Nummer drucken")
    p.add_argument("--befehle", action="store_true", help="Karten fuer Pause, Ausschalten und Radio-Quiz")
    p.add_argument("-o", "--ausgabe", help="Name der PDF-Datei")
    a = p.parse_args()
    je = SPALTEN * ZEILEN
    if a.befehle:
        seiten, ziel, zahl = [bogen([qr_seite(*b) for b in BEFEHLE])], "befehle.pdf", len(BEFEHLE)
    else:
        if not os.path.isdir(a.musik):
            sys.exit("Den Ordner %s gibt es nicht." % a.musik)
        zeilen, neu = ergaenze_liste(a.musik)
        karten, seiten = [z for z in fertige(zeilen, a.musik) if int(z["nr"]) >= a.ab], []
        if not karten:
            sys.exit("Noch keine Karte ist fertig. Bitte Musik in den Ordner %s legen und lieder.csv ausfuellen." % a.musik)
        for i in range(0, len(karten), je):
            teil = karten[i:i + je]
            seiten.append(bogen([qr_seite("alpha:lied:" + z["nr"]) for z in teil]))
            seiten.append(bogen([loesung(z, int(z["nr"]) - 1) for z in teil], True))
        ziel, zahl = "karten.pdf", len(karten)
        if neu:
            print("Bitte Titel und vor allem die Jahre in lieder.csv pruefen, dann noch einmal starten.")
    ziel = a.ausgabe or ziel
    seiten[0].save(ziel, save_all=True, append_images=seiten[1:], resolution=DPI)
    print("%s: %d Karten, Seiten: %d" % (ziel, zahl, len(seiten)))


if __name__ == "__main__":
    main()
