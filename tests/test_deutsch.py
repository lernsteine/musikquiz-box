"""Prüft, dass die Texte zu den Liedern immer deutsch sind. Wikipedia und FredKI sind nachgebaut. Dauert etwa 10 Sekunden.

Aufruf: python3 tests/test_deutsch.py
"""
import json
import os
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.environ.get("BOX_ORDNER", os.path.join(HIER, "..", "box")))
os.environ["NO_PROXY"] = "127.0.0.1"
import fredki
import quiz

EN = '"Testsong" is a song by the English band Testband that was released in 1984 and reached the top of the charts. ...'
DE = "„Testsong“ ist ein Lied der englischen Band Testband, das 1984 erschien und die Spitze der Charts erreichte."
fk = {"antwort": DE, "status": 200, "rufe": 0}


class FredKI(BaseHTTPRequestHandler):
    def do_POST(self):
        auftrag = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert "Übersetze" in auftrag["messages"][0]["content"]
        fk["rufe"] += 1
        time.sleep(0.5)
        daten = json.dumps({"choices": [{"message": {"content": fk["antwort"]}}]}).encode()
        self.send_response(fk["status"])
        self.send_header("Content-Length", str(len(daten)))
        self.end_headers()
        self.wfile.write(daten)

    def log_message(self, *args):
        pass


def ok(text, bedingung):
    assert bedingung, "FALSCH: " + text
    print("OK   ", text)


def warte(bedingung):
    ende = time.monotonic() + 6
    while time.monotonic() < ende and not bedingung():
        time.sleep(0.05)
    return bedingung()


server = ThreadingHTTPServer(("127.0.0.1", 0), FredKI)
threading.Thread(target=server.serve_forever, daemon=True).start()
ordner = tempfile.TemporaryDirectory()
fredki.ZUGANG = ordner.name + "/fredki.json"


def verbinde():
    with open(fredki.ZUGANG, "w") as f:
        json.dump({"basis": "http://127.0.0.1:%d/chat/api" % server.server_port, "agent": "x", "schluessel": "nur-ein-test"}, f)


# Wikipedia: deutsche Suche leer, englischer Treffer mit und ohne deutschen Artikel
links = {}


def wiki(url):
    if "generator=search" in url and "//en." in url:
        return {"query": {"pages": {"1": {"title": "Testsong (song)", "index": 1, "extract": EN[:-4], **links}}}}
    if "titles=" in url:
        assert "//de." in url
        return {"query": {"pages": {"2": {"title": "Testsong", "extract": DE}}}}
    return {}


quiz.wiki_quelle.hole = wiki
quiz.mb_quelle.hole = lambda url: {"recordings": [{"score": 100, "first-release-date": "1984-01-01"}]}

ok("Sprache erkannt", fredki.ist_deutsch(DE) and not fredki.ist_deutsch(EN))
links["langlinks"] = [{"lang": "de", "*": "Testsong"}]
ok("deutscher Artikel über den Verweis", quiz.wikipedia("Testband", "Testsong") == ("1984", DE))
links.clear()
ok("alter englischer Text wird zurückgestellt", quiz.trage_ein({"info": EN}, EN) == {"info": "", "original": EN})

lied = ("Testband", "Testsong")
threading.Thread(target=quiz.uebersetze_texte, daemon=True).start()
quiz.aktuell["lied"] = lied


def loese():
    quiz.setze(loesung=quiz.mit_text(quiz.schlage_nach(*lied, True)), phase="aufgeloest")
    return quiz.zustand["loesung"]


l = loese()
ok("ohne FredKI kein englischer Text", l["info"] == "" and l["jahr"] == "1984" and not l["dolmetscht"])
quiz.setze(loesung=None)
verbinde()
ok("wird schon beim Raten übersetzt", warte(lambda: quiz.wissen[quiz.kennung_von(lied)]["info"] == DE))
l = loese()
ok("Auflösung zeigt den deutschen Text", l["info"] == DE and l["uebersetzt"] and fk["rufe"] == 1)

quiz.wissen.clear()
l = loese()
ok("Hinweis, solange übersetzt wird", l["dolmetscht"] and l["info"] == "")
ok("Text kommt von allein nach", warte(lambda: quiz.zustand["loesung"]["info"] == DE) and not quiz.zustand["loesung"]["dolmetscht"])

for name, antwort in (("englische Antwort", EN), ("falsches Jahr", DE.replace("1984", "1987")), ("Hüllen-Antwort", '{"titel": ""}')):
    quiz.wissen.clear()
    quiz.dolmetscher["unbrauchbar"].clear()
    fk["antwort"] = antwort
    loese()
    ok(name + " wird verworfen", warte(lambda: not quiz.zustand["loesung"]["dolmetscht"]) and quiz.zustand["loesung"]["info"] == "")

quiz.wissen.clear()
quiz.dolmetscher["unbrauchbar"].clear()
fk.update(antwort=DE, status=500)
loese()
ok("FredKI gestört: Hinweis verschwindet, kein Englisch", warte(lambda: not quiz.zustand["loesung"]["dolmetscht"]) and quiz.zustand["loesung"]["info"] == "")
fk["status"] = 200
quiz.dolmetscher["pause_bis"] = 0
ok("danach neuer Versuch", warte(lambda: quiz.zustand["loesung"]["info"] == DE))

quiz.setze(loesung=None)
quiz.aktuell["lied"] = None
quiz.wissen.clear()
quiz.wissen[quiz.kennung_von(lied)] = {"interpret": lied[0], "titel": lied[1], "jahr": "1984", "info": "", "original": EN}
quiz.lager.append({"interpret": lied[0], "titel": lied[1]})
quiz.dolmetscher["lager_um"] = 0
ok("gespeicherter Vorrat wird nach und nach übersetzt, gekürzt bleibt gekürzt",
   warte(lambda: quiz.wissen[quiz.kennung_von(lied)]["info"] == DE[:-1] + " ..."))
print("Alles in Ordnung")
os._exit(0)
