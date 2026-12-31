# Musikquiz-Box - weitere Bildschirmschoner: U-Boote, Wale, Segelboote, Mars, Blumenwiese
# Gleiche Technik wie das Aquarium: ein fester Hintergrund, neu gezeichnet wird nur, was sich bewegt
import math
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import aquarium
from aquarium import B, H, NACHT, Stempel, Tier, blase, farbe, fisch, pflanze, verlauf

EINS = np.ones(3, np.float32)


def misch(a, b, t):
    return tuple(int(v) for v in farbe(a) * (1 - t) + farbe(b) * t)


def glatt(punkte, zu=True, fein=8):
    # Weiche Kurve durch die Punkte
    n, aus = len(punkte), []
    for i in range(n if zu else n - 1):
        p = [punkte[(i + k) % n] if zu else punkte[max(0, min(n - 1, i + k))] for k in (-1, 0, 1, 2)]
        for j in range(fein):
            t = j / fein
            aus.append(tuple(0.5 * (2 * p[1][a] + (p[2][a] - p[0][a]) * t + (2 * p[0][a] - 5 * p[1][a] + 4 * p[2][a] - p[3][a]) * t * t
                                    + (3 * p[1][a] - p[0][a] - 3 * p[2][a] + p[3][a]) * t ** 3) for a in (0, 1)))
    return aus if zu else aus + [punkte[-1]]


class Blatt:
    # Zeichnet mehrfach groesser und verkleinert am Ende, damit die Raender glatt sind
    def __init__(self, b, h, x=4, bild=None):
        self.b, self.h, self.x = b, h, x
        self.bild = bild.resize((b * x, h * x)) if bild else Image.new("RGBA", (b * x, h * x), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.bild)

    def vieleck(self, punkte, f):
        self.d.polygon([(a * self.x, b * self.x) for a, b in punkte], fill=f)

    def oval(self, x, y, rx, ry, f=None, rand=None, dick=1.0):
        self.d.ellipse([w * self.x for w in (x - rx, y - ry, x + rx, y + ry)], fill=f, outline=rand, width=max(1, int(dick * self.x)))

    def linie(self, punkte, f, dick=1.0):
        self.d.line([(a * self.x, b * self.x) for a, b in punkte], fill=f, width=max(1, int(dick * self.x)), joint="curve")

    def kasten(self, x0, y0, x1, y1, f, rund=0):
        self.d.rounded_rectangle([w * self.x for w in (x0, y0, x1, y1)], rund * self.x, fill=f)

    def koerper(self, punkte, oben, unten):
        # Form mit Farbverlauf von oben nach unten
        y0, y1 = max(0, int(min(p[1] for p in punkte) * self.x)), min(self.h * self.x, int(max(p[1] for p in punkte) * self.x) + 1)
        form = Image.new("L", self.bild.size, 0)
        ImageDraw.Draw(form).polygon([(a * self.x, b * self.x) for a, b in punkte], fill=255)
        self.bild.paste(verlauf(self.bild.width, y1 - y0, oben, unten), (0, y0), form.crop((0, y0, self.bild.width, y1)))

    def fertig(self, drehen=0.0):
        bild = self.bild.rotate(drehen, Image.BICUBIC) if drehen else self.bild
        return bild.resize((self.b, self.h), Image.LANCZOS)


def strahlen(bild, liste, unten):
    licht = Image.new("L", (B, H), 0)
    d = ImageDraw.Draw(licht)
    for x, w, hell in liste:
        d.polygon([(x, 0), (x + w, 0), (x + w * 2 - 70, unten), (x - 95, unten)], fill=hell)
    a = np.asarray(licht.filter(ImageFilter.GaussianBlur(9)), np.float32) * np.linspace(1, 0.05, H)[:, None]
    bild.paste(Image.new("RGB", (B, H), "#ffffff"), (0, 0), Image.fromarray(a.astype(np.uint8), "L"))


def sterne(bild, zufall, anzahl, unten):
    d = ImageDraw.Draw(bild)
    for _ in range(anzahl):
        x, y, h = zufall.randrange(B), zufall.randrange(unten), zufall.randint(110, 235)
        d.point((x, y), fill=(h, h, min(255, h + 15)))
        if h > 215:
            d.point([(x + 1, y), (x, y + 1), (x + 1, y + 1)], fill=(h - 60, h - 60, h - 40))


def mond(bild, x, y, r):
    schein = Image.new("L", (B, H), 0)
    ImageDraw.Draw(schein).ellipse((x - r * 2.2, y - r * 2.2, x + r * 2.2, y + r * 2.2), fill=60)
    bild.paste(Image.new("RGB", (B, H), "#cfdcf5"), (0, 0), schein.filter(ImageFilter.GaussianBlur(r * 0.7)))
    m = Blatt(2 * r + 4, 2 * r + 4)
    m.oval(r + 2, r + 2, r, r, "#eef0e2")
    for dx, dy, k in ((-0.3, -0.25, 0.2), (0.3, 0.15, 0.26), (-0.15, 0.45, 0.14), (0.35, -0.45, 0.12)):
        m.oval(r + 2 + dx * r, r + 2 + dy * r, k * r, k * r, "#d3d6c8")
    m = m.fertig()
    bild.paste(m, (x - r - 2, y - r - 2), m)


def wolke(b, h, saat):
    zufall, w = random.Random(saat), Blatt(b, h, 3)
    for k in range(9):
        t = (k + 0.5) / 9
        r = h * (0.17 + 0.25 * math.sin(math.pi * t)) * zufall.uniform(0.85, 1.12)
        w.oval(b * (0.13 + 0.74 * t), h * 0.68 - r * 0.62, r * 1.15, r, "#ffffff")
    w.kasten(b * 0.10, h * 0.52, b * 0.90, h * 0.84, "#ffffff", h * 0.15)
    a = np.asarray(w.fertig().filter(ImageFilter.GaussianBlur(0.8)), np.float32).copy()
    a[..., :3] = 255 - np.linspace(0, 34, h)[:, None, None] * np.array((1.0, 0.8, 0.45))
    a[..., 3] *= 0.92
    return Image.fromarray(a.astype(np.uint8), "RGBA")


def schein(r, f, staerke=200):
    # Weicher Lichtfleck
    y, x = np.mgrid[-r:r + 1, -r:r + 1]
    a = np.clip(1 - np.hypot(x, y) / r, 0, 1) ** 1.8 * staerke
    return Image.fromarray(np.dstack([np.full(a.shape, v) for v in farbe(f)] + [a]).astype(np.uint8), "RGBA")


def setze_licht(bild, licht, x, y):
    # Aeltere Pillow-Fassungen moegen keine Stellen links oder ueber dem Bild
    bild.alpha_composite(licht.crop((max(0, -x), max(0, -y), licht.width, licht.height)), (max(0, x), max(0, y)))


class Gleiter(Tier):
    # Wendet nur ausserhalb des Bildes. rate: Bilder je Sekunde bei der Bewegung
    def __init__(self, bilder, tempo, y, zufall, von, bis, rate=4.0, wippen=3.0):
        super().__init__(bilder, tempo, y, zufall)
        self.von, self.bis, self.rate, self.wippen = von, bis, rate, wippen

    def bewege(self, dt):
        if (self.x < -self.b - 14 and self.nach < 0) or (self.x > B + 14 and self.nach > 0):
            self.nach = -self.nach
            self.v = self.nach * self.tempo
            self.y = self.ziel = self.zufall.uniform(self.von, self.bis)
        elif self.zufall.random() < dt / 9:
            self.ziel = self.zufall.uniform(self.von, self.bis)
        self.x += self.v * dt
        self.y += max(-5.0, min(5.0, self.ziel - self.y)) * dt
        self.takt += dt

    def lage(self):
        return self.bilder[self.v < 0][int(self.takt * self.rate) % len(self.bilder[0])], round(self.x), round(self.y + self.wippen * math.sin(self.takt * 0.9))


