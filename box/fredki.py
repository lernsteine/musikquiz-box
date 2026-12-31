#!/usr/bin/env python3
# Musikquiz-Box - fragt den eigenen FredKI-Agenten: Was steht auf der Huelle? Was wurde gesagt?
# Uebersetzt ausserdem englische Texte aus Wikipedia ins Deutsche
import difflib
import json
import os
import re
import socket
import sys
import urllib.error
import urllib.request
import uuid

ORDNER = os.path.dirname(os.path.abspath(__file__))
ZUGANG = os.path.join(ORDNER, "fredki.json")    # {"basis", "agent", "schluessel"}, nur fuer den eigenen Benutzer lesbar
BILDFRAGE = """Auf dem Foto hält jemand die Hülle eines Hörspiels oder Albums vor die Kamera (Kassette, CD oder Schallplatte).
Lies ab, was darauf steht. Das Foto kann gedreht, unscharf oder schwarzweiß sein.
Antworte nur mit JSON und ohne weiteren Text:
{"titel": "Name der Serie oder des Albums", "folge": Nummer der Folge als Zahl oder null, "folgentitel": "Titel der Folge oder leer"}
Erfinde nichts. Ist keine Hülle zu erkennen, antworte mit {"titel": ""}"""
AUFTRAG = """Übersetze den folgenden Text aus Wikipedia in natürliches, gut lesbares Deutsch.
Liedtitel, Albumtitel und Namen bleiben unverändert. Lass nichts weg und füge nichts hinzu.
Antworte nur mit der Übersetzung, ohne Einleitung und ohne Formatierung.

"""
ZAHLEN = dict(zip("null eins zwei drei vier fünf sechs sieben acht neun zehn elf zwölf dreizehn vierzehn fünfzehn sechzehn siebzehn achtzehn neunzehn zwanzig".split(), range(21)))
ZAHLEN.update({"erste": 1, "ersten": 1, "zweite": 2, "zweiten": 2, "dritte": 3, "dritten": 3, "vierte": 4, "vierten": 4, "fünfte": 5, "fünften": 5})
FUELL = set("teil folge kassette cd nr nummer der die das den dem und ein eine von vom mit im in bitte spiel spiele spielen hörspiel hörspiele album mal an ab ich möchte will hören fredki".split())


class Fehler(Exception):
    # Der Text wird am Display gezeigt
    pass


# ---------------- Verbindung ----------------
def zugang():
    try:
        with open(ZUGANG) as f:
            z = json.load(f)
        return z if z["basis"] and z["agent"] and z["schluessel"] else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def zerlege(adresse):
    # Base URL aus FredKI, z. B. https://server/chat/api/<Kennung des Agenten>
    t = re.match(r"(https?://[^\s?#]+/api)/(?:v3/application/)?([0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12})", adresse.strip())
    return (t.group(1), t.group(2).lower()) if t else None


def sende(z, pfad, daten, art, zeit):
    anfrage = urllib.request.Request(z["basis"] + pfad, data=daten, method="POST", headers={
        "Authorization": "Bearer " + z["schluessel"], "Content-Type": art, "Accept": "application/json", "User-Agent": "Musikbox/1.0"})
    try:
        with urllib.request.urlopen(anfrage, timeout=zeit) as r:
            antwort = json.load(r)
    except urllib.error.HTTPError as fehler:
        text = fehler.read(400).decode("utf-8", "replace")
        print("FredKI", pfad.split("/")[-1], "->", fehler.code, text, flush=True)
        if fehler.code in (401, 403):
            raise Fehler("FredKI lehnt den Schlüssel ab.")
        raise Fehler("FredKI meldet einen Fehler (%d)." % fehler.code)
    except OSError as fehler:
        print("FredKI", pfad.split("/")[-1], "->", type(fehler).__name__, fehler, flush=True)
        if isinstance(getattr(fehler, "reason", fehler), (TimeoutError, socket.timeout)):
            raise Fehler("FredKI braucht gerade zu lange. Bitte noch einmal versuchen.")
        raise Fehler("Ich erreiche FredKI nicht. Ist das Internet da?")
    except ValueError:
        raise Fehler("Unter dieser Adresse antwortet kein FredKI.")
    if isinstance(antwort, dict) and antwort.get("code", 200) != 200:
        print("FredKI", pfad.split("/")[-1], "->", antwort.get("code"), antwort.get("message"), flush=True)
        if antwort["code"] in (401, 403, 1002, 1003) or "ecret" in str(antwort.get("message")):
            raise Fehler("FredKI lehnt den Schlüssel ab.")
        raise Fehler("FredKI meldet: " + str(antwort.get("message"))[:120])
    return antwort


