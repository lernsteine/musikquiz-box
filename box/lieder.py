# Musikquiz-Box - eigene Musikdateien fuer die Quizkarten: liest und ergaenzt musik/lieder.csv
import csv
import io
import os

MUSIK = os.path.realpath(os.environ.get("MUSIKQUIZ_ORDNER") or
                         os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "musik"))
SPALTEN = ["nr", "titel", "interpret", "jahr", "datei"]
ENDUNGEN = (".mp3", ".m4a", ".aac", ".ogg", ".opus", ".flac", ".wav", ".wma")


def lies_liste(ordner=MUSIK):
    # Alle Zeilen der Liste. Excel speichert je nach Einstellung unterschiedlich, beides geht
    try:
        with open(os.path.join(ordner, "lieder.csv"), "rb") as f:
            roh = f.read()
    except FileNotFoundError:
        return []
    try:
        text = roh.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = roh.decode("cp1252", "replace")
    kopf = text.split("\n", 1)[0]
    zeilen = []
    for zeile in csv.DictReader(io.StringIO(text, newline=""), delimiter=";" if ";" in kopf else ","):
        werte = {(k or "").strip().lower(): (w or "").strip() for k, w in zeile.items() if not isinstance(w, list)}
        if any(werte.values()):
            zeilen.append({s: werte.get(s, "") for s in SPALTEN})
    return zeilen


def schreibe_liste(zeilen, ordner=MUSIK):
    ziel = os.path.join(ordner, "lieder.csv")
    with open(ziel + ".neu", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, SPALTEN, delimiter=";")
        w.writeheader()
        w.writerows(zeilen)
    os.replace(ziel + ".neu", ziel)


def pfad_von(datei, ordner=MUSIK):
    # Nur Dateien im Musikordner. Windows schreibt Unterordner mit \
    if not datei:
        return None
    ordner = os.path.realpath(ordner)
    pfad = os.path.realpath(os.path.join(ordner, datei.replace("\\", "/")))
    return pfad if pfad.startswith(ordner + os.sep) and os.path.isfile(pfad) else None


def finde(nummer, ordner=MUSIK):
    # Das Lied zu einer Karte: {"titel", "interpret", "jahr", "pfad"} oder None
    for zeile in lies_liste(ordner):
        if zeile["nr"].isdigit() and nummer.isdigit() and int(zeile["nr"]) == int(nummer):
            pfad = pfad_von(zeile["datei"], ordner)
            return {**zeile, "pfad": pfad} if pfad else None
    return None