class Szene(aquarium.Aquarium):
    NACHTS = (0.46, 0.56, 0.76)

    def __init__(self, nacht=False, saat=None):
        self.zufall, self.nacht = random.Random(saat), nacht
        self.ton = np.array(self.NACHTS, np.float32) if nacht else EINS
        grund = Image.fromarray(np.rint(np.asarray(self.hintergrund(), np.float32) * self.ton).astype(np.uint8))
        self.lichter(grund)
        self.grund = np.array(grund)
        self.zeit, self.alt, self.neu = 0.0, [], []
        self.baue()
        self.bild = self.grund.copy()

    def lichter(self, grund):
        # Was abends von selbst leuchtet
        pass

    def st(self, bild, hell=False):
        return Stempel(bild, EINS if hell else self.ton)

    def leuchte(self, bild, stellen, f="#ffdf8c"):
        # Lampen und Fenster bleiben abends hell: erst abdunkeln, dann das Licht darauf
        if not self.nacht:
            return bild
        a = np.array(bild, np.float32)
        a[..., :3] *= self.ton
        bild = Image.fromarray(a.astype(np.uint8), "RGBA")
        for x, y, r in stellen:
            licht = schein(max(2, round(r * 1.9)), f, 255)
            setze_licht(bild, licht, round(x) - licht.width // 2, round(y) - licht.height // 2)
        a = np.array(bild, np.float32)      # das Abdunkeln kommt gleich noch einmal, hier vorher ausgleichen
        a[..., :3] /= self.ton
        return a

    def paar(self, bilder):
        return [self.st(b) for b in bilder], [self.st(np.asarray(b)[:, ::-1]) for b in bilder]

    def weiter(self, dt):
        dt = min(dt, 0.4)                   # nach einer Pause nicht springen
        self.zeit += dt
        for x0, y0, x1, y1 in self.alt:
            self.bild[y0:y1, x0:x1] = self.grund[y0:y1, x0:x1]
        alt, self.neu = self.alt, []
        self.schritt(dt)
        self.alt = self.neu
        return alt + self.neu


class Wasser(Szene):
    # Gemeinsames fuer alles unter Wasser: Blasen und ein kleiner Schwarm
    NACHTS = NACHT

    def unter_wasser(self, schwarm):
        self.blasen_bilder = [self.st(blase(r)) for r in (2, 3, 5)]
        self.blasen, self.naechste = [], 1.0
        self.leit = Tier(self.paar([fisch("neon", 0.9, s) for s in aquarium.SCHLAEGE]), 40, 90, self.zufall)
        self.schwarm = [(self.zufall.uniform(-24, 24) - 30 * (i % 3), (i - schwarm // 2) * 9, self.zufall.uniform(0, 4)) for i in range(schwarm)]

    def zeichne_schwarm(self, dt):
        self.leit.bewege(dt)
        links = self.leit.v < 0
        for dx, dy, versatz in self.schwarm:
            t = self.zeit + versatz
            self.setze(self.leit.bilder[links][int(t * 7) % 4], round(self.leit.x + (-dx if links else dx) + 5 * math.sin(t * 0.9)), round(self.leit.y + dy + 4 * math.sin(t * 1.4)))

    def blubber(self, x, y, anzahl):
        self.blasen += [[x + self.zufall.uniform(-4, 4), y + 9 * k, self.zufall.randrange(3), self.zufall.uniform(0, 6)] for k in range(anzahl)]

    def zeichne_blasen(self, dt):
        for b in self.blasen:
            b[1] -= (26 + 7 * b[2]) * dt
            self.setze(self.blasen_bilder[b[2]], round(b[0] + 4 * math.sin(self.zeit * 2 + b[3])), round(b[1]))
        self.blasen = [b for b in self.blasen if b[1] > -14]


# ---------------- U-Boote ----------------
def uboot(laenge, oben, unten, streifen, schraube, licht):
    # Schaut nach rechts; schraube 0 bis 1: wie breit man die Schraube gerade sieht
    l, h = laenge, round(laenge * 0.56)
    s = Blatt(l, h)
    my, r = h * 0.66, l * 0.158
    dunkel = misch(unten, "#000000", 0.35)
    s.vieleck([(l * 0.20, my), (l * 0.06, my - r * 1.05), (l * 0.015, my - r * 1.05), (l * 0.06, my), (l * 0.015, my + r * 1.05), (l * 0.06, my + r * 1.05)], dunkel)
    s.oval(l * 0.035, my, l * 0.008 + l * 0.016 * schraube, r * 0.78, "#c9ced6")
    s.oval(l * 0.040, my, l * 0.016, l * 0.016, "#7d858f")
    # Turm und Sehrohr
    s.linie([(l * 0.60, my - r * 1.8), (l * 0.60, h * 0.07), (l * 0.655, h * 0.07)], dunkel, l * 0.022)
    s.oval(l * 0.665, h * 0.07, l * 0.014, l * 0.018, "#bfe9ff")
    s.koerper(glatt([(l * 0.42, my - r * 0.6), (l * 0.44, my - r * 1.75), (l * 0.50, my - r * 1.95), (l * 0.63, my - r * 1.95), (l * 0.68, my - r * 1.7), (l * 0.72, my - r * 0.6)]), oben, unten)
    # Rumpf
    rumpf = glatt([(l * 0.09, my), (l * 0.16, my - r * 0.62), (l * 0.32, my - r), (l * 0.62, my - r), (l * 0.86, my - r * 0.78), (l * 0.985, my), (l * 0.86, my + r * 0.78), (l * 0.62, my + r), (l * 0.32, my + r), (l * 0.16, my + r * 0.62)])
    s.koerper(rumpf, oben, unten)
    s.linie([(l * 0.17, my + r * 0.52), (l * 0.55, my + r * 0.66), (l * 0.91, my + r * 0.46)], streifen, l * 0.026)
    s.linie([(l * 0.30, my - r * 0.80), (l * 0.60, my - r * 0.80), (l * 0.80, my - r * 0.66)], misch(oben, "#ffffff", 0.6), l * 0.014)
    s.vieleck([(l * 0.40, my + r * 0.25), (l * 0.30, my + r * 0.52), (l * 0.44, my + r * 0.52), (l * 0.52, my + r * 0.25)], dunkel)
    for x in (0.34, 0.50, 0.66):
        s.oval(l * x, my - r * 0.16, l * 0.050, l * 0.050, misch(streifen, "#000000", 0.15))
        s.oval(l * x, my - r * 0.16, l * 0.036, l * 0.036, licht)
        s.oval(l * (x - 0.012), my - r * 0.16 - l * 0.012, l * 0.010, l * 0.010, "#ffffff")
    s.oval(l * 0.565, my - r * 1.42, l * 0.028, l * 0.028, licht)
    s.oval(l * 0.90, my - r * 0.10, l * 0.026, l * 0.034, "#fff6c8")
    return s.fertig()


def fenster(l):
    my, r = round(l * 0.56) * 0.66, l * 0.158
    return [(l * x, my - r * 0.16, l * 0.036) for x in (0.34, 0.50, 0.66)] + [(l * 0.565, my - r * 1.42, l * 0.028), (l * 0.90, my - r * 0.10, l * 0.03)]


def tauchkugel(gr, licht):
    # Forschungstauchboot mit Glaskuppel, eine Taucherin sitzt darin
    s, k = Blatt(gr, round(gr * 0.86)), gr / 70
    q = lambda p: [(a * k, b * k) for a, b in p]
    s.kasten(8 * k, 50 * k, 58 * k, 54 * k, "#59636e", 2 * k)
    for x in (18, 46):
        s.linie(q([(x, 40), (x - 2, 51)]), "#59636e", 2.4 * k)
    s.koerper(glatt(q([(6, 28), (14, 14), (34, 9), (52, 13), (58, 28), (52, 43), (32, 46), (13, 41)])), "#ffffff", "#aebccb")
    s.kasten(12 * k, 5 * k, 40 * k, 12 * k, "#e4572e", 3 * k)
    s.linie(q([(56, 42), (64, 46), (66, 52)]), "#7d8791", 2.2 * k)
    s.linie(q([(66, 52), (63, 56)]), "#7d8791", 1.6 * k)
    s.linie(q([(66, 52), (69, 55)]), "#7d8791", 1.6 * k)
    s.oval(44 * k, 27 * k, 17 * k, 17 * k, "#33526b")
    s.oval(44 * k, 27 * k, 15 * k, 15 * k, licht)
    s.oval(43 * k, 37 * k, 7 * k, 5 * k, "#e4572e")
    s.oval(44 * k, 27 * k, 5.6 * k, 6 * k, "#f0bf98")
    s.vieleck(glatt(q([(37.6, 28), (38, 21.5), (44, 19.5), (49, 22), (45, 23.4), (40, 25)])), "#5a3520")
    s.oval(46.6 * k, 27 * k, 1 * k, 1.2 * k, "#20242c")
    s.linie(q([(44.6, 30.4), (47, 30.2)]), "#a34a3a", 0.8 * k)
    s.oval(38 * k, 18 * k, 3 * k, 2 * k, "#ffffff")
    s.oval(20 * k, 28 * k, 5 * k, 5 * k, "#e4572e")
    s.oval(20 * k, 28 * k, 2.4 * k, 2.4 * k, "#ffffff")
    return s.fertig()


def kegel(l, h):
    # Lichtkegel nach rechts
    y, x = np.mgrid[0:h, 0:l]
    weite = 3 + (h / 2 - 3) * x / l
    a = np.clip(1 - np.abs(y - h / 2) / weite, 0, 1) ** 0.7 * (1 - x / l) ** 1.3 * 105
    return Image.fromarray(np.dstack([np.full(a.shape, v) for v in farbe("#fff3b8")] + [a]).astype(np.uint8), "RGBA")


class UBoote(Wasser):
    def hintergrund(self):
        zufall = random.Random(9)
        bild = verlauf(B, H, "#4fc0d6", "#10507f")
        strahlen(bild, ((40, 26, 40), (150, 40, 50), (300, 28, 44), (420, 34, 36)), 280)
        for f, unschaerfe, punkte in (("#2a7ba3", 4, ((0, 190), (50, 168), (95, 205), (150, 232), (240, 244), (320, 226), (380, 180), (430, 160), (480, 186))),
                                      ("#1b5d86", 2, ((0, 236), (60, 222), (120, 256), (210, 268), (300, 262), (370, 236), (430, 214), (480, 226)))):
            fels = Image.new("L", (B, H), 0)
            ImageDraw.Draw(fels).polygon([(0, H)] + glatt(punkte, False) + [(B, H)], fill=255)
            bild.paste(Image.new("RGB", (B, H), f), (0, 0), fels.filter(ImageFilter.GaussianBlur(unschaerfe)))
        s = Blatt(B, H, 2, bild.convert("RGBA"))
        # Altes Schiffswrack
        s.koerper(glatt([(168, 262), (176, 240), (214, 250), (262, 246), (296, 226), (292, 262), (270, 284), (190, 284)]), "#6b4a33", "#3c281d")
        for y in (254, 263, 272):
            s.linie(glatt([(174, y), (225, y + 6), (288, y - 8)], False), "#46301f", 1.2)
        s.linie([(222, 252), (212, 196)], "#5a3f2b", 4)
        s.linie([(198, 214), (232, 206)], "#5a3f2b", 2.6)
        s.vieleck([(200, 216), (230, 208), (226, 232), (218, 224), (208, 236)], "#7f9a94")
        s.linie([(258, 248), (262, 214)], "#5a3f2b", 3.4)
        for x in (206, 232, 258):
            s.oval(x, 262, 4, 4, "#1c1410")
        boden = [(0, 286), (70, 280), (150, 284), (240, 278), (330, 286), (410, 278), (480, 284)]
        s.koerper([(0, H)] + glatt(boden, False) + [(B, H)], "#d9c48e", "#a88a55")
        for _ in range(150):
            x, y = zufall.uniform(0, B), zufall.uniform(292, H)
            s.oval(x, y, zufall.uniform(0.5, 1.6), 0.6, zufall.choice(("#8f7346", "#ecdcae")))
        for x, y, rx, ry, f in ((40, 292, 26, 16, "#5d6b78"), (68, 298, 16, 10, "#7b8894"), (400, 292, 20, 12, "#66606f")):
            s.oval(x, y, rx, ry, f)
            s.oval(x - rx * 0.2, y - ry * 0.4, rx * 0.5, ry * 0.36, misch(f, "#ffffff", 0.2))
        # Schatzkiste
        s.kasten(330, 286, 366, 306, "#8a5226", 2)
        s.vieleck([(330, 286), (334, 272), (362, 268), (366, 282)], "#6d3f1c")
        for x, y in ((336, 285), (342, 283), (348, 284), (354, 283), (360, 285), (345, 281), (352, 280), (326, 307), (320, 309)):
            s.oval(x, y, 3.2, 2.6, "#ffd23c", "#c9920e", 0.5)
        s.kasten(330, 290, 366, 293, "#d8a92c")
        s.kasten(345, 289, 351, 297, "#ffd23c", 1)
        return s.fertig().convert("RGB")

    def baue(self):
        licht = "#ffe28a" if self.nacht else "#a8e4ff"
        self.unter_wasser(6)
        dreh = (1.0, 0.6, 0.15, 0.6)
        self.boote = []
        for l, o, u, st, tempo, y0, y1 in ((150, "#ffdc4a", "#e8920f", "#d2391e", 20, 20, 130), (104, "#f2604a", "#a81f22", "#ffe9c0", 28, 30, 190), (76, "#6fd08a", "#1f7d54", "#fff3c4", 24, 60, 210)):
            self.boote.append(Gleiter(self.paar([self.leuchte(uboot(l, o, u, st, d, licht), fenster(l)) for d in dreh]), tempo, self.zufall.uniform(y0, y1), self.zufall, y0, y1, 9.0, 2.5))
        kugel = tauchkugel(66, "#ffe9b0" if self.nacht else "#c5efff")
        self.kugel = Gleiter(self.paar([self.leuchte(kugel, [(48, 20, 7)])]), 13, 205, self.zufall, 170, 222, 1.0, 4)
        k = kegel(96, 60)
        self.kegel = self.st(k, True), self.st(k.transpose(Image.FLIP_LEFT_RIGHT), True)
        self.gras = [([self.st(pflanze(h, b, n, f, p / 8)) for p in range(8)], x, y) for h, b, n, f, x, y in ((96, 54, 4, "#2f9d5c", 92, 206), (78, 44, 4, "#59b13c", 432, 222))]

    def schritt(self, dt):
        self.zeichne_schwarm(dt)
        for i, (bilder, x, y) in enumerate(self.gras):
            self.setze(bilder[int(self.zeit * 2.2 + i * 3) % 8], x, y)
        for b in self.boote[::-1]:
            b.bewege(dt)
            self.setze(*b.lage())
        self.kugel.bewege(dt)
        s, x, y = self.kugel.lage()
        links = self.kugel.v < 0
        self.setze(self.kegel[links], x - 88 if links else x + s.b - 8, y - 2)
        self.setze(s, x, y)
        self.naechste -= dt
        if self.naechste < 0:
            self.naechste = self.zufall.uniform(0.8, 2.6)
            b = self.zufall.choice(self.boote + [self.kugel])
            if 0 < b.x < B - b.b:
                self.blubber(b.x + (b.b if b.v < 0 else 0), b.y + b.h * 0.55, self.zufall.randint(2, 4))
        self.zeichne_blasen(dt)


# ---------------- Wale ----------------
def wal(l, phase, x=3):
    # Schaut nach rechts, die Schwanzflosse schlaegt auf und ab
    h = round(l * 0.56)
    s = Blatt(l, h, x)
    my = h * 0.50

    def p(a, b):
        welle = 0.085 * max(0.0, 1 - a) ** 2.2 * math.sin(phase * 2 * math.pi + (1 - a) * 0.9)
        return l * (0.02 + 0.96 * a), my + l * (b + welle)
    neig = 0.10 * math.cos(phase * 2 * math.pi + 0.9)
    ax, ay = p(0.135, 0.0)
    fluke = lambda u, v: (ax + l * (u * math.cos(neig) - v * math.sin(neig)), ay + l * (u * math.sin(neig) + v * math.cos(neig)))
    s.vieleck(glatt([fluke(*w) for w in ((0.03, 0.012), (-0.04, 0.030), (-0.125, 0.085), (-0.105, 0.030), (-0.075, 0.0))]), "#24506f")
    s.vieleck(glatt([fluke(*w) for w in ((0.03, -0.012), (-0.03, -0.040), (-0.115, -0.105), (-0.110, -0.040), (-0.070, 0.004), (0.0, 0.015))]), "#356b8f")
    s.vieleck(glatt([p(0.36, -0.10), p(0.30, -0.150), p(0.265, -0.160), p(0.28, -0.085)]), "#2f6286")
    oben = [(0.10, -0.012), (0.20, -0.040), (0.34, -0.100), (0.52, -0.142), (0.70, -0.150), (0.86, -0.115), (0.965, -0.050), (1.0, 0.005)]
    unten = [(0.975, 0.055), (0.88, 0.105), (0.74, 0.135), (0.56, 0.128), (0.38, 0.085), (0.22, 0.035), (0.10, 0.012)]
    s.koerper(glatt([p(*w) for w in oben + unten]), "#3b7399", "#5f9fc4")
    rand = [p(*w) for w in ((0.988, 0.026), (0.90, 0.036), (0.76, 0.046), (0.60, 0.062), (0.45, 0.080), (0.36, 0.080), (0.45, 0.103), (0.56, 0.126), (0.74, 0.133), (0.88, 0.103), (0.965, 0.058))]
    s.koerper(glatt(rand), "#d5e6ee", "#f6fbfd")
    for k in range(1, 5):
        t = k / 5
        s.linie(glatt([p(0.955 - 0.02 * k, 0.034 + 0.020 * k * 0.9), p(0.76, 0.046 + 0.085 * t), p(0.60 - 0.02 * k, 0.062 + 0.060 * t)], False), "#a5c3d3", l * 0.0035)
    s.linie(glatt([p(0.992, 0.018), p(0.93, 0.030), p(0.86, 0.030), p(0.815, 0.014)], False), "#1f4560", l * 0.007)
    gx, gy = p(0.795, -0.012)
    s.oval(gx, gy, l * 0.0155, l * 0.0155, "#e9f4fa")
    s.oval(gx + l * 0.002, gy, l * 0.0105, l * 0.0115, "#101a26")
    s.oval(gx + l * 0.005, gy - l * 0.005, l * 0.004, l * 0.004, "#ffffff")
    schlag = 0.035 * math.sin(phase * 2 * math.pi + 2)
    s.vieleck(glatt([p(0.70, 0.065), p(0.655, 0.130 + schlag), p(0.535, 0.215 + schlag), p(0.515, 0.190 + schlag), p(0.575, 0.105)]), "#2b5d80")
    zufall = random.Random(3)
    for _ in range(16):
        a, r = zufall.uniform(0.42, 0.9), zufall.uniform(0.003, 0.007)
        fx, fy = p(a, zufall.uniform(-0.115, -0.045))
        s.oval(fx, fy, l * r, l * r, "#7fb4d2")
    return s.fertig()


def qualle(phase, f, gr):
    s = Blatt(gr, gr * 2, 4)
    e = 1 + 0.12 * math.sin(phase * 2 * math.pi)
    c, r = gr / 2, gr * 0.40
    for k in range(5):
        x = c + (k - 2) * r * 0.38 * e
        s.linie(glatt([(x + 2.6 * math.sin(phase * 2 * math.pi + t * 1.3 + k), gr * 0.42 + t * gr * 0.20) for t in range(8)], False), tuple(int(v) for v in farbe(f)) + (150,), gr * 0.035)
    s.vieleck(glatt([(c - r * e, gr * 0.52), (c - r * 0.9 * e, gr * 0.24 / e), (c, gr * 0.09 / e), (c + r * 0.9 * e, gr * 0.24 / e), (c + r * e, gr * 0.52), (c, gr * 0.46)]), tuple(int(v) for v in farbe(f)) + (190,))
    s.oval(c - r * 0.3, gr * 0.24, r * 0.26, r * 0.16, (255, 255, 255, 150))
    return s.fertig()


class Wale(Wasser):
    def hintergrund(self):
        bild = verlauf(B, H, "#62cbe2", "#0d4878")
        strahlen(bild, ((20, 30, 52), (120, 46, 60), (240, 26, 48), (330, 50, 58), (440, 30, 44)), 310)
        for f, unschaerfe, punkte in (("#1f6b9a", 7, ((0, 250), (60, 236), (120, 262), (220, 286), (330, 276), (400, 246), (480, 256))),
                                      ("#0f4a75", 3, ((0, 290), (70, 280), (160, 302), (260, 308), (360, 300), (430, 284), (480, 288)))):
            fels = Image.new("L", (B, H), 0)
            ImageDraw.Draw(fels).polygon([(0, H)] + glatt(punkte, False) + [(B, H)], fill=230)
            bild.paste(Image.new("RGB", (B, H), f), (0, 0), fels.filter(ImageFilter.GaussianBlur(unschaerfe)))
        return bild

    def baue(self):
        self.unter_wasser(7)
        gross = [wal(228, i / 10) for i in range(10)]
        klein = [g.resize((104, round(104 * 0.56)), Image.LANCZOS) for g in gross]
        self.mutter = Gleiter(self.paar(gross), 17, 90, self.zufall, 24, 140, 3.6, 5)
        self.kalb = self.paar(klein)
        fern = [Image.blend(g.resize((70, 39), Image.LANCZOS), Image.new("RGBA", (70, 39), "#2f86ae"), 0) for g in gross]
        for g in fern:                      # weit weg: blass
            a = g.getchannel("A").point(lambda v: v * 0.42)
            g.putalpha(a)
        self.fern = Gleiter(self.paar(fern), 7, 60, self.zufall, 30, 200, 2.4, 2)
        self.quallen = [([self.st(qualle(i / 8, f, gr)) for i in range(8)], x, self.zufall.uniform(0, 300), v) for f, gr, x, v in (("#ffb3d9", 30, 66, 5.0), ("#c9b6ff", 24, 404, 7.0))]

    def schritt(self, dt):
        self.fern.bewege(dt)
        self.setze(*self.fern.lage())
        self.zeichne_schwarm(dt)
        for i, (bilder, x, y, v) in enumerate(self.quallen):
            t = self.zeit + i * 2.3
            hoehe = (y - self.zeit * v) % 400 - 60
            self.setze(bilder[int(t * 5) % 8], round(x + 14 * math.sin(t * 0.25)), round(hoehe))
        m = self.mutter
        m.bewege(dt)
        s, x, y = m.lage()
        self.setze(s, x, y)
        # Das Kalb schwimmt schraeg unter der Mutter mit
        links = m.v < 0
        kx = x + (s.b - 128 if links else 24) + 12 * math.sin(self.zeit * 0.31)
        self.setze(self.kalb[links][int(m.takt * 4.8 + 3) % 10], round(kx), round(y + 98 + 5 * math.sin(self.zeit * 0.8)))
        self.naechste -= dt
        if self.naechste < 0:
            self.naechste = self.zufall.uniform(4, 9)
            if 0 < x < B - s.b:
                self.blubber(x + (s.b * 0.25 if links else s.b * 0.75), y + 24, 5)
        self.zeichne_blasen(dt)


# ---------------- Segelboote ----------------
def segler(gr, rumpf, streifen, segel, akzent):
    s, k = Blatt(gr, round(gr * 1.12)), gr / 100
    q = lambda p: [(a * k, b * k) for a, b in p]
    s.linie(q([(47, 88), (47, 6)]), "#7a4e28", 2.2 * k)
    s.vieleck(glatt(q([(44.5, 80), (44.5, 45), (44.5, 9), (34, 40), (12, 79)]), fein=5), segel)                  # Grosssegel
    s.vieleck(q([(43.6, 48), (43.6, 60), (23.5, 62), (30, 50)]), akzent)
    s.vieleck(glatt(q([(50, 80), (50, 45), (50, 14), (64, 44), (86, 80)]), fein=5), misch(segel, "#c9d6de", 0.3))  # Fock
    s.linie(q([(13, 82), (47, 82)]), "#7a4e28", 1.8 * k)
    s.vieleck(q([(47, 6), (47, 13), (34, 10)]), akzent)
    s.koerper(glatt(q([(7, 87), (50, 88), (95, 84), (84, 100), (60, 106), (26, 105), (13, 100)]), fein=5), rumpf, misch_hex(rumpf, "#000000", 0.3))
    s.linie(glatt(q([(10, 92), (50, 93), (89, 90)]), False), streifen, 2.4 * k)
    s.kasten(30 * k, 81 * k, 46 * k, 88 * k, "#f3ead7", 1.5 * k)
    for x in (34, 41):
        s.oval(x * k, 84.6 * k, 1.6 * k, 1.6 * k, "#4c86a8")
    return s


def misch_hex(a, b, t):
    return "#%02x%02x%02x" % misch(a, b, t)


def welle(oben, tiefe, hoch, laenge, f, hell):
    # Ein Streifen Wasser mit Wellenkamm, nach unten durchsichtig. Laenger als das Bild, damit er wandern kann
    b = B + laenge
    y, x = np.mgrid[0:tiefe, 0:b].astype(np.float32)
    t = 2 * np.pi * x / laenge
    kamm = hoch * (0.5 - 0.36 * np.sin(t) - 0.14 * np.sin(2 * t + 1))
    a = np.clip(y - kamm + 0.5, 0, 1) * np.clip((tiefe - y) / (tiefe * 0.6), 0, 1)
    schaum = np.clip(1 - np.abs(y - kamm - 1.0) / 1.6, 0, 1) * (0.35 + 0.65 * (np.sin(t + 0.8) < -0.1))
    rgb = farbe(f) * (1 - schaum[..., None]) + farbe(hell) * schaum[..., None]
    return Image.fromarray(np.dstack([rgb, a[..., None] * 255]).astype(np.uint8), "RGBA")


def moewe(schlag):
    s = Blatt(34, 24)
    for r in (-1, 1):
        s.linie(glatt([(17, 13), (17 + r * 7, 11 - 6 * schlag), (17 + r * 15, 12 - 1 * schlag + (3 if schlag < 0 else 0))], False), "#ffffff", 2.4)
        s.linie([(17 + r * 12.5, 11.6 - 2.4 * schlag + (2 if schlag < 0 else 0)), (17 + r * 15, 12 - 1 * schlag + (3 if schlag < 0 else 0))], "#59636e", 2.0)
    s.oval(17, 13.4, 4.2, 2.1, "#ffffff")
    s.vieleck([(21, 12.6), (24, 13.6), (21, 14.4)], "#f2a02c")
    return s.fertig()


class Segeln(Szene):
    HORIZONT = 138

    def hintergrund(self):
        o = self.HORIZONT
        bild = Image.new("RGB", (B, H))
        bild.paste(verlauf(B, o, "#6fc0ee", "#fdebc8") if not self.nacht else verlauf(B, o, "#2f4f8c", "#8f9cc4"), (0, 0))
        bild.paste(verlauf(B, 46, "#86cfe0", "#3a9fcd"), (0, o))
        bild.paste(verlauf(B, H - o - 46, "#3a9fcd", "#10608f"), (0, o + 46))
        s = Blatt(B, H, 2, bild.convert("RGBA"))
        if not self.nacht:
            setze_licht(s.bild, schein(176, "#fff4c4", 170), 96 * 2 - 176, 56 * 2 - 176)
            s.oval(96, 56, 19, 19, "#fff2b0")
        # Insel mit Leuchtturm
        s.vieleck([(330, o + 1)] + glatt([(330, o + 1), (352, o - 14), (384, o - 24), (416, o - 20), (440, o - 10), (478, o + 1)], False) + [(478, o + 1)], "#4f9e54")
        s.vieleck([(330, o + 1)] + glatt([(330, o + 1), (366, o - 6), (420, o - 8), (478, o + 1)], False), "#86c065")
        s.vieleck([(318, o + 2), (346, o - 3), (440, o - 3), (490, o + 2)], "#f0dba4")
        s.vieleck([(396, o - 18), (398.5, o - 62), (407.5, o - 62), (410, o - 18)], "#ffffff")
        for k in (0, 2):
            u, v = o - 28 - k * 11, o - 39 - k * 11
            w = lambda y: 7 - 2.5 * (o - 18 - y) / 44
            s.vieleck([(403 - w(u), u), (403 - w(v), v), (403 + w(v), v), (403 + w(u), u)], "#d8392b")
        s.kasten(398.5, o - 70, 407.5, o - 62, "#fff0b0")
        s.vieleck([(396.5, o - 70), (403, o - 78), (409.5, o - 70)], "#a52a22")
        s.kasten(368, o - 22, 382, o - 13, "#fff6e4")
        s.vieleck([(365, o - 21), (375, o - 29), (385, o - 21)], "#c8553d")
        for x, h in ((350, 13), (424, 15), (436, 12)):
            s.linie([(x, o - 10), (x, o - 10 - h * 0.6)], "#6b4a2c", 1.6)
            s.oval(x, o - 10 - h, 6, 7, "#2f7d44")
        # Glitzern auf dem Wasser
        zufall = random.Random(2)
        for _ in range(130):
            y = zufall.uniform(o + 4, H)
            w = 2 + 9 * (y - o) / 180
            x = zufall.gauss(96, 30 + (y - o) * 0.4) if zufall.random() < 0.6 else zufall.uniform(0, B)
            s.linie([(x - w, y), (x + w, y)], (255, 250, 220, 110), 1)
        return s.fertig().convert("RGB")

    def lichter(self, grund):
        if self.nacht:
            sterne(grund, random.Random(6), 70, self.HORIZONT - 34)
            mond(grund, 96, 52, 18)

    def baue(self):
        z = self.zufall
        self.wolken = [(self.st(wolke(b, h, n)), z.uniform(0, 560), y, v) for b, h, n, y, v in ((120, 40, 1, 10, 3.0), (90, 30, 5, 46, 2.0), (150, 44, 8, 0, 4.0))]
        self.boote = []
        for gr, r, st, se, ak, tempo, y in ((46, "#8a5a34", "#f3ead7", "#fff4dc", "#d8392b", 5, 104), (84, "#c8362f", "#ffffff", "#ffffff", "#f2b632", 9, 104), (138, "#1f5fa8", "#ffffff", "#fffdf4", "#e4572e", 13, 118)):
            s = segler(gr, r, st, se, ak)
            self.boote.append((Gleiter(self.paar([s.fertig(w) for w in (-3, -2, -1, 0, 1, 2, 3)]), tempo, y, z, y, y), gr))
        self.wellen = [(self.st(welle(0, t, h, l, f, "#e9f8fb")), l, y, v) for t, h, l, f, y, v in
                       ((17, 4, 48, "#57b4d3", 148, 5.0), (24, 6, 80, "#3a9ac6", 186, -9.0), (34, 9, 120, "#1f78ae", 254, 14.0))]
        self.moewen = [(self.paar([moewe(k) for k in (1.0, 0.45, -0.2, -0.7, -0.2, 0.45)]), z.uniform(0, 600), y, v) for y, v in ((78, 22), (96, 27), (50, 19))]
        self.licht = self.st(schein(24, "#fff0a8", 230), True)
        self.lampe = self.st(schein(8, "#ffd98a", 230), True)

    def schritt(self, dt):
        o = self.HORIZONT
        for s, x, y, v in self.wolken:
            self.setze(s, round((x + self.zeit * v) % (B + s.b) - s.b), y)
        if self.nacht:
            if self.zeit % 5 < 1.1:         # Leuchtturm
                self.setze(self.licht, 403 - 24, o - 66 - 24)
        else:
            for i, (bilder, x, y, v) in enumerate(self.moewen):
                t = self.zeit + i * 1.7
                fluegel = int(t * 7) % 6 if t % 6 < 3.4 else 1      # mal schlagen, mal gleiten
                self.setze(bilder[0][fluegel], round((x + self.zeit * v) % 620 - 60), round(y + 12 * math.sin(t * 0.5)))
        for i, ((b, gr), (w, l, wy, v)) in enumerate(zip(self.boote, self.wellen)):
            b.bewege(dt)
            schaukeln = math.sin(self.zeit * (1.5 - 0.25 * i) + i)
            x, y = round(b.x), round(b.y + (1 + i * 1.2) * math.sin(self.zeit * (1.5 - 0.25 * i) + i + 1.2))
            links = b.v < 0
            self.setze(b.bilder[links][round(3 + 2.9 * schaukeln)], x, y)
            if self.nacht:
                self.setze(self.lampe, x + round(gr * (0.62 if links else 0.38)) - 8, y + round(gr * 0.84) - 8)
            self.setze(w, round((self.zeit * v) % l) - l, wy)


# ---------------- Mars mit Sojourner ----------------
def sojourner(dreh):
    # Der kleine Rover von 1997: sechs Raeder, flache Solarplatte, eine Antenne. Schaut nach rechts
    s = Blatt(124, 78)
    raeder = ((24, 63), (58, 64), (97, 63))

    def rad(x, y, r, hell):
        s.oval(x, y, r, r, misch("#8b8f96", "#2a2526", 0.0 if hell else 0.45))
        s.oval(x, y, r * 0.72, r * 0.72, misch("#4b4e55", "#1a1718", 0.0 if hell else 0.4))
        for k in range(12):
            w = (k + dreh) * math.pi / 6
            s.linie([(x + r * 0.86 * math.cos(w), y + r * 0.86 * math.sin(w)), (x + (r + 1.3) * math.cos(w), y + (r + 1.3) * math.sin(w))], "#c9ccd2" if hell else "#5e5a5c", 1.1)
        for k in range(4):
            w = (k * 3 + dreh) * math.pi / 6
            s.linie([(x, y), (x + r * 0.66 * math.cos(w), y + r * 0.66 * math.sin(w))], "#a9adb5" if hell else "#55525a", 1.2)
        s.oval(x, y, r * 0.24, r * 0.24, "#e2c27a" if hell else "#7a6a4a")
    for x, y in raeder:
        rad(x + 7, y - 7, 9, False)
    s.kasten(28, 38, 100, 52, "#d8d2c4", 2)             # Kasten mit der Elektronik, goldene Folie
    s.vieleck([(28, 52), (100, 52), (96, 56), (32, 56)], "#8d8676")
    s.kasten(34, 41, 58, 50, "#d9a93c", 1.5)
    s.kasten(62, 41, 78, 50, "#efe9da", 1.5)
    s.linie([(66, 44), (74, 44)], "#b5442d", 1.4)
    s.linie([(66, 47), (72, 47)], "#2f5fa8", 1.4)
    for x in (90, 96):                                  # Kameras vorn
        s.oval(x, 46, 2.6, 2.6, "#22262e")
        s.oval(x + 0.6, 45.4, 0.9, 0.9, "#9fd4f2")
    # Fahrwerk
    s.linie([(24, 63), (40, 50), (58, 64)], "#b9bcc3", 2.6)
    s.linie([(40, 50), (74, 47), (97, 63)], "#b9bcc3", 2.6)
    s.oval(40, 50, 2.6, 2.6, "#6d7078")
    s.oval(74, 47, 2.6, 2.6, "#6d7078")
    for x, y in raeder:
        rad(x, y, 10.6, True)
    # Solarplatte, leicht von oben gesehen
    ecke = ((16, 38), (30, 24), (114, 24), (106, 38))
    s.vieleck([(16, 38), (106, 38), (106, 41), (16, 41)], "#b99b4a")
    s.vieleck([(106, 38), (114, 24), (114, 27), (106, 41)], "#8f7534")
    s.vieleck(ecke, "#1d2f66")
    punkt = lambda u, v: ((1 - v) * (16 + 90 * u) + v * (30 + 84 * u), 38 - 14 * v)
    for i in range(1, 10):
        s.linie([punkt(i / 10, 0), punkt(i / 10, 1)], "#5f7cc4", 0.7)
    for v in (0.33, 0.67):
        s.linie([punkt(0, v), punkt(1, v)], "#5f7cc4", 0.7)
    s.vieleck([punkt(0.55, 0), punkt(0.68, 0), punkt(0.78, 1), punkt(0.65, 1)], (190, 215, 255, 70))
    s.linie([ecke[0], ecke[1], ecke[2], ecke[3], ecke[0]], "#d9b95c", 1.2)
    s.linie([(27, 34), (27, 3)], "#e8e8ec", 1.4)        # Antenne
    s.oval(27, 3.4, 1.6, 1.6, "#ffffff")
    s.kasten(24, 31, 30, 35, "#e8e2d2", 1)
    return s.fertig()


def stein(s, x, y, r, f, zufall):
    punkte = [(x + r * math.cos(w) * zufall.uniform(0.82, 1.12), y + r * 0.62 * math.sin(w) * zufall.uniform(0.82, 1.1)) for w in np.linspace(0, 2 * math.pi, 9)[:-1]]
    s.oval(x + r * 0.35, y + r * 0.5, r * 1.15, r * 0.24, (70, 30, 16, 110))
    s.koerper(glatt(punkte, fein=3), misch_hex(f, "#ffd9b0", 0.35), misch_hex(f, "#2a0f08", 0.45))


class Mars(Szene):
    NACHTS = (0.60, 0.50, 0.62)
    BODEN = 172

    def hintergrund(self):
        o, zufall = self.BODEN, random.Random(21)
        bild = verlauf(B, H, "#c4754a", "#8c4526")
        bild.paste(verlauf(B, o, "#cf9a6c", "#f4d9ae"), (0, 0))
        s = Blatt(B, H, 2, bild.convert("RGBA"))
        if not self.nacht:
            setze_licht(s.bild, schein(70, "#fffaf0", 210), 372 * 2 - 70, 46 * 2 - 70)
            s.oval(372, 46, 8, 8, "#fffdf6")
        # Die Zwillingsgipfel am Horizont
        s.vieleck([(0, o + 2)] + glatt([(0, o - 10), (40, o - 14), (92, o - 40), (122, o - 44), (160, o - 16), (196, o - 18), (232, o - 36), (262, o - 34), (300, o - 10), (380, o - 7), (440, o - 13), (480, o - 9)], False) + [(480, o + 2)], "#c48a62")
        s.vieleck([(122, o - 44), (160, o - 16), (176, o + 2), (128, o + 2)], "#b27750")
        s.vieleck([(262, o - 34), (300, o - 10), (316, o + 2), (258, o + 2)], "#b27750")
        s.vieleck([(0, o + 6)] + glatt([(0, o - 2), (90, o - 4), (200, o + 1), (330, o - 3), (480, o + 1)], False) + [(480, o + 6)], "#bd7148")
        for _ in range(420):                            # Koernung und kleine Steinchen, nach vorn groesser
            t = zufall.random() ** 1.4
            y = o + 3 + t * (H - o)
            s.oval(zufall.uniform(0, B), y, 0.6 + 2.4 * t, 0.4 + 1.0 * t, zufall.choice(("#a3572f", "#7d3b20", "#d08a5c", "#93492a")))
        # Landesonde mit aufgeklappten Seiten und Kameramast
        s.oval(84, 206, 58, 9, (70, 30, 16, 110))
        s.vieleck([(62, 194), (22, 206), (30, 210), (72, 202)], "#33487f")
        s.vieleck([(106, 194), (146, 206), (138, 210), (96, 202)], "#33487f")
        s.vieleck([(66, 198), (102, 198), (108, 212), (60, 212)], "#3d5592")
        for a, b in (((42, 200), (51, 206)), ((126, 200), (117, 206)), ((75, 198), (71, 212)), ((93, 198), (97, 212)), ((63, 205), (105, 205))):
            s.linie([a, b], "#7f97d0", 0.8)
        for x, y, r in ((30, 212, 9), (46, 214, 10), (122, 214, 10), (138, 212, 9)):
            s.oval(x, y, r, r * 0.55, "#e6ddca")
        s.vieleck([(68, 198), (74, 184), (94, 184), (100, 198)], "#d8b457")
        s.kasten(76, 180, 92, 185, "#efe9da", 1)
        s.linie([(84, 180), (84, 158)], "#d9d9df", 2)
        s.kasten(79, 152, 89, 159, "#f2f2f4", 1.5)
        s.oval(86, 155.5, 1.7, 1.7, "#22262e")
        s.linie([(94, 184), (104, 166)], "#c9c9d0", 1.4)
        s.oval(105, 164, 6, 4, "#f2f2f4")
        for x, y, r in ((250, 186, 7), (420, 190, 12), (448, 198, 8), (330, 182, 5), (190, 190, 6), (30, 236, 13), (212, 214, 10), (466, 236, 16)):
            stein(s, x, y, r, zufall.choice(("#a05a3a", "#8c5038", "#7c4a3a")), zufall)
        return s.fertig().convert("RGB")

    def lichter(self, grund):
        if self.nacht:
            sterne(grund, random.Random(8), 110, self.BODEN - 48)

    def baue(self):
        z = self.zufall
        self.leer = self.grund.copy()               # ohne Reifenspuren
        self.rover = self.paar([sojourner(k / 3) for k in range(3)])
        vorn, rz = Blatt(B, 62, 2), random.Random(5)
        for x, y, r in ((58, 44, 20), (92, 52, 12), (276, 50, 13), (398, 42, 24), (436, 52, 13)):
            stein(vorn, x, y, r, rz.choice(("#a05a3a", "#8a4c33")), rz)
        vorn = vorn.fertig()
        self.steine = [(self.st(vorn.crop((x0, 0, x1, 62))), x0) for x0, x1 in ((30, 116), (256, 300), (366, 462))]
        self.y, self.nach = 0, 1
        self.starte(z.uniform(60, 240))
        self.halt, self.fahre, self.rollt = 0.0, z.uniform(5, 10), 0.0
        self.staub = [self.st(b) for b in self.windhose()]
        self.wind, self.naechster_wind = None, z.uniform(4, 14)
        klein = Blatt(12, 10)
        klein.vieleck(glatt([(2, 5), (4, 2), (9, 2), (11, 6), (7, 9), (3, 8)]), "#cfc6b8")
        self.phobos = self.st(klein.fertig(), True)
        strich = Image.new("RGBA", (34, 3), (0, 0, 0, 0))
        ImageDraw.Draw(strich).line((0, 1, 33, 1), fill=(255, 50, 40, 150))
        self.laser = self.st(strich, True)

    def starte(self, x):
        self.x, self.y = x, self.zufall.randint(196, 222)
        self.grund[:] = self.leer

    def windhose(self):
        y, x = np.mgrid[0:96, 0:44].astype(np.float32)
        t = (92 - y) / 84
        aus = []
        for p in range(6):
            mitte = 22 + 5 * np.sin(t * 5 + p * math.pi / 3) * (0.3 + t)
            breit = 3.5 + 11 * np.clip(t, 0, 1) ** 1.4
            a = np.clip(1 - np.abs(x - mitte) / breit, 0, 1) ** 0.8 * np.clip(t * 6 + 0.4, 0, 1) * np.clip((1.08 - t) * 2.2, 0, 1)
            a *= 105 + 35 * np.sin(y * 0.45 + x * 0.5 + p * math.pi / 3)
            aus.append(Image.fromarray(np.dstack([np.full(a.shape, v) for v in farbe("#f3d2a4")] + [a]).astype(np.uint8), "RGBA"))
        return aus

    def schritt(self, dt):
        z = self.zufall
        if self.nacht:
            self.setze(self.phobos, round((self.zeit * 3.5) % 560) - 40, 44)
        # Ab und zu zieht eine Windhose ueber die Ebene
        if self.wind is None:
            self.naechster_wind -= dt
            if self.naechster_wind < 0:
                self.wind = [-50.0, 13.0] if z.random() < 0.5 else [B + 6.0, -13.0]
        else:
            self.wind[0] += self.wind[1] * dt
            self.setze(self.staub[int(self.zeit * 8) % 6], round(self.wind[0]), self.BODEN - 88)
            if not -60 < self.wind[0] < B + 16:
                self.wind, self.naechster_wind = None, z.uniform(15, 45)
        # Der Rover faehrt ein Stueck, bleibt stehen, schaut sich um und faehrt weiter
        if self.halt > 0:
            self.halt -= dt
        else:
            alt = self.x
            self.x += self.nach * 11 * dt
            self.rollt += dt * 5
            self.fahre -= dt
            self.spur(alt)
            if self.fahre < 0 and 30 < self.x < B - 150:
                self.halt, self.fahre = z.uniform(3, 7), z.uniform(6, 16)
        if not -140 < self.x < B + 16:
            self.nach = -self.nach
            self.starte(-138 if self.nach > 0 else B + 14)
            self.neu.append((0, 0, B, H))
            self.bild[:] = self.grund
        links = self.nach < 0
        bilder = self.rover[links]
        x = round(self.x)
        if self.halt > 0 and self.halt % 1.6 < 1.1:     # vorn tastet er den Boden mit Lasern ab
            self.setze(self.laser, x - 30 if links else x + 120, self.y + 58)
        self.setze(bilder[int(self.rollt * (1 if not links else -1) * 2) % 3], x, self.y)
        for s, sx in self.steine:
            self.setze(s, sx, H - 62)

    def spur(self, alt):
        # Reifenspuren bleiben im Sand
        hinten = 24 if self.nach > 0 else 100
        a, b = sorted((round(alt) + hinten, round(self.x) + hinten))
        for x in range(max(0, a), min(B, b)):
            for dy in (64, 72):
                if x % 4 < 2:
                    y = self.y + dy
                    self.grund[y:y + 3, x] = (self.leer[y:y + 3, x] * 0.72).astype(np.uint8)


# ---------------- Blumenwiese ----------------
def blume(art, hoehe, phase):
    b = 46
    s = Blatt(b, hoehe)
    neig = 5.0 * math.sin(phase * 2 * math.pi) + 1.5
    stiel = glatt([(b / 2, hoehe), (b / 2 + neig * 0.15, hoehe * 0.72), (b / 2 + neig * 0.55, hoehe * 0.42), (b / 2 + neig, 20)], False)
    s.linie(stiel, "#3f8f35", 2.4)
    for k, r in ((0.70, 1), (0.52, -1)):
        x, y = b / 2 + neig * (0.55 - 0.5 * k), hoehe * k
        s.vieleck(glatt([(x, y + 6), (x + r * 8, y - 2), (x + r * 17, y - 11), (x + r * 6, y - 8)]), "#56a83f" if r > 0 else "#4a9a3a")
    x, y = b / 2 + neig, 19
    w0 = neig * 0.03
    if art == "mohn":                                   # Schale von der Seite, leicht nach vorn geneigt
        s.vieleck(glatt([(x - 14, y - 9), (x - 6, y - 13), (x, y - 11), (x + 6, y - 13), (x + 14, y - 9), (x + 10, y + 3), (x, y + 8), (x - 10, y + 3)]), "#b8231a")
        s.oval(x, y - 6, 4.2, 3.4, "#2b1a22")
        for k in range(-3, 4):
            s.linie([(x, y - 5), (x + k * 2.4, y - 11.5 + abs(k) * 0.5)], "#2b1a22", 0.7)
        s.vieleck(glatt([(x - 15, y - 8), (x - 8, y - 6), (x - 1, y - 2), (x + 1, y + 8), (x - 8, y + 6), (x - 14, y)]), "#ee4a35")
        s.vieleck(glatt([(x + 15, y - 8), (x + 8, y - 6), (x + 1, y - 2), (x - 1, y + 8), (x + 8, y + 6), (x + 14, y)]), "#e23a28")
        s.linie(glatt([(x - 11, y - 3), (x - 7, y + 2), (x - 2, y + 5)], False), "#ff8067", 1)
    elif art in ("margerite", "sonne"):
        n, r, f = (13, 13.5, "#ffffff") if art == "margerite" else (17, 15.5, "#ffc81e")
        for k in range(n):
            w = w0 + k * 2 * math.pi / n
            nx, ny = -math.sin(w), math.cos(w)
            c, d = math.cos(w), math.sin(w)
            s.vieleck(glatt([(x + 3 * c + 1.2 * nx, y + 3 * d + 1.2 * ny), (x + r * 0.7 * c + 2.6 * nx, y + r * 0.7 * d + 2.6 * ny), (x + r * c, y + r * d),
                             (x + r * 0.7 * c - 2.6 * nx, y + r * 0.7 * d - 2.6 * ny), (x + 3 * c - 1.2 * nx, y + 3 * d - 1.2 * ny)], fein=3), f if k % 2 else misch(f, "#c9b480", 0.16))
        s.oval(x, y, 5.0 if art == "margerite" else 6.6, 4.8 if art == "margerite" else 6.4, "#f5b91c" if art == "margerite" else "#6b3f1a")
        s.oval(x - 1.4, y - 1.4, 2, 1.8, "#ffdc6a" if art == "margerite" else "#8f5a2a")
    elif art == "korn":
        for k in range(9):
            w = w0 + k * 2 * math.pi / 9
            c, d = math.cos(w), math.sin(w)
            s.vieleck([(x + 2 * c, y + 2 * d), (x + 12 * math.cos(w - 0.24), y + 12 * math.sin(w - 0.24)), (x + 9.5 * c, y + 9.5 * d), (x + 12 * math.cos(w + 0.24), y + 12 * math.sin(w + 0.24))], "#3f62d8" if k % 2 else "#5b80ee")
        s.oval(x, y, 4, 4, "#5a3aa8")
    else:                                               # Glockenblume
        s.linie(glatt([(x, y + 4), (x + 2, y - 8), (x + 8, y - 12)], False), "#3f8f35", 1.8)
        for dx, dy, r in ((10, -4, 1.0), (-9, 13, 0.95), (9, 25, 0.9)):
            cx, cy = x + dx, y + dy
            s.linie(glatt([(x, y + dy - 3), (x + dx * 0.6, cy - 9), (cx, cy - 6)], False), "#3f8f35", 1.4)
            s.koerper(glatt([(cx - 2.5 * r, cy - 7 * r), (cx + 2.5 * r, cy - 7 * r), (cx + 5 * r, cy - 2 * r), (cx + 5 * r, cy + 4 * r), (cx + 8 * r, cy + 8 * r), (cx + 3 * r, cy + 7 * r), (cx, cy + 9.5 * r),
                             (cx - 3 * r, cy + 7 * r), (cx - 8 * r, cy + 8 * r), (cx - 5 * r, cy + 4 * r), (cx - 5 * r, cy - 2 * r)], fein=4), "#a57ae6", "#7348c0")
            s.oval(cx - 2, cy, 1, 3.6, "#c9aef5")
    return s.fertig()


def schmetterling(f, zweite, weit):
    s = Blatt(34, 28)
    for r in (-1, 1):
        q = lambda p: [(17 + r * a * weit, b) for a, b in p]
        s.vieleck(glatt(q([(0.5, 14), (5, 15), (11, 19), (9, 25), (4, 24)])), zweite)
        s.vieleck(glatt(q([(0.5, 13), (4, 6), (12, 2), (15, 7), (10, 15)])), f)
        s.oval(17 + r * 10.5 * weit, 7, 2 * weit + 0.2, 2, "#fff6e0")
        s.linie([(17, 9), (17 + r * 3.5, 3.5)], "#33241c", 0.8)
    s.oval(17, 14.5, 1.5, 6, "#33241c")
    return s.fertig()


def biene(auf):
    s = Blatt(24, 20)
    for x, w in ((10, -0.5), (14, 0.5)):
        s.oval(x + w * 3, 6 if auf else 9, 3.2, 4.8 if auf else 2.4, (225, 240, 255, 190))
    s.oval(12, 12, 7.4, 4.8, "#f7bd1e")
    for x in (9, 12.6, 16):
        s.linie([(x, 7.8 + abs(x - 12.6) * 0.18), (x, 16.2 - abs(x - 12.6) * 0.18)], "#33241c", 1.7)
    s.oval(19, 11.6, 3, 3, "#33241c")
    s.oval(20, 11, 0.8, 0.8, "#ffffff")
    return s.fertig()


class Wiese(Szene):
    def hintergrund(self):
        zufall = random.Random(12)
        bild = verlauf(B, H, "#7ecbf4", "#e8f6ee") if not self.nacht else verlauf(B, H, "#35548f", "#a4b4d4")
        s = Blatt(B, H, 2, bild.convert("RGBA"))
        if not self.nacht:
            setze_licht(s.bild, schein(110, "#fff6c8", 200), 400 * 2 - 110, 48 * 2 - 110)
            s.oval(400, 48, 20, 20, "#ffe98a")
        for f, punkte in (("#9ccfa0", ((0, 150), (70, 132), (160, 146), (260, 122), (360, 140), (480, 124))), ("#7dbf6a", ((0, 172), (110, 158), (230, 170), (350, 152), (480, 166))),
                          ("#5fae4a", ((0, 190), (140, 196), (300, 184), (480, 198)))):
            s.vieleck([(0, H)] + glatt(punkte, False) + [(B, H)], f)
        for x, y, r in ((74, 146, 11), (92, 150, 9), (300, 138, 9), (318, 140, 12), (336, 142, 8)):
            s.linie([(x, y + r), (x, y + r + 8)], "#6b4a2c", 2.4)
            s.oval(x, y, r, r * 1.05, "#4a9150")
            s.oval(x - r * 0.3, y - r * 0.35, r * 0.5, r * 0.45, "#63a963")
        s.kasten(196, 150, 222, 166, "#fff4df")                                     # Bauernhaus
        s.vieleck([(191, 152), (209, 138), (227, 152)], "#c4523a")
        s.kasten(205, 156, 212, 166, "#8a5a34")
        s.kasten(199, 155, 203, 159, "#6fa8c4")
        s.koerper([(0, H)] + glatt([(0, 212), (120, 204), (260, 212), (390, 202), (480, 210)], False) + [(B, H)], "#58a83e", "#2f7a2c")
        for _ in range(900):                                                        # Gras und ferne Blumen
            t = zufall.random()
            x, y, h = zufall.uniform(0, B), 214 + 112 * t, 5 + 17 * t
            s.linie([(x, y), (x + zufall.uniform(-4, 4), y - h)], zufall.choice(("#3c8f33", "#6cbb4a", "#4ba03a", "#85c95a")), 0.8 + 0.8 * t)
        for _ in range(170):
            t = zufall.random() ** 1.3
            x, y, r = zufall.uniform(0, B), 210 + 92 * t, 1.0 + 2.2 * t
            f = zufall.choice(("#e8402c", "#ffffff", "#ffffff", "#5b80ee", "#ffc81e", "#c08be8"))
            s.oval(x, y, r, r * 0.85, f)
            if t > 0.3:
                s.oval(x, y, r * 0.35, r * 0.3, "#f5b91c" if f == "#ffffff" else "#33241c")
        return s.fertig().convert("RGB")

    def lichter(self, grund):
        if self.nacht:
            sterne(grund, random.Random(3), 80, 112)
            mond(grund, 396, 48, 19)
            ImageDraw.Draw(grund).rectangle((199, 155, 203, 159), fill="#ffd77a")

    def baue(self):
        z = self.zufall
        self.wolken = [(self.st(wolke(b, h, n)), z.uniform(0, 560), y, v) for b, h, n, y, v in ((130, 42, 3, 8, 3.0), (92, 30, 7, 58, 2.0))]
        bilder = {(a, h): [self.st(blume(a, h, p / 8)) for p in range(8)] for a, h in (("mohn", 112), ("margerite", 96), ("sonne", 144), ("korn", 104), ("glocke", 118), ("margerite", 74), ("mohn", 84))}
        self.blumen = [(bilder[a, h], x, H - h + 6, z.uniform(0, 8)) for a, h, x in (("sonne", 144, 4), ("mohn", 84, 48), ("margerite", 96, 88), ("glocke", 118, 134), ("mohn", 112, 182), ("margerite", 74, 226),
                       ("korn", 104, 262), ("mohn", 84, 306), ("margerite", 96, 340), ("glocke", 118, 384), ("sonne", 144, 430))]
        self.falter = []
        if self.nacht:
            self.gluehen = [self.st(schein(9, "#e6ff7a", a), True) for a in (40, 90, 150, 220, 255)]
            self.wuermchen = [[z.uniform(0, B), z.uniform(140, 290), z.uniform(0, 9), z.uniform(0.5, 0.9)] for _ in range(14)]
        else:
            for f, g in (("#ff9a2e", "#ffc861"), ("#4f8df0", "#9cc4ff"), ("#ffe45c", "#fff3ae"), ("#f27ab8", "#ffc2e0")):
                self.falter.append([[self.st(schmetterling(f, g, w)) for w in (1.0, 0.72, 0.34, 0.72)], z.uniform(40, 420), z.uniform(120, 240), z.uniform(40, 420), z.uniform(90, 240), z.uniform(0, 6)])
        self.biene = Gleiter(self.paar([biene(True), biene(False)]), 36, 200, z, 130, 240, 12, 9)

    def schritt(self, dt):
        for s, x, y, v in self.wolken:
            self.setze(s, round((x + self.zeit * v) % (B + s.b) - s.b), y)
        for bilder, x, y, versatz in self.blumen:
            wind = self.zeit * 1.7 + versatz * 0.25 - x * 0.012     # der Wind laeuft ueber die Wiese
            self.setze(bilder[int(wind * 2) % 8], x, y)
        if self.nacht:
            for w in self.wuermchen:
                t = self.zeit * w[3] + w[2]
                hell = math.sin(t * 1.6)
                if hell > -0.3:
                    self.setze(self.gluehen[min(4, int((hell + 0.3) * 3.9))], round(w[0] + 30 * math.sin(t * 0.43)) - 9, round(w[1] + 16 * math.sin(t * 0.71)) - 9)
            return
        for f in self.falter:
            f[5] += dt
            dx, dy = f[3] - f[1], f[4] - f[2]
            weit = math.hypot(dx, dy)
            if weit < 8:
                f[3], f[4] = self.zufall.uniform(10, 440), self.zufall.uniform(80, 250)
            else:
                f[1] += dx / weit * 24 * dt
                f[2] += dy / weit * 24 * dt
            self.setze(f[0][int(f[5] * 8) % 4], round(f[1] + 5 * math.sin(f[5] * 1.9)), round(f[2] + 7 * math.sin(f[5] * 2.7)))
        self.biene.bewege(dt)
        self.setze(*self.biene.lage())


SZENEN = {"fische": aquarium.Aquarium, "uboote": UBoote, "wale": Wale, "segeln": Segeln, "mars": Mars, "wiese": Wiese}