def formular(felder, name, inhalt, art):
    grenze = uuid.uuid4().hex
    teile = [b"--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (grenze.encode(), k.encode(), w.encode()) for k, w in felder.items()]
    teile.append(b"--%s\r\nContent-Disposition: form-data; name=\"file\"; filename=\"%s\"\r\nContent-Type: %s\r\n\r\n%s\r\n--%s--\r\n"
                 % (grenze.encode(), name.encode(), art.encode(), inhalt, grenze.encode()))
    return b"".join(teile), "multipart/form-data; boundary=" + grenze


def frage(text, bild=None, z=None, zeit=150):
    z = z or zugang()
    if not z:
        raise Fehler("FredKI ist noch nicht verbunden.")
    auftrag = {"messages": [{"role": "user", "content": text}], "stream": False, "re_chat": False}
    if bild:
        daten, art = formular({"source_type": "CHAT", "source_id": str(uuid.uuid4())}, "huelle.jpg", bild, "image/jpeg")
        pfad = str(sende(z, "/oss/file", daten, art, 30).get("data") or "")
        if "/" not in pfad:
            raise Fehler("FredKI hat das Foto nicht angenommen.")
        auftrag["image_list"] = [{"name": "huelle.jpg", "file_id": pfad.rsplit("/", 1)[-1], "url": pfad}]
    antwort = sende(z, "/%s/chat/completions" % z["agent"], json.dumps(auftrag).encode(), "application/json", zeit)
    try:
        inhalt = antwort["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError):
        raise Fehler("FredKI hat keine Antwort geschickt.")
    return re.sub(r"<think>.*?</think>", "", inhalt, flags=re.S).strip()


def lies_huelle(bild):
    # -> {"titel", "folge", "folgentitel"}, der Titel ist leer, wenn nichts zu erkennen war
    antwort = frage(BILDFRAGE, bild)
    print("FredKI liest:", antwort[:200], flush=True)
    t = re.search(r"\{.*\}", antwort, re.S)
    try:
        d = json.loads(t.group(0)) if t else None
    except ValueError:
        d = None
    if not isinstance(d, dict):
        raise Fehler("FredKI hat das Foto nicht ausgewertet. Ist beim Agenten die Bilderkennung eingeschaltet?")
    zahl = re.search(r"\d+", str(d.get("folge") or ""))
    return {"titel": str(d.get("titel") or "").strip(), "folge": int(zahl.group(0)) if zahl else None,
            "folgentitel": str(d.get("folgentitel") or "").strip()}


def lies_sprache(wav):
    z = zugang()
    if not z:
        raise Fehler("FredKI ist noch nicht verbunden.")
    daten, art = formular({}, "frage.wav", wav, "audio/wav")
    text = sende(z, "/speech_to_text", daten, art, 45).get("data")
    print("FredKI hört:", text, flush=True)
    if text is None:
        raise Fehler("Beim FredKI-Agenten ist die Spracheingabe noch nicht eingeschaltet.")
    return " ".join(str(text).split())


# ---------------- Uebersetzen ----------------
DEUTSCH = set("der die das und ist ein eine einer von vom wurde dem des im mit auf den aus als sich zu".split())
ENGLISCH = set("the and is of by it from with to that which his her their on for as this at".split())


def ist_deutsch(text):
    woerter = re.findall(r"[a-zäöüß]+", text.lower())
    return sum(w in DEUTSCH for w in woerter) > sum(w in ENGLISCH for w in woerter)


def jahre(text):
    return set(re.findall(r"\b(?:19|20)\d\d\b", text))


def uebersetze(text, zeit=60, z=None):
    # -> deutscher Text oder "", wenn die Antwort nicht brauchbar ist
    gekuerzt = text.endswith(" ...")
    antwort = frage(AUFTRAG + (text[:-4] if gekuerzt else text), z=z, zeit=zeit)
    antwort = " ".join(antwort.replace("**", "").split())
    if not ist_deutsch(antwort) or not len(text) * 0.5 < len(antwort) < len(text) * 2 + 60 or not jahre(text) <= jahre(antwort):
        print("FredKI, Uebersetzung unbrauchbar:", antwort[:200], flush=True)
        return ""
    return antwort.rstrip(". ") + " ..." if gekuerzt else antwort


# ---------------- Passt ein Treffer von Spotify? ----------------
def zerteile(text):
    # -> (wichtige Woerter, Zahlen)
    woerter, zahlen = [], []
    for w in re.findall(r"\d+|[^\W\d_]+", text.lower()):
        if w.isdigit() or w in ZAHLEN:
            zahlen.append(int(w) if w.isdigit() else ZAHLEN[w])
        elif w not in FUELL:
            woerter.append(w)
    return woerter, zahlen


def suchwort(text):
    # Bitte und Fuellwoerter am Anfang stoeren die Suche bei Spotify
    kurz = re.sub(r"^\W*(?:(?:bitte|fredki|spiele?|mach|mir|mal|ich|möchte|will|hören|das hörspiel|die kassette|das album)\b\W*)+", "", text, flags=re.I)
    kurz = re.sub(r"\W+(?:bitte|an|ab|hören|abspielen|spielen)\W*$", "", kurz, flags=re.I)
    kurz = re.sub(r"\b(teil|folge|nummer)\s+([a-zäöüß]+)\b", lambda t: t.group(1) + " " + str(ZAHLEN.get(t.group(2).lower(), t.group(2))), kurz, flags=re.I)
    return kurz.strip(" .!?,") or text


def waehle(liste, gesucht, folge=None):
    # -> (bester Treffer, sicher). Nicht sicher heisst: lieber nachfragen
    wollen, zahlen = zerteile(gesucht)
    if folge is None:
        folge = zahlen[-1] if zahlen else None
    wertung = []
    for platz, e in enumerate(liste):
        titel, nummern = zerteile(e["text"])
        haben = titel + zerteile(e.get("neben", ""))[0]
        treffer = sum(1.0 if w in haben else 0.9 if difflib.get_close_matches(w, haben, 1, 0.8) else 0.0 for w in wollen)
        deckung = treffer / len(wollen) if wollen else float(folge in nummern)
        nummer = folge is None or folge in nummern
        einzeln = ":track:" in e["uri"]
        wertung.append((deckung + (0.5 if nummer else 0) - 0.02 * max(0, len(titel) - len(wollen)) - 0.05 * einzeln - 0.001 * platz, deckung, nummer, bool(nummern), e))
    if not wertung:
        return None, False
    wertung.sort(key=lambda w: -w[0])
    _, deckung, nummer, _, e = wertung[0]
    reihe = folge is None and sum(w[1] >= 0.8 and w[3] for w in wertung) >= 2     # ganze Serie: welche Folge?
    return e, deckung >= 0.6 and nummer and not reihe


def ordne(liste, gesucht):
    # Zum Aussuchen: Passendes zuerst, Folgen der Reihe nach, einzelne Lieder zuletzt
    wollen = zerteile(gesucht)[0]

    def rang(e):
        titel, nummern = zerteile(e["text"])
        haben = titel + zerteile(e.get("neben", ""))[0]
        passt = sum(bool(difflib.get_close_matches(w, haben, 1, 0.8)) for w in wollen) >= 0.6 * len(wollen)
        return not passt, passt and ":track:" in e["uri"], nummern[0] if passt and nummern else 0
    return sorted(liste, key=rang)


# ---------------- Einrichten, wird vom Installationsprogramm gerufen ----------------
def probiere(z):
    print("Frage FredKI ...")
    try:
        text = uebersetze("Hey Jude is a song by the English rock band the Beatles that was released in 1968.", z=z)
        print("FredKI uebersetzt:", text or "Die Antwort war nicht brauchbar, bitte ein Foto davon an Claude.")
    except Fehler as fehler:
        print("Das klappt noch nicht:", fehler)
        print("Die Angaben bleiben gespeichert, alles andere geht trotzdem.")


def richte_ein():
    alt = zugang()
    if alt:
        print("FredKI ist schon verbunden (%s)." % alt["basis"])
        if input("So lassen? Dann nur Enter druecken. Zum Aendern ein n tippen: ").strip().lower() != "n":
            probiere(alt)
            return 0
    print("Beides steht in FredKI beim Agenten unter Uebersicht, API Key. Nur Enter = spaeter einrichten.")
    while True:
        adresse = re.sub(chr(27)+r".20[01]~","",input("Base URL einfuegen und Enter: ")).strip()
        if not adresse:
            print("FredKI bleibt aus. Alles andere geht trotzdem.")
            return 0
        teile = zerlege(adresse)
        if teile:
            break
        print("Das passt nicht. Sie sieht so aus: https://server/chat/api/ und dann eine lange Kennung")
    schluessel = re.sub(chr(27)+r".20[01]~","",input("API Key einfuegen und Enter: ")).strip()
    if not schluessel:
        print("FredKI bleibt aus. Alles andere geht trotzdem.")
        return 0
    z = {"basis": teile[0], "agent": teile[1], "schluessel": schluessel}
    with open(os.open(ZUGANG + ".neu", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(z, f)
    os.replace(ZUGANG + ".neu", ZUGANG)
    probiere(z)
    return 0


if __name__ == "__main__":
    sys.exit(richte_ein())
