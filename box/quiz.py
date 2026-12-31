# Musikquiz-Box - Radio-Quiz
import json
import os
import queue
import random
import re
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import fredki
import lieder

# ---------------- Einstellungen ----------------
PORT = int(os.environ.get("ALPHA_PORT", 8080))
LAUTSTAERKE = 70
# Kennung: (Name, Suchwoerter fuer Sender, frueheste und spaeteste Jahreszahl)
RUBRIKEN = {
    "gemischt": ("Gemischt", ["hits", "oldies", "pop", "rock", "80s", "90s"], 1900, 2100),
    "8090": ("80er/90er", ["80s", "90s"], 1980, 1999),
    "2000": ("2000 bis 2025", ["2000s", "2010s", "charts", "top 40", "hits", "pop"], 2000, 2025),
    "indie": ("Indie", ["indie", "indie rock", "alternative"], 1900, 2100),
}
ALTE_CODES = {"70s": "gemischt", "80s": "8090", "90s": "8090", "2000s": "2000"}
VORRAT = 4              # so viele Lieder je Rubrik bereithalten
HALTBAR = 100           # Sekunden, danach ist das Lied im Radio wohl vorbei
AUSGABE = os.environ.get("ALPHA_AUSGABE", "--audio-device=alsa/alpha")
SPOTIFY = "http://127.0.0.1:3678"
WARTEN_AUF_TITEL = 6    # Sekunden pro Sender
AUFNEHMEN = False       # True: Lieder aus dem Radio als Vorrat speichern. Bitte vorher selbst pruefen, ob das erlaubt ist
HOECHSTENS = 150        # so viele Lieder insgesamt
REKORDER = 3            # so viele Sender gleichzeitig mitschneiden
KUERZESTES, LAENGSTES = 110, 480    # Sekunden
FREI_LASSEN = 700       # MB, die auf der Karte frei bleiben sollen
ANFANG_WEG = 12         # Sekunden, die bei Aufnahmen am Anfang uebersprungen werden
ENDE_WEG = 10           # Sekunden, die am Ende wegfallen (dort redet oft jemand hinein)
# -----------------------------------------------

try:
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "kontakt.txt")) as f:
        kontakt = f.read().strip()
except OSError:
    kontakt = ""
# Wikipedia und MusicBrainz moechten wissen, wer anfragt
KOPF = {"User-Agent": "MusikquizBox/1.0 (privates Musikquiz%s)" % ("; " + kontakt if kontakt else "")}
SOCKEL = "/tmp/alpha-mpv-%d.sock" % os.getpid()
befehle = queue.Queue()
netz = ThreadPoolExecutor(max_workers=12)
sperre = threading.Lock()
GESTARTET = time.monotonic()
# Oeffentlicher Zustand; die Loesung kommt erst bei der Aufloesung hinein
zustand = {"phase": "bereit", "sender": "", "rubrik": "", "vorrat": 0, "loesung": None, "laeuft": False, "lautstaerke": LAUTSTAERKE,
           "adresse": "", "titel": "", "stoerung": False, "hinweis": ""}


def setze(**werte):
    with sperre:
        zustand.update(werte)


# ---------------- Internet ----------------
def hole_json(url, versuche=3):
    for versuch in range(versuche):
        try:
            anfrage = urllib.request.Request(url, headers=KOPF)
            with urllib.request.urlopen(anfrage, timeout=10) as antwort:
                return json.load(antwort)
        except urllib.error.HTTPError as fehler:
            if fehler.code not in (429, 503) or versuch == versuche - 1:
                raise
            time.sleep(1.5 + versuch)


ORDNER = os.path.dirname(os.path.abspath(__file__))


def lies_datei(name, sonst):
    try:
        with open(os.path.join(ORDNER, name)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return sonst


def schreibe_datei(name, daten):
    pfad = os.path.join(ORDNER, name)
    try:
        with open(pfad + ".neu", "w") as f:
            json.dump(daten, f)
        os.replace(pfad + ".neu", pfad)
    except (OSError, RuntimeError) as fehler:
        print("Merken:", fehler, flush=True)


noten = lies_datei("sender.json", {})                   # Adresse: [geklappt, nicht geklappt]
gemerkt = lies_datei("senderlisten.json", {})
senderlisten = {t: [tuple(x) for x in l] for t, l in gemerkt.get("listen", {}).items()}
listen_alt = time.time() - gemerkt.get("zeit", 0) > 3 * 86400


def suche_sender(wort, land):
    for server in ("de1", "de2", "all"):
        frage = {"tag": wort, "order": "votes", "reverse": "true", "hidebroken": "true", "limit": 30}
        if land:
            frage["countrycode"] = land
        try:
            liste = hole_json("https://%s.api.radio-browser.info/json/stations/search?" % server
                              + urllib.parse.urlencode(frage), 1)
            return [(s["name"].strip(), s["url_resolved"]) for s in liste
                    if s.get("url_resolved") and ".m3u8" not in s["url_resolved"]]
        except Exception as fehler:
            print("Senderliste %s: %s" % (server, fehler), flush=True)
    return []


def lade_sender(tag):
    gefunden = {}
    for land in ("DE", ""):
        if land == "" and len(gefunden) >= 15:
            break                   # nur bei wenig Auswahl auch andere Laender
        for liste in netz.map(lambda w: suche_sender(w, land), RUBRIKEN[tag][1]):
            for name, url in liste:
                gefunden.setdefault(url, name)
    if gefunden:
        senderlisten[tag] = [(name, url) for url, name in gefunden.items()]


netz_da = threading.Event()


def warte_auf_netz():
    while True:
        try:
            socket.getaddrinfo("de.wikipedia.org", 443)
            netz_da.set()
            print("Netz da nach %.0f s" % (time.monotonic() - GESTARTET), flush=True)
            return
        except OSError:
            time.sleep(1)


def lade_alle_sender():
    netz_da.wait()
    # Gemerkte Listen gelten sofort, neue werden nebenbei geholt
    while listen_alt or len(senderlisten) < len(RUBRIKEN):
        faeden = [threading.Thread(target=lade_sender, args=(t,), daemon=True) for t in RUBRIKEN]
        for f in faeden:
            f.start()
        for f in faeden:
            f.join()
        if len(senderlisten) == len(RUBRIKEN):
            schreibe_datei("senderlisten.json", {"zeit": time.time(), "listen": senderlisten})
            return
        time.sleep(5)


def glatt(text):
    return re.sub(r"[\W_]", "", text.lower())


def teile(text, sender):
    # Trennt Interpret und Titel, sortiert Werbung und Sendungen aus
    if " - " not in text:
        return None
    interpret, song = [t.strip(" *\"'") for t in text.split(" - ", 1)]
    song = re.sub(r"\s*[\(\[].*", "", song).strip()
    if not interpret or not song or len(text) > 120:
        return None
    if re.search(r"\.(de|com|fm|net)\b|www\.|jetzt|nachrichten|werbung|verkehr|wetter|podcast|on air|h(ö|oe)rer", text, re.I):
        return None
    a, b = glatt(interpret), glatt(sender)
    if len(a) > 3 and (a in b or b in a):
        return None
    return interpret, song


class Gebremst(Exception):
    pass


class Quelle:
    # Haelt Abstand zwischen Anfragen und macht bei Ueberlastung eine Pause
    def __init__(self, name, abstand):
        self.name, self.abstand = name, abstand
        self.sperre = threading.Lock()
        self.naechste = 0.0
        self.pause = 0
        self.pause_bis = 0.0

    def hole(self, url):
        with self.sperre:
            if time.monotonic() < self.pause_bis:
                raise Gebremst(self.name)
            time.sleep(max(0, self.naechste - time.monotonic()))
            try:
                daten = hole_json(url, 1)
                self.pause = 0
                return daten
            except urllib.error.HTTPError as fehler:
                if fehler.code not in (429, 503):
                    raise
                wunsch = fehler.headers.get("Retry-After", "") if fehler.headers else ""
                self.pause = max(min(120, max(5, self.pause * 2)), int(wunsch) if wunsch.isdigit() else 0)
                self.pause_bis = time.monotonic() + self.pause
                print("%s ist ueberlastet, %d s Pause" % (self.name, self.pause), flush=True)
                raise Gebremst(self.name)
            finally:
                self.naechste = time.monotonic() + self.abstand


mb_quelle = Quelle("MusicBrainz", 1.2)
wiki_quelle = Quelle("Wikipedia", 0.5)


def musicbrainz(interpret, song):
    frage = 'artist:"%s" AND recording:"%s"' % (interpret.replace('"', ""), song.replace('"', ""))
    daten = mb_quelle.hole("https://musicbrainz.org/ws/2/recording?fmt=json&limit=100&query=" + urllib.parse.quote(frage))
    jahre = [r.get("first-release-date", "")[:4] for r in daten.get("recordings", []) if r.get("score", 0) >= 80]
    jahre = [j for j in jahre if j.isdigit()]
    return min(jahre) if jahre else None


def deutscher_artikel(titel, interpret):
    # Der englische Artikel verweist oft auf einen deutschen, den die Suche nicht gefunden hat
    try:
        daten = wiki_quelle.hole("https://de.wikipedia.org/w/api.php?" + urllib.parse.urlencode({
            "action": "query", "format": "json", "titles": titel, "prop": "extracts",
            "exintro": 1, "explaintext": 1, "redirects": 1}))
    except Exception as fehler:
        print("Deutscher Artikel:", type(fehler).__name__, fehler, flush=True)
        return ""
    for s in daten.get("query", {}).get("pages", {}).values():
        info = " ".join(s.get("extract", "").split())
        if glatt(interpret) in glatt(info):
            return info
    return ""


def wikipedia(interpret, song):
    for sprache, wort in (("de", "Lied"), ("en", "song")):
        daten = wiki_quelle.hole("https://%s.wikipedia.org/w/api.php?" % sprache + urllib.parse.urlencode({
            "action": "query", "format": "json", "generator": "search", "gsrlimit": 5,
            "gsrsearch": "%s %s %s" % (song, interpret, wort),
            "prop": "extracts|langlinks", "lllang": "de", "lllimit": 50, "exintro": 1, "explaintext": 1, "exlimit": 5, "redirects": 1}))
        seiten = daten.get("query", {}).get("pages", {}).values()
        for s in sorted(seiten, key=lambda s: s.get("index", 99)):
            info = " ".join(s.get("extract", "").split())
            if glatt(re.sub(r"\s*\(.*", "", s["title"])) == glatt(song) and glatt(interpret) in glatt(info):
                jahr = re.search(r"\b(19[2-9]\d|20[0-3]\d)\b", info)
                if sprache == "en" and s.get("langlinks"):
                    info = deutscher_artikel(s["langlinks"][0].get("*", ""), interpret) or info
                return jahr.group(1) if jahr else None, info
    return None, ""




def trage_ein(e, text):
    # "info" ist immer deutsch, ein englischer Text wartet als "original" auf FredKI
    e.pop("original", None)
    e.pop("uebersetzt", None)
    e["info"] = text
    if text and not fredki.ist_deutsch(text):
        e.update(info="", original=text)
    return e


wissen = lies_datei("lieder.json", {})
for _e in wissen.values():          # aus frueheren Fassungen
    if _e.get("info") and not _e.get("uebersetzt"):
        trage_ein(_e, _e["info"])
ohne_jahr = {}                      # Lied: Zeit, zu der niemand das Jahr kannte
lied_sperren = {}


def frage_quelle(funktion, interpret, song):
    # (hat geantwortet, Ergebnis)
    try:
        return True, funktion(interpret, song)
    except Gebremst:
        pass
    except Exception as fehler:
        print("%s: %s" % (funktion.__name__, fehler), flush=True)
    return False, None


def schlage_nach(interpret, song, mit_info=False):
    # Fuer den Vorrat reicht das Jahr; Wikipedia erst, wenn das Lied gespielt wird
    kennung = glatt(interpret) + "|" + glatt(song)
    with lied_sperren.setdefault(kennung, threading.Lock()):
        e = wissen.get(kennung) or {"interpret": interpret, "titel": song, "jahr": None, "info": ""}
        if e["jahr"] and (e["info"] or e.get("original") or e.get("wiki") or not mit_info):
            return e
        if not e["jahr"] and not mit_info and time.monotonic() - ohne_jahr.get(kennung, -9999) < 3600:
            return e
        e = dict(e)
        mb_ok = wiki_ok = True
        if not e["jahr"]:
            mb_ok, e["jahr"] = frage_quelle(musicbrainz, interpret, song)
        if mit_info or not e["jahr"]:
            wiki_ok, fund = frage_quelle(wikipedia, interpret, song)
            wikijahr, info = fund or (None, "")
            if len(info) > 500:
                info = info[:500].rsplit(" ", 1)[0] + " ..."
            trage_ein(e, info).update(jahr=e["jahr"] or wikijahr, wiki=wiki_ok)
        if e["jahr"]:
            wissen[kennung] = e
        elif mb_ok and wiki_ok:
            ohne_jahr[kennung] = time.monotonic()
        return e


def passt(tag, ergebnis):
    jahr = ergebnis["jahr"]
    return bool(jahr) and RUBRIKEN[tag][2] <= int(jahr) <= RUBRIKEN[tag][3]


# ---------------- Vorrat ----------------
vorrat = {tag: [] for tag in RUBRIKEN}
vorrat_sperre = threading.Lock()
wach = {"bis": time.monotonic() + 600, "tag": None}     # nach dem Einschalten gleich vorbereiten
geprueft_um = {}


def lies_titel(url):
    # Holt nur ein kleines Stueck des Senders und liest den Titel heraus
    anfrage = urllib.request.Request(url, headers={**KOPF, "Icy-MetaData": "1"})
    with urllib.request.urlopen(anfrage, timeout=6) as r:
        abstand = int(r.headers.get("icy-metaint") or 0)
        if not 0 < abstand <= 100000:
            return None
        for _ in range(2):
            r.read(abstand)
            laenge = r.read(1)[0] * 16
            if laenge:
                t = re.search(r"StreamTitle='(.*?)';", r.read(laenge).decode("utf-8", "replace"))
                return t.group(1) if t else None
    return None


def pruefe(tag, name, url):
    lied = None
    try:
        text = lies_titel(url)
        lied = teile(text, name) if text else None
    except Exception:
        pass
    note = noten.setdefault(url, [0, 0])
    note[0 if lied else 1] += 1
    if not lied or lied in gespielt:
        return
    eintrag = {"sender": name, "url": url, "lied": lied, "zeit": time.monotonic(), "geprueft": False}
    with vorrat_sperre:             # zur Not schon spielbar, bevor das Jahr da ist
        vorrat[tag] = [v for v in vorrat[tag] if v["url"] != url] + [eintrag]
    ergebnis = schlage_nach(*lied)
    if passt(tag, ergebnis):
        eintrag["geprueft"] = True
    elif ergebnis["jahr"] or glatt(lied[0]) + "|" + glatt(lied[1]) in ohne_jahr:
        # Falsches Jahrzehnt oder niemand kennt es. War nur die Datenbank
        # ueberlastet, bleibt das Lied als Reserve im Vorrat.
        with vorrat_sperre:
            vorrat[tag] = [v for v in vorrat[tag] if v is not eintrag]


def frische(tag):
    grenze = time.monotonic() - HALTBAR
    with vorrat_sperre:
        vorrat[tag] = [v for v in vorrat[tag] if v["zeit"] > grenze and v["lied"] not in gespielt]
        return list(vorrat[tag])


def fertige(tag):
    return [v for v in frische(tag) if v["geprueft"]]


def fuelle_vorrat():
    threading.Thread(target=warte_auf_netz, daemon=True).start()
    threading.Thread(target=lade_alle_sender, daemon=True).start()
    netz_da.wait()
    helfer = ThreadPoolExecutor(max_workers=6)
    laufend = {}                    # Adresse: Aufgabe
    gesichert = time.monotonic()
    while True:
        time.sleep(0.2)
        setze(vorrat=len(gespeicherte("gemischt")) + sum(len(fertige(t)) for t in RUBRIKEN))
        for url in [u for u, aufgabe in laufend.items() if aufgabe.done()]:
            del laufend[url]
        if time.monotonic() - gesichert > 60:
            gesichert = time.monotonic()
            schreibe_datei("sender.json", dict(noten))
            schreibe_datei("lieder.json", dict(list(wissen.items())[-3000:]))
        if time.monotonic() > wach["bis"] or len(laufend) >= 6:
            continue                # niemand spielt oder alle beschaeftigt
        # Zuerst die laufende Rubrik, die anderen nur ein wenig
        plan = sorted(RUBRIKEN, key=lambda t: (t != wach["tag"], len(fertige(t))))
        tag = next((t for t in plan if senderlisten.get(t) and len(gespeicherte(t)) < 3
                    and len(fertige(t)) < (VORRAT if t == wach["tag"] else 1)
                    and len(frische(t)) < VORRAT + 3), None)
        if not tag:
            continue
        schon = {v["url"] for v in frische(tag)} | set(laufend)
        offen = [s for s in senderlisten[tag] if s[1] not in schon and geprueft_um.get(s[1], -99) < time.monotonic() - 45]

        def los(s):                 # bewaehrte Sender bevorzugen
            gut, schlecht = noten.get(s[1], [1, 0])
            return random.random() ** ((gut + schlecht + 2) / (gut + 1))
        for name, url in sorted(offen, key=los, reverse=True)[:6 - len(laufend)]:
            geprueft_um[url] = time.monotonic()
            laufend[url] = helfer.submit(pruefe, tag, name, url)


def wecke(tag=None):
    wach["bis"] = time.monotonic() + 600
    if tag:
        wach["tag"] = tag


# ---------------- Aufnahme ----------------
LAGER = os.path.join(ORDNER, "aufnahmen")
lager_sperre = threading.RLock()
lager = []                          # gespeicherte Lieder
schon_gespielt = lies_datei("gespielt.json", [])
besetzt = set()                     # Sender, die gerade mitgeschnitten werden


def kennung_von(lied):
    return glatt(lied[0]) + "|" + glatt(lied[1])


def sichere_lager():
    with lager_sperre:
        schreibe_datei("aufnahmen.json", lager)


def oeffne_lager():
    # Beim Start: Verzeichnis und Dateien abgleichen, Reste loeschen
    os.makedirs(LAGER, exist_ok=True)
    with lager_sperre:
        lager[:] = [e for e in lies_datei("aufnahmen.json", [])
                    if not e.get("gespielt") and os.path.exists(os.path.join(LAGER, e["datei"]))]
        gueltig = {e["datei"] for e in lager}
        for datei in os.listdir(LAGER):
            if datei not in gueltig:
                os.remove(os.path.join(LAGER, datei))
        sichere_lager()


def loesche(eintrag):
    with lager_sperre:
        if eintrag in lager:
            lager.remove(eintrag)
        try:
            os.remove(os.path.join(LAGER, eintrag["datei"]))
        except OSError:
            pass
        sichere_lager()


def gehoert_zu(eintrag, tag):
    if not eintrag.get("jahr"):
        return False
    if tag == "indie":
        return eintrag["indie"]
    return RUBRIKEN[tag][2] <= int(eintrag["jahr"]) <= RUBRIKEN[tag][3]


def gespeicherte(tag):
    with lager_sperre:
        return [e for e in lager if gehoert_zu(e, tag) and not e.get("gespielt")]


def fehlt_am_meisten():
    # Welche Rubrik braucht Nachschub? None, wenn alles voll ist
    platz = os.statvfs(LAGER)
    if len(lager) >= HOECHSTENS or platz.f_bavail * platz.f_frsize < FREI_LASSEN * 1048576:
        return None
    anzahl = {t: len(gespeicherte(t)) for t in ("8090", "2000", "indie")}
    tag = min(anzahl, key=lambda t: (anzahl[t], random.random()))
    return tag if anzahl[tag] < HOECHSTENS // 3 else None


def nimm_auf(tag, name, url):
    # Schneidet einen Sender mit und trennt an den Titelwechseln
    anfrage = urllib.request.Request(url, headers={**KOPF, "Icy-MetaData": "1"})
    schlecht, ende_sender = 0, time.monotonic() + 2400
    datei = lied = None
    pfad = ""
    try:
        with urllib.request.urlopen(anfrage, timeout=20) as strom:
            abstand = int(strom.headers.get("icy-metaint") or 0)
            art = strom.headers.get("Content-Type", "").split(";")[0].strip().lower()
            endung = {"audio/mpeg": ".mp3", "audio/mp3": ".mp3", "audio/aac": ".aac", "audio/aacp": ".aac"}.get(art)
            if not 0 < abstand <= 100000 or not endung:
                noten.setdefault(url, [0, 0])[1] += 1
                return
            text, beginn, groesse, wechsel = None, time.monotonic(), 0, 0
            while True:
                ton = strom.read(abstand)
                laenge = strom.read(1)
                if len(ton) < abstand or not laenge:
                    return
                if datei:
                    datei.write(ton)
                    groesse += len(ton)
                jetzt = time.monotonic()
                if laenge[0]:
                    t = re.search(r"StreamTitle='(.*?)';", strom.read(laenge[0] * 16).decode("utf-8", "replace"))
                    neu = t.group(1).strip() if t else ""
                    if neu != text:
                        wechsel += 1
                        dauer = jetzt - beginn
                        if datei:
                            datei.close()
                            datei = None
                            if KUERZESTES <= dauer <= LAENGSTES:
                                fertig = os.path.basename(pfad)[:-5] + endung
                                assert not os.path.exists(os.path.join(LAGER, fertig))
                                os.replace(pfad, os.path.join(LAGER, fertig))
                                noten.setdefault(url, [0, 0])[0] += 1
                                with lager_sperre:
                                    lager.append({"datei": fertig, "interpret": lied[0], "titel": lied[1], "sender": name,
                                                  "dauer": round(dauer), "indie": tag == "indie", "jahr": None})
                                    sichere_lager()
                            if os.path.exists(pfad):    # zu kurz oder zu lang
                                os.remove(pfad)
                        text, beginn, groesse = neu, jetzt, 0
                        lied = teile(neu, name)
                        schlecht = 0 if lied else schlecht + 1
                        if jetzt > ende_sender or schlecht >= 4 or fehlt_am_meisten() is None:
                            return
                        # Das erste Lied ist schon angebrochen, Bekanntes brauchen wir nicht
                        if lied and wechsel > 1:
                            with lager_sperre:
                                da = {kennung_von((e["interpret"], e["titel"])) for e in lager}
                            if kennung_von(lied) not in da and kennung_von(lied) not in schon_gespielt:
                                # Jedes Lied bekommt seine eigene Datei
                                pfad = os.path.join(LAGER, "%d-%06d.teil" % (time.time() * 1000, random.randrange(10 ** 6)))
                                datei = open(pfad, "wb")
                if datei and (jetzt - beginn > LAENGSTES or groesse > 25 * 1048576):
                    datei.close()
                    datei = None
                    os.remove(pfad)
                if jetzt - beginn > 900:
                    return              # Sender wechselt den Titel nicht
    finally:
        if datei:
            datei.close()
        if pfad and os.path.exists(pfad):
            os.remove(pfad)


def rekorder():
    netz_da.wait()
    while True:
        time.sleep(random.uniform(2, 5))
        try:
            tag = fehlt_am_meisten()
            if not tag or not senderlisten.get(tag):
                time.sleep(10)
                continue
            with lager_sperre:
                offen = [s for s in senderlisten[tag] if s[1] not in besetzt]
                if not offen:
                    continue

                def los(s):
                    gut, schlecht = noten.get(s[1], [1, 1])
                    return random.random() ** ((gut + schlecht + 2) / (gut + 1))
                name, url = max(offen, key=los)
                besetzt.add(url)
            try:
                nimm_auf(tag, name, url)
            finally:
                besetzt.discard(url)
        except Exception as fehler:
            print("Aufnahme:", type(fehler).__name__, fehler, flush=True)


def beschrifte():
    # Holt fuer neue Aufnahmen in Ruhe Jahr und Infos
    netz_da.wait()
    while True:
        time.sleep(4)
        with lager_sperre:
            offen = [e for e in lager if not e.get("jahr") or not e.get("infos")]
        for e in offen:
            lied = (e["interpret"], e["titel"])
            ergebnis = schlage_nach(*lied, True)
            if ergebnis["jahr"]:
                neu = not e.get("jahr")
                e["jahr"], e["infos"] = ergebnis["jahr"], bool(ergebnis["info"] or ergebnis.get("wiki"))
                if not any(gehoert_zu(e, t) for t in ("8090", "2000", "indie")) and \
                        sum(1 for x in lager if x.get("jahr") and not any(gehoert_zu(x, t) for t in ("8090", "2000", "indie"))) > 30:
                    loesche(e)
                    continue
                sichere_lager()
                if neu:
                    print("Gespeichert: %s (%d Lieder im Vorrat)" % (e["sender"], len(lager)), flush=True)
            elif kennung_von(lied) in ohne_jahr:
                loesche(e)
            time.sleep(2)


def merke_gespielt(lied):
    schon_gespielt.append(kennung_von(lied))
    del schon_gespielt[:-300]
    schreibe_datei("gespielt.json", schon_gespielt)


# ---------------- Englische Texte uebersetzt FredKI ----------------
dolmetscher = {"pause": 60, "pause_bis": 0.0, "unbrauchbar": set(), "lager_um": 0.0}


def mit_text(e):
    # Die Anzeige zeigt "wird uebersetzt" nur, wenn FredKI wirklich daran arbeiten kann
    text = "" if e["info"] else e.get("original")
    return {**e, "dolmetscht": bool(text) and text not in dolmetscher["unbrauchbar"]
            and time.monotonic() >= dolmetscher["pause_bis"] and bool(fredki.zugang())}


def zu_uebersetzen():
    # Zuerst das Lied, um das es gerade geht, danach in Ruhe der Vorrat -> (Kennung, Text)
    def offen(e):
        text = e and not e["info"] and e.get("original")
        return text if text and text not in dolmetscher["unbrauchbar"] else None
    l, lied = zustand["loesung"], aktuell["lied"]
    if offen(l):
        return kennung_von((l["interpret"], l["titel"])), offen(l)
    if lied and offen(wissen.get(kennung_von(lied))):
        return kennung_von(lied), offen(wissen[kennung_von(lied)])
    if time.monotonic() - dolmetscher["lager_um"] > 5:
        dolmetscher["lager_um"] = time.monotonic()
        with lager_sperre:
            kennungen = [kennung_von((e["interpret"], e["titel"])) for e in lager]
        for k in kennungen:
            if offen(wissen.get(k)):
                return k, offen(wissen[k])
    return None


def dolmetsche(kennung, text):
    try:
        deutsch = fredki.uebersetze(text)
        dolmetscher["pause"] = 60
        if not deutsch:
            dolmetscher["unbrauchbar"].add(text)
    except fredki.Fehler as fehler:
        deutsch = ""
        dolmetscher["pause_bis"] = time.monotonic() + dolmetscher["pause"]
        print("Uebersetzung: %s Naechster Versuch in %d s" % (fehler, dolmetscher["pause"]), flush=True)
        dolmetscher["pause"] = min(900, dolmetscher["pause"] * 2)
    neu = {"info": deutsch, "uebersetzt": True, "original": None} if deutsch else {}
    if deutsch:
        with lied_sperren.setdefault(kennung, threading.Lock()):
            e = wissen.get(kennung)
            if e and e.get("original") == text:
                wissen[kennung] = {**e, **neu}
    with sperre:
        l = zustand["loesung"]
        if l and l.get("original") == text:
            zustand["loesung"] = {**l, **neu, "dolmetscht": False}


def uebersetze_texte():
    while True:
        time.sleep(0.5)
        try:
            if time.monotonic() < dolmetscher["pause_bis"]:
                continue
            if not fredki.zugang():
                time.sleep(5)
                continue
            aufgabe = zu_uebersetzen()
            if aufgabe:
                dolmetsche(*aufgabe)
        except Exception as fehler:
            print("Uebersetzung:", type(fehler).__name__, fehler, flush=True)
            time.sleep(10)


# ---------------- Wiedergabe mit mpv ----------------
class Spieler:
    def __init__(self):
        self.prozess = None

    def starte(self):
        if self.prozess and self.prozess.poll() is None:
            return
        if os.path.exists(SOCKEL):
            os.remove(SOCKEL)
        self.prozess = subprocess.Popen([
            "mpv", "--idle", "--no-config", "--no-video", "--no-terminal", AUSGABE,
            "--input-ipc-server=" + SOCKEL, "--mute=yes", "--volume=%d" % zustand["lautstaerke"],
            "--network-timeout=8", "--keep-open=yes", "--demuxer-lavf-analyzeduration=0.4", "--demuxer-lavf-probesize=32768", "--cache=yes", "--demuxer-max-bytes=16MiB"])
        for _ in range(100):
            if os.path.exists(SOCKEL):
                return
            time.sleep(0.1)
        raise RuntimeError("mpv startet nicht")

    def frage(self, *befehl):
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.settimeout(3)
                s.connect(SOCKEL)
                s.sendall(json.dumps({"command": list(befehl), "request_id": 7}).encode() + b"\n")
                for zeile in s.makefile("r", encoding="utf-8", errors="replace"):
                    antwort = json.loads(zeile)
                    if antwort.get("request_id") == 7:
                        return antwort.get("data")
        except (OSError, ValueError):
            pass
        return None

    def beende(self):
        if self.prozess and self.prozess.poll() is None:
            self.prozess.terminate()
            try:
                self.prozess.wait(3)
            except subprocess.TimeoutExpired:
                self.prozess.kill()
        self.prozess = None


spieler = Spieler()
laut_sperre = threading.Lock()


def aendere_lautstaerke(schritt):
    # Sofort und nicht ueber die Warteschlange, sonst braeche Drehen die Liedsuche ab
    with laut_sperre:
        neu = max(0, min(100, zustand["lautstaerke"] + schritt))
        setze(lautstaerke=neu)
        spieler.frage("set_property", "volume", neu)


def schneide(dauer=None):
    # Aufnahmen: Anfang und Ende weglassen, weich ein- und ausblenden. Radio: unveraendert
    if dauer:
        ende = dauer - ENDE_WEG
        filter_ = "lavfi=[afade=t=in:st=%d:d=1.5,afade=t=out:st=%d:d=3]" % (ANFANG_WEG, ende - 3)
        werte = str(ANFANG_WEG), str(ende), filter_
    else:
        werte = "none", "none", ""
    for name, wert in zip(("start", "end", "af"), werte):
        spieler.frage("set_property", name, wert)


aktuell = {"tag": None, "sender": "", "lied": None, "aufnahme": None, "karte": None}
zuletzt = []
gespielt = []


def spotify_pause():
    try:
        urllib.request.urlopen(urllib.request.Request(SPOTIFY + "/player/pause", method="POST", data=b""), timeout=3)
    except OSError:
        pass


def raeume_auf():
    # Eine gespielte Aufnahme wird geloescht, damit neue nachkommen
    if aktuell["aufnahme"]:
        spieler.frage("stop")
        loesche(aktuell["aufnahme"])
        aktuell["aufnahme"] = None
    aktuell["karte"] = None


# ---------------- Quizkarten mit eigenen Musikdateien ----------------
def warte_auf_karte(hinweis=""):
    raeume_auf()
    spieler.frage("stop")
    aktuell.update(tag=None, lied=None)
    setze(phase="karte", sender="", rubrik="Quizkarten", loesung=None, laeuft=False, hinweis=hinweis)


def spiele_karte(nummer):
    lied = lieder.finde(nummer)
    if not lied:
        print("Karte %s: kein Lied in lieder.csv oder Datei fehlt" % nummer, flush=True)
        warte_auf_karte("Zu Karte %s fehlt das Lied" % nummer[:6])
        return
    spotify_pause()
    spieler.starte()
    raeume_auf()
    schneide()
    aktuell.update(tag=None, lied=(lied["interpret"], lied["titel"]), karte=lied, sender="")
    spieler.frage("loadfile", lied["pfad"], "replace")
    ende = time.monotonic() + 8
    while time.monotonic() < ende:
        if spieler.frage("get_property", "path") == lied["pfad"] and spieler.frage("get_property", "time-pos") is not None:
            break
        time.sleep(0.05)
    else:
        print("Karte %s: Datei laesst sich nicht abspielen" % nummer, flush=True)
        warte_auf_karte("Karte %s lässt sich nicht abspielen" % nummer[:6])
        return
    spieler.frage("set_property", "pause", False)
    spieler.frage("set_property", "mute", False)
    setze(phase="spielt", sender="Karte %d" % int(nummer), rubrik="Quizkarten", loesung=None, laeuft=True, hinweis="")
    print("Karte", nummer, flush=True)


def loese_karte(karte):
    # Titel und Jahr stehen in der Liste, nur der kurze Text kommt aus dem Internet
    loesung = {"interpret": karte["interpret"], "titel": karte["titel"], "jahr": karte["jahr"], "info": "", "sucht": False}
    setze(loesung=loesung, phase="aufgeloest", laeuft=False)

    def text_dazu():
        try:
            fund = schlage_nach(karte["interpret"], karte["titel"], True)
        except Exception as fehler:
            print("Text zum Lied:", fehler, flush=True)
            return
        if zustand["phase"] == "aufgeloest" and aktuell["karte"] is karte:
            setze(loesung=mit_text({**loesung, **{k: fund.get(k) for k in ("original", "uebersetzt")}, "info": fund["info"]}))
    threading.Thread(target=text_dazu, daemon=True).start()


def spiele_aufnahme(tag):
    auswahl = gespeicherte(tag)
    random.shuffle(auswahl)
    # Wenn moeglich nicht zweimal derselbe Interpret oder Sender hintereinander
    auswahl.sort(key=lambda e: (e["interpret"] in [l[0] for l in gespielt[-5:]], e["sender"] in zuletzt[-1:]))
    for e in auswahl[:3]:
        schneide(e["dauer"])
        spieler.frage("loadfile", os.path.join(LAGER, e["datei"]), "replace")
        ende = time.monotonic() + 5
        while time.monotonic() < ende:
            time.sleep(0.05)
            if spieler.frage("get_property", "path") == os.path.join(LAGER, e["datei"]) \
                    and spieler.frage("get_property", "time-pos") is not None:
                e["gespielt"] = True
                lied = (e["interpret"], e["titel"])
                aktuell.update(sender=e["sender"], lied=lied, aufnahme=e)
                gespielt.append(lied)
                del gespielt[:-60]
                zuletzt.append(e["sender"])
                spieler.frage("set_property", "mute", False)
                setze(phase="spielt", sender=e["sender"], laeuft=True)
                merke_gespielt(lied)
                sichere_lager()
                return True
        loesche(e)                  # Datei laesst sich nicht abspielen
    return False


def suche_lied(tag):
    wecke(tag)
    setze(phase="suche", sender="", rubrik=RUBRIKEN[tag][0], loesung=None, laeuft=False)
    aktuell.update(tag=tag, lied=None)
    beginn = time.monotonic()
    spotify_pause()
    spieler.starte()
    raeume_auf()
    spieler.frage("set_property", "mute", True)
    spieler.frage("set_property", "pause", False)
    if spiele_aufnahme(tag):
        print("Spielt nach %.1f s: %s (Aufnahme)" % (time.monotonic() - beginn, aktuell["sender"]), flush=True)
        return
    schneide()
    ende_suche = beginn + 60
    while time.monotonic() < ende_suche and befehle.empty():
        auswahl = fertige(tag)
        geduld = 0.5 if RUBRIKEN[tag][2] == 1900 else 5
        if not auswahl and time.monotonic() - beginn > geduld:
            auswahl = frische(tag)  # lieber spielen, das Jahr folgt gleich
        if not auswahl:
            time.sleep(0.1)
            continue
        # Moeglichst ein anderer Sender als zuletzt, dann der frischeste
        wahl = max(auswahl, key=lambda v: (v["sender"] not in zuletzt[-3:], v["zeit"]))
        with vorrat_sperre:
            vorrat[tag] = [v for v in vorrat[tag] if v["url"] != wahl["url"]]
        spieler.frage("loadfile", wahl["url"], "replace")
        ende = time.monotonic() + WARTEN_AUF_TITEL
        lied = None
        while time.monotonic() < ende and befehle.empty():
            time.sleep(0.2)
            if spieler.frage("get_property", "path") != wahl["url"]:
                continue
            text = spieler.frage("get_property", "metadata/by-key/icy-title")
            if text:
                lied = teile(text, wahl["sender"])
                break
        if not lied or lied in gespielt:
            continue
        if wahl["geprueft"] and lied != wahl["lied"] and not passt(tag, schlage_nach(*lied)):
            continue                # inzwischen laeuft dort etwas Unpassendes
        aktuell.update(sender=wahl["sender"], lied=lied)
        zuletzt.append(wahl["sender"])
        gespielt.append(lied)
        del gespielt[:-60]
        spieler.frage("set_property", "mute", False)
        setze(phase="spielt", sender=wahl["sender"], laeuft=True)
        print("Spielt nach %.1f s: %s%s" % (time.monotonic() - beginn, wahl["sender"],
                                            "" if wahl["geprueft"] else " (Jahr folgt)"), flush=True)
        merke_gespielt(lied)
        threading.Thread(target=schlage_nach, args=(*lied, True), daemon=True).start()
        return
    if befehle.empty():
        spieler.frage("stop")
        setze(phase="nichts")


def folge_titel():
    # Wechselt im Radio das Lied, gilt das neue
    if not zustand["laeuft"]:
        return
    if spieler.frage("get_property", "eof-reached"):        # Lied ist zu Ende
        setze(laeuft=False, phase="gestoppt" if zustand["phase"] == "spielt" else zustand["phase"])
        return
    if aktuell["aufnahme"] or aktuell["karte"]:
        return
    text = spieler.frage("get_property", "metadata/by-key/icy-title")
    neu = teile(text, aktuell["sender"]) if text else None
    if zustand["phase"] == "aufgeloest":
        if text and neu != aktuell["lied"]:     # naechstes Lied beginnt: anhalten
            spieler.frage("set_property", "pause", True)
            setze(laeuft=False)
        return
    if neu and neu != aktuell["lied"]:
        aktuell["lied"] = neu
        gespielt.append(neu)
        threading.Thread(target=schlage_nach, args=(*neu, True), daemon=True).start()


# ---------------- Internetradio einfach hoeren ----------------
hoeren = {"geladen": 0.0, "ton_seit": None}


def lade_radio():
    spieler.starte()
    schneide()
    spieler.frage("loadfile", zustand["adresse"], "replace")
    spieler.frage("set_property", "pause", False)
    spieler.frage("set_property", "mute", False)
    hoeren.update(geladen=time.monotonic(), ton_seit=None)


def hoere_radio(wert):
    name, adresse = json.loads(wert)
    if not re.match(r"https?://", adresse):
        return
    spotify_pause()
    raeume_auf()
    aktuell.update(tag=None, lied=None)
    setze(phase="hoeren", sender=str(name)[:80], adresse=adresse, titel="", rubrik="", loesung=None,
          laeuft=True, stoerung=False)
    lade_radio()
    print("Internetradio:", name, flush=True)


def pflege_radio():
    # Titel anzeigen und nach einem Abriss neu verbinden
    if not zustand["laeuft"]:
        return
    seit = time.monotonic() - hoeren["geladen"]
    spielt = spieler.frage("get_property", "path") == zustand["adresse"] \
        and spieler.frage("get_property", "time-pos") is not None and not spieler.frage("get_property", "eof-reached") \
        and not spieler.frage("get_property", "paused-for-cache")
    if spielt:
        text = str(spieler.frage("get_property", "metadata/by-key/icy-title") or "").strip(" -")
        hoeren["ton_seit"] = time.monotonic()
        setze(titel=text[:120], stoerung=False)
    elif time.monotonic() - max(hoeren["geladen"], hoeren["ton_seit"] or 0) > 12:
        setze(stoerung=True, titel="")
        if seit > 12:
            lade_radio()


def reiche_nach(lied):
    # Bei ueberlasteter Datenbank bis zu 40 Sekunden weiter versuchen
    ende = time.monotonic() + 40
    while True:
        ergebnis = dict(schlage_nach(*lied, True))
        fertig = bool(ergebnis["jahr"]) or time.monotonic() > ende or glatt(lied[0]) + "|" + glatt(lied[1]) in ohne_jahr
        ergebnis["sucht"] = not fertig
        if zustand["phase"] != "aufgeloest" or aktuell["lied"] != lied:
            return
        setze(loesung=mit_text(ergebnis))
        if fertig:
            return
        time.sleep(2)


def fuehre_aus(befehl):
    art, _, wert = befehl.partition(":")
    phase = zustand["phase"]
    wert = ALTE_CODES.get(wert, wert)
    if art == "radio" and wert in RUBRIKEN:
        suche_lied(wert)
    elif art == "hoeren":
        hoere_radio(wert)
    elif art == "pause" and phase == "hoeren":
        # Live-Sendung: anhalten heisst trennen, danach geht es live weiter
        if zustand["laeuft"]:
            spieler.frage("stop")
            setze(laeuft=False, titel="", stoerung=False)
        else:
            spotify_pause()
            setze(laeuft=True)
            lade_radio()
    elif art == "lied" and wert.isdigit():
        spiele_karte(wert)
    elif art == "weiter" and aktuell["karte"]:
        warte_auf_karte()
    elif art == "weiter" and aktuell["tag"]:
        suche_lied(aktuell["tag"])
    elif art == "pause" and phase in ("aufgeloest", "gestoppt") and spieler.frage("get_property", "eof-reached"):
        spieler.frage("seek", ANFANG_WEG if aktuell["aufnahme"] else 0, "absolute")                # zu Ende: noch einmal von vorn
        spieler.frage("set_property", "pause", False)
        setze(laeuft=True, phase="spielt" if phase == "gestoppt" else phase)
    elif art == "pause" and phase == "aufgeloest":
        # Loesung bleibt stehen, das Lied laeuft weiter oder haelt an
        laeuft = not zustand["laeuft"]
        spieler.frage("set_property", "pause", not laeuft)
        setze(laeuft=laeuft)
    elif art == "pause" and phase in ("spielt", "gestoppt"):
        if phase == "spielt":
            folge_titel()
        spieler.frage("set_property", "pause", phase == "spielt")
        setze(phase="gestoppt" if phase == "spielt" else "spielt", laeuft=phase != "spielt")
    elif art == "aufloesung" and phase in ("spielt", "gestoppt"):
        folge_titel()
        spieler.frage("set_property", "pause", True)
        if aktuell["karte"]:
            loese_karte(aktuell["karte"])
            return
        interpret, song = lied = aktuell["lied"]
        # Titel sofort zeigen, Jahr und Text notfalls nachreichen
        bekannt = wissen.get(glatt(interpret) + "|" + glatt(song)) or {
            "interpret": interpret, "titel": song, "jahr": None, "info": "", "sucht": True}
        setze(loesung=mit_text(bekannt), phase="aufgeloest", laeuft=False)
        threading.Thread(target=reiche_nach, args=(lied,), daemon=True).start()
    elif art == "stopp":
        spieler.frage("stop")
        raeume_auf()
        setze(phase="bereit", sender="", loesung=None, laeuft=False)
    elif art == "aus":
        setze(phase="aus", loesung=None, laeuft=False)
        spieler.beende()
        spotify_pause()
        subprocess.run(["timeout", "4", "aplay", "-q", "-D", "alpha", os.path.join(ORDNER, "ton_aus.wav")], check=False)
        time.sleep(1)               # Display zeigt noch den Hinweis
        if subprocess.run(["sudo", "-n", "/usr/bin/systemctl", "poweroff"], check=False).returncode:
            print("Ausschalten nicht erlaubt", flush=True)
            setze(phase="bereit")


def arbeite():
    try:
        spieler.starte()            # schon beim Einschalten bereitstellen
    except Exception as fehler:
        print("mpv:", fehler, flush=True)
    while True:
        try:
            fuehre_aus(befehle.get(timeout=2))
        except queue.Empty:
            try:
                pflege_radio() if zustand["phase"] == "hoeren" else folge_titel()
            except Exception as fehler:
                print("Fehler:", fehler, flush=True)
        except Exception as fehler:
            print("Fehler:", fehler, flush=True)
            setze(phase="nichts")


# ---------------- Webseite ----------------
SEITE = """<!DOCTYPE html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Radio-Quiz</title><style>
*{box-sizing:border-box}body{margin:0;min-height:100vh;background:#fff;color:#000;
font-family:system-ui,sans-serif;display:flex;flex-direction:column;align-items:center;padding:20px;text-align:center}
main{flex:1;display:flex;flex-direction:column;justify-content:center;max-width:800px;width:100%}
#klein{color:#000;font-size:1.1rem;min-height:1.5em}#gross{font-size:clamp(3rem,16vw,7.5rem);font-weight:800;color:#000;line-height:1.1;margin:.1em 0}
#titel{font-size:clamp(1.5rem,6vw,2.8rem);font-weight:700}#wer{font-size:clamp(1.2rem,4.5vw,2rem)}
#info{color:#000;font-size:1.3rem;line-height:1.45;margin:18px auto;max-width:640px}
.r{display:flex;flex-wrap:wrap;gap:10px;justify-content:center;margin:8px 0;width:100%;max-width:640px}
button{flex:1 1 120px;min-height:58px;border:3px solid #000;border-radius:12px;background:#fff;color:#000;font:600 1.1rem system-ui,sans-serif;cursor:pointer}
button.h{background:#e4e4e4}button:disabled{opacity:.35}button:focus-visible{outline:4px solid #1a66ff}</style></head><body>
<main><div id="klein"></div><div id="gross">?</div><div id="titel"></div><div id="wer"></div><div id="info"></div></main>
<div class="r"><button class="h" id="p" data-b="pause">Stopp</button><button class="h" id="a" data-b="aufloesung">Auflösung</button><button class="h" id="w" data-b="weiter">Nächstes Lied</button></div>
<div class="r" id="jahre"></div>
<div class="r"><button data-b="leiser">Leiser</button><button data-b="lauter">Lauter</button><button data-b="stopp">Menü</button><button id="aus">Ausschalten</button></div>
<script>
const J=__JAHRE__,$=i=>document.getElementById(i);
for(const k in J){const b=document.createElement('button');b.textContent=J[k];b.dataset.b='radio:'+k;b.style.flexBasis='40%';$('jahre').append(b)}
document.querySelectorAll('button[data-b]').forEach(b=>b.onclick=()=>fetch('/befehl/'+b.dataset.b,{method:'POST'}).then(zeig));
$('aus').onclick=()=>{if(confirm('Musikbox wirklich ausschalten?'))fetch('/befehl/aus',{method:'POST'}).then(zeig)};
const T={aus:['Die Musikbox schaltet sich aus. Strom erst trennen, wenn die grüne Lampe aus ist.','-'],bereit:['Wählt eine Rubrik','♪'],suche:['Suche ein Lied ...','...'],spielt:['Wer singt? Wie heißt das Lied? Welches Jahr?','?'],
gestoppt:['Gestoppt - jetzt raten!','?'],hoeren:['Internetradio','♪'],karte:['Nächste Karte zeigen','?'],nachschlagen:['Einen Moment ...','...'],nichts:['Kein passendes Lied gefunden. Bitte noch einmal versuchen.','-']};
async function zeig(){let z;try{z=await(await fetch('/zustand')).json()}catch(e){$('klein').textContent='Keine Verbindung zur Musikbox';return}
const l=z.loesung,t=T[z.phase]||['',''];$('gross').textContent=l?(l.jahr||(l.sucht?'...':'Jahr unbekannt')):t[1];
$('klein').textContent=l?(z.rubrik=='Quizkarten'?'':'Sender: ')+z.sender:z.phase=='karte'&&z.hinweis?z.hinweis:t[0]+(z.phase=='bereit'?' ('+z.vorrat+' Lieder vorbereitet)':z.sender?' | '+z.sender:'');
$('titel').textContent=l?l.titel:z.phase=='hoeren'?z.titel:'';$('wer').textContent=l?l.interpret:'';$('info').textContent=l&&l.info?l.info+(l.uebersetzt?' (Wikipedia, übersetzt von FredKI)':' (Wikipedia)'):l&&l.dolmetscht?'FredKI übersetzt den Text ...':'';
const s=z.phase=='spielt'||z.phase=='gestoppt';$('a').disabled=!s;$('w').textContent=z.rubrik=='Quizkarten'?'Nächste Karte':'Nächstes Lied';$('p').disabled=!s&&!l&&z.phase!='hoeren';$('p').textContent=z.laeuft?'Stopp':'Weiterhören';
$('w').disabled=!z.rubrik||z.phase=='karte'||z.phase=='hoeren'||z.phase=='suche'}
zeig();setInterval(zeig,1000)</script></body></html>"""


class Web(BaseHTTPRequestHandler):
    def antworte(self, code, typ, text):
        daten = text.encode()
        self.send_response(code)
        self.send_header("Content-Type", typ + "; charset=utf-8")
        self.send_header("Content-Length", str(len(daten)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(daten)

    def do_GET(self):
        if self.path == "/zustand":
            with sperre:
                self.antworte(200, "application/json", json.dumps(zustand))
        elif self.path == "/":
            wecke()
            self.antworte(200, "text/html", SEITE.replace("__JAHRE__", json.dumps({k: v[0] for k, v in RUBRIKEN.items()})))
        else:
            self.antworte(404, "text/plain", "nicht gefunden")

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        befehl = urllib.parse.unquote(self.path.removeprefix("/befehl/"))
        # 409 = Quiz laeuft nicht, dann gilt die Pause fuer Spotify
        if befehl == "pause" and zustand["phase"] not in ("spielt", "gestoppt", "aufgeloest", "hoeren"):
            self.antworte(409, "text/plain", "Quiz laeuft nicht")
            return
        art, _, wert = befehl.partition(":")
        if art in ("lauter", "leiser"):
            schritt = int(wert) if wert.isdigit() else 5
            aendere_lautstaerke(schritt if art == "lauter" else -schritt)
        else:
            befehle.put(befehl)
        self.antworte(200, "text/plain", "ok")

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    threading.Thread(target=arbeite, daemon=True).start()
    threading.Thread(target=fuelle_vorrat, daemon=True).start()
    threading.Thread(target=uebersetze_texte, daemon=True).start()
    if AUFNEHMEN:
        oeffne_lager()
        threading.Thread(target=beschrifte, daemon=True).start()
        for _ in range(REKORDER):
            threading.Thread(target=rekorder, daemon=True).start()
    print("Radio-Quiz bereit auf Port", PORT, flush=True)
    try:
        ThreadingHTTPServer(("0.0.0.0", PORT), Web).serve_forever()
    finally:
        spieler.beende()
