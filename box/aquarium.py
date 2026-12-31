# Musikquiz-Box - Aquarium als Bildschirmschoner. Zeichnet nur, was sich bewegt, damit der Pi hinterherkommt
import math
import random

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

B, H, X = 480, 320, 4           # X: vierfach groesser gezeichnet und verkleinert, damit die Raender glatt sind
BODEN = 272                     # hier beginnt der Sand
NACHT = (0.46, 0.58, 0.74)      # abends etwas gedimmt und blau
SCHLAEGE = (1.0, 0.82, 0.62, 0.82)      # Laenge der Schwanzflosse in den vier Bildern
# Art: Laenge, Hoehe (Anteil der Laenge), Ruecken, Bauch, Flossen, Muster, Musterfarbe
ARTEN = {
    "clown": (66, 0.46, "#ee6a14", "#ffa53a", "#f07a1c", "baender", "#fff6ea"),
    "doktor": (74, 0.50, "#1d49c8", "#3f7df0", "#ffd21f", "bogen", "#0c1440"),
    "falter": (58, 0.72, "#f7c313", "#ffe777", "#fff3b0", "streifen", "#2a2a2a"),
    "kaiser": (70, 0.62, "#5a2aa8", "#b064e0", "#ff8bc4", "linien", "#ffd35c"),
    "gruen": (52, 0.44, "#17966b", "#8fe0a0", "#f4e06a", "punkte", "#eafbe0"),
    "neon": (28, 0.30, "#27b7e6", "#e9f3f5", "#dff2f8", "neon", "#e8283c"),
}


def farbe(text):
    return np.array([int(text[i:i + 2], 16) for i in (1, 3, 5)], np.float32)


def verlauf(breite, hoehe, oben, unten):
    t = np.linspace(0, 1, hoehe)[:, None, None]
    return Image.fromarray(np.broadcast_to(farbe(oben) * (1 - t) + farbe(unten) * t, (hoehe, breite, 3)).astype(np.uint8), "RGB")


def fisch(art, groesse, schlag):
    # Schaut nach rechts, durchsichtiger Hintergrund
    laenge, anteil, ruecken, bauch, flosse, muster, zweite = ARTEN[art]
    l = laenge * groesse * X
    h = l * anteil
    b, hoch = int(l * 1.06), int(h * 1.7)
    my = hoch / 2
    schwanz = l * 0.26 * schlag             # der Schwanz schwingt zur Seite: von hier aus wird er kuerzer
    hinten = l * 0.27
    nase = l * 1.02
    bild = Image.new("RGBA", (b, hoch), (0, 0, 0, 0))
    d = ImageDraw.Draw(bild)
    dunkel = tuple(int(w * 0.72) for w in farbe(flosse))

    def kontur(faktor=1.0):
        punkte = []
        for i in range(41):
            t = i / 40
            punkte.append((hinten - l * 0.03 + (nase - hinten + l * 0.03) * t, h / 2 * faktor * (math.sin(math.pi * min(1, 0.06 + 0.94 * t) ** 0.86) ** 0.72 if t < 1 else 0)))
        return [(x, my - y) for x, y in punkte] + [(x, my + y * 0.94) for x, y in reversed(punkte)]
    # Flossen hinter dem Koerper
    ende = hinten - schwanz
    d.polygon([(hinten + l * 0.06, my), (ende, my - h * 0.46), (ende + schwanz * 0.28, my), (ende, my + h * 0.46)], fill=flosse)
    for k in (-0.26, 0.26):
        d.line([(hinten, my), (ende + schwanz * 0.12, my + h * k * 1.3)], fill=dunkel, width=X // 2)
    d.polygon([(l * 0.76, my - h * 0.40), (l * 0.52, my - h * 0.78), (l * 0.36, my - h * 0.60), (l * 0.34, my - h * 0.2)], fill=flosse)
    d.polygon([(l * 0.66, my + h * 0.38), (l * 0.44, my + h * 0.74), (l * 0.36, my + h * 0.2)], fill=flosse)
    # Koerper mit Verlauf und Muster, beides auf die Form zugeschnitten
    form = Image.new("L", bild.size, 0)
    ImageDraw.Draw(form).polygon(kontur(), fill=255)
    haut = Image.new("RGB", bild.size)
    haut.paste(verlauf(b, int(h), ruecken, bauch), (0, int(my - h / 2)))
    z = ImageDraw.Draw(haut)
    if muster == "baender":
        for x, w in ((0.40, 0.045), (0.60, 0.06), (0.80, 0.05)):
            z.line([(l * (x + 0.02), 0), (l * (x - 0.02), my), (l * (x + 0.02), hoch)], fill="#3a1606", width=int(l * (w + 0.035)), joint="curve")
            z.line([(l * (x + 0.02), 0), (l * (x - 0.02), my), (l * (x + 0.02), hoch)], fill=zweite, width=int(l * w), joint="curve")
    elif muster == "bogen":
        z.arc((l * 0.30, my - h * 0.40, l * 0.90, my + h * 0.55), 185, 340, fill=zweite, width=int(h * 0.15))
        z.polygon([(l * 0.24, my - h * 0.1), (l * 0.42, my), (l * 0.24, my + h * 0.1)], fill=flosse)
    elif muster == "streifen":
        for x in (0.48, 0.66):
            z.line([(l * x, 0), (l * (x - 0.05), hoch)], fill=zweite, width=int(l * 0.045))
        z.line([(l * 0.88, 0), (l * 0.86, hoch)], fill=zweite, width=int(l * 0.07))
    elif muster == "linien":
        for k in range(-3, 4):
            z.line([(l * 0.24, my + k * h * 0.15), (l * 0.55, my + k * h * 0.13), (l * 0.82, my + k * h * 0.07)], fill=zweite, width=int(h * 0.045), joint="curve")
    elif muster == "punkte":
        for i in range(9):
            x, y, r = l * (0.36 + 0.055 * i), my + h * 0.24 * math.sin(i * 2.4), h * 0.055
            z.ellipse((x - r, y - r, x + r, y + r), fill=zweite)
    elif muster == "neon":
        z.rectangle((0, my, l * 0.62, hoch), fill=zweite)
    bild.paste(haut, (0, 0), form)
    d = ImageDraw.Draw(bild)
    if muster != "neon":                    # Brustflosse und Maul
        d.polygon([(l * 0.68, my + h * 0.06), (l * 0.50, my + h * (0.02 + 0.16 * schlag)), (l * 0.54, my + h * 0.26)], fill=flosse, outline=dunkel)
        d.arc((l * 0.93, my - h * 0.02, l * 1.03, my + h * 0.14), 70, 170, fill="#3a2418", width=X // 2)
    r = max(h * 0.085, 1.5 * X)
    ax, ay = l * 0.855, my - h * 0.11
    d.ellipse((ax - r, ay - r, ax + r, ay + r), fill="#ffffff")
    d.ellipse((ax - r * 0.45, ay - r * 0.65, ax + r * 0.85, ay + r * 0.65), fill="#10131c")
    d.ellipse((ax + r * 0.05, ay - r * 0.5, ax + r * 0.45, ay - r * 0.1), fill="#ffffff")
    return bild.resize((b // X, hoch // X), Image.LANCZOS)


def pflanze(hoehe, breite, halme, f, phase):
    # Halme, die sich in der Stroemung wiegen
    bild = Image.new("RGBA", (breite * X, hoehe * X), (0, 0, 0, 0))
    d = ImageDraw.Draw(bild)
    zufall = random.Random(halme * 7 + hoehe)
    for i in range(halme):
        fuss = breite * (0.25 + 0.5 * i / max(1, halme - 1))
        lang, eigen = hoehe * zufall.uniform(0.62, 0.97), zufall.uniform(0, 1.2)
        ton = tuple(int(w * zufall.uniform(0.75, 1.1)) if w < 230 else int(w) for w in farbe(f))
        links, rechts = [], []
        for k in range(13):
            t = k / 12
            x = fuss + breite * 0.16 * t * math.sin(phase * 2 * math.pi + eigen + 2.6 * t) + (i / max(1, halme - 1) - 0.5) * breite * 0.3 * t
            dick = breite * 0.052 * (1 - t) ** 0.6 * (1 + 0.35 * math.sin(k * 2.2))
            links.append(((x - dick) * X, (hoehe - lang * t) * X))
            rechts.append(((x + dick) * X, (hoehe - lang * t) * X))
        d.polygon(links + rechts[::-1], fill=ton + (255,))
    return bild.resize((breite, hoehe), Image.LANCZOS)


def blase(r):
    bild = Image.new("RGBA", (2 * r * X + 2 * X,) * 2, (0, 0, 0, 0))
    d = ImageDraw.Draw(bild)
    e = 2 * r * X + X
    d.ellipse((X, X, e, e), fill=(210, 240, 255, 60), outline=(230, 250, 255, 200), width=X)
    d.ellipse((e * 0.28, e * 0.22, e * 0.50, e * 0.44), fill=(255, 255, 255, 230))
    return bild.resize((2 * r + 2,) * 2, Image.LANCZOS)


def schnecke():
    bild = Image.new("RGBA", (34 * X, 24 * X), (0, 0, 0, 0))
    d = ImageDraw.Draw(bild)

    def oval(x, y, rx, ry, **w):
        d.ellipse(((x - rx) * X, (y - ry) * X, (x + rx) * X, (y + ry) * X), **w)
    d.rounded_rectangle((3 * X, 18 * X, 31 * X, 23 * X), 3 * X, fill="#a8703c")
    d.polygon([(24 * X, 20 * X), (27 * X, 11 * X), (31 * X, 12 * X), (31 * X, 21 * X)], fill="#a8703c")
    for x in (27, 31):
        d.line((x * X, 12 * X, (x + 0.8) * X, 6 * X), fill="#a8703c", width=X)
        oval(x + 0.8, 6, 1.4, 1.4, fill="#2a2018")
    oval(15, 12, 10, 9.5, fill="#c4573a")
    oval(15.5, 12.5, 6.6, 6.2, outline="#7e2f1e", width=X)
    oval(16, 13, 3, 2.8, fill="#7e2f1e")
    return bild.resize((34, 24), Image.LANCZOS)


def becken():
    zufall = random.Random(4)
    bild = verlauf(B, H, "#74d4ea", "#1c6db0")
    licht = Image.new("L", (B, H), 0)
    d = ImageDraw.Draw(licht)
    for x, w, hell in ((60, 34, 46), (170, 22, 34), (265, 44, 50), (390, 26, 36)):      # Sonnenstrahlen
        d.polygon([(x, 0), (x + w, 0), (x + w * 2 - 70, BODEN), (x - 95, BODEN)], fill=hell)
    licht = ImageChops.multiply(licht.filter(ImageFilter.GaussianBlur(9)), Image.fromarray(np.broadcast_to(np.linspace(255, 20, H)[:, None], (H, B)).astype(np.uint8), "L"))
    bild.paste(Image.new("RGB", (B, H), "#ffffff"), (0, 0), licht)
    fern = Image.new("L", (B, H), 0)                                                    # Felsen in der Ferne
    d = ImageDraw.Draw(fern)
    for x, y, r in ((40, 285, 62), (110, 300, 50), (330, 300, 60), (430, 280, 72)):
        d.ellipse((x - r, y - r, x + r, y + r), fill=110)
    bild.paste(Image.new("RGB", (B, H), "#0b3a66"), (0, 0), fern.filter(ImageFilter.GaussianBlur(5)))
    sand = Image.new("L", (B * 2, H * 2), 0)
    ImageDraw.Draw(sand).polygon([(0, H * 2)] + [(x, 2 * (BODEN + 6 * math.sin(x / 130) + 3 * math.sin(x / 47))) for x in range(0, B * 2 + 8, 8)] + [(B * 2, H * 2)], fill=255)
    korn = np.asarray(verlauf(B, H, "#f6e3b4", "#d9b878"), np.float32) + np.random.default_rng(3).normal(0, 7, (H, B, 1))
    streifen = np.asarray(verlauf(B, H - BODEN + 12, "#f6e3b4", "#cda565"), np.float32)
    korn[BODEN - 12:] += streifen - korn[BODEN - 12:].mean(axis=2, keepdims=True) * 0 - np.asarray(verlauf(B, H, "#f6e3b4", "#d9b878"), np.float32)[BODEN - 12:]
    bild.paste(Image.fromarray(np.clip(korn, 0, 255).astype(np.uint8), "RGB"), (0, 0), sand.resize((B, H), Image.LANCZOS))
    # Steine, Koralle und Seestern, wieder vierfach gezeichnet
    vorn = Image.new("RGBA", (B * X, 90 * X), (0, 0, 0, 0))
    d = ImageDraw.Draw(vorn)
    for x, y, rx, ry, f in ((172, 58, 27, 19, "#6f7d8c"), (202, 64, 17, 12, "#8d99a6"), (150, 67, 13, 9, "#5b6876"), (446, 60, 25, 17, "#7a6f86"), (420, 67, 14, 9, "#978ca4")):
        d.ellipse([w * X for w in (x - rx, y - ry, x + rx, y + ry)], fill=f)
        d.ellipse([w * X for w in (x - rx * 0.6, y - ry * 0.78, x + rx * 0.25, y - ry * 0.1)], fill=tuple(min(255, int(w * 1.18)) for w in farbe(f)))

    def ast(x, y, winkel, laenge, dicke):
        x2, y2 = x + laenge * math.sin(winkel), y - laenge * math.cos(winkel)
        d.line((x * X, y * X, x2 * X, y2 * X), fill="#f0607e", width=int(dicke * X))
        d.ellipse([w * X for w in (x2 - dicke / 2, y2 - dicke / 2, x2 + dicke / 2, y2 + dicke / 2)], fill="#ff8ba0" if laenge < 12 else "#f0607e")
        if laenge > 8:
            for k in (-0.45, 0.4):
                ast(x2, y2, winkel + k + zufall.uniform(-0.12, 0.12), laenge * 0.74, dicke * 0.78)
    ast(330, 72, 0.05, 19, 6)
    stern = [((262 + r * math.sin(i * math.pi / 5)) * X, (72 - r * 0.7 * math.cos(i * math.pi / 5)) * X) for i, r in enumerate((11, 4.6) * 5)]
    d.polygon(stern, fill="#ff8a3c", outline="#d8611c")
    vorn = vorn.resize((B, 90), Image.LANCZOS)
    bild.paste(vorn, (0, H - 90), vorn)
    return bild


def rgb565(a):
    a = a.astype(np.uint16)
    return (((a[..., 0] >> 3) << 11) | ((a[..., 1] >> 2) << 5) | (a[..., 2] >> 3)).astype("<u2")


class Stempel:
    # Fertiges Teilbild: Farbe schon mit der Deckkraft malgenommen
    def __init__(self, bild, ton):
        a = np.asarray(bild, np.float32)
        self.rest = (256 - np.rint(a[..., 3:] * 256 / 255)).astype(np.uint16)
        self.farbe = np.rint(a[..., :3] * ton * a[..., 3:] / 255).astype(np.uint16)
        self.h, self.b = a.shape[:2]


class Tier:
    def __init__(self, bilder, tempo, y, zufall, spielraum=16):
        self.bilder, self.tempo, self.zufall, self.spielraum = bilder, tempo, zufall, spielraum
        self.b, self.h = bilder[0][0].b, bilder[0][0].h
        self.nach = zufall.choice((-1, 1))      # Richtung
        self.v = self.nach * tempo
        self.x, self.y, self.ziel = zufall.uniform(0, B - self.b), y, y
        self.takt, self.wende = zufall.uniform(0, 9), zufall.uniform(6, 25)

    def bewege(self, dt):
        self.wende -= dt
        draussen = (self.x < -self.b - 12 and self.nach < 0) or (self.x > B + 12 and self.nach > 0)
        if draussen or (self.wende < 0 and 40 < self.x < B - self.b - 40):
            self.nach, self.wende = -self.nach, self.zufall.uniform(8, 30)
            self.ziel = self.zufall.uniform(22, BODEN - self.h - 12)
        elif self.wende < 0:
            self.wende = 2
        self.v += (self.nach * self.tempo - self.v) * min(1, dt * 1.4)
        self.x += self.v * dt
        self.y += max(-9.0, min(9.0, self.ziel - self.y)) * dt
        self.takt += dt * (1.1 + abs(self.v) / 26)

    def lage(self):
        bild = self.bilder[self.v < 0][int(self.takt * 4) % len(self.bilder[0])]
        return bild, round(self.x), round(self.y + 3 * math.sin(self.takt * 1.3))


class Aquarium:
    def __init__(self, nacht=False, saat=None):
        zufall = self.zufall = random.Random(saat)
        ton = np.array(NACHT if nacht else (1, 1, 1), np.float32)
        self.grund = np.rint(np.asarray(becken(), np.float32) * ton).astype(np.uint8)

        def paar(bilder):
            return [Stempel(b, ton) for b in bilder], [Stempel(b.transpose(Image.FLIP_LEFT_RIGHT), ton) for b in bilder]
        self.fische = []
        for art, groesse, tempo, y in (("kaiser", 1.0, 22, 62), ("doktor", 1.0, 34, 150), ("falter", 1.0, 26, 100), ("clown", 1.0, 30, 205),
                                       ("clown", 0.72, 38, 215), ("gruen", 1.0, 42, 40)):
            self.fische.append(Tier(paar([fisch(art, groesse, s) for s in SCHLAEGE]), tempo, y, zufall))
        neon = paar([fisch("neon", 1.0, s) for s in SCHLAEGE])
        self.leit = Tier(neon, 46, 120, zufall)
        self.schwarm = [(zufall.uniform(-26, 26) - 34 * (i % 3), (i - 3) * 9 + zufall.uniform(-3, 3), zufall.uniform(0, 4)) for i in range(7)]
        self.pflanzen = [([Stempel(pflanze(h, b, n, f, p / 8), ton) for p in range(8)], x, y) for h, b, n, f, x, y in
                         ((150, 74, 5, "#1f9a55", 22, 150), (104, 58, 4, "#58b83a", 82, 190), (128, 66, 5, "#2b8f7a", 368, 168))]
        self.blasen_bilder = [Stempel(blase(r), ton) for r in (2, 3, 5)]
        self.blasen = []
        self.schnecke = paar([schnecke()])
        self.zeit, self.naechste = 0.0, 1.0
        self.alt = []                       # Rechtecke des letzten Bildes
        self.bild = self.grund.copy()

    def setze(self, s, x, y):
        x0, y0, x1, y1 = max(0, x), max(0, y), min(B, x + s.b), min(H, y + s.h)
        if x0 >= x1 or y0 >= y1:
            return
        wo = self.bild[y0:y1, x0:x1]
        teil = slice(y0 - y, y1 - y), slice(x0 - x, x1 - x)
        wo[:] = s.farbe[teil] + ((wo * s.rest[teil]) >> 8)
        self.neu.append((x0, y0, x1, y1))

    def weiter(self, dt):
        # Rechnet das naechste Bild und liefert die geaenderten Rechtecke
        dt = min(dt, 0.4)                   # nach einer Pause nicht springen
        self.zeit += dt
        for x0, y0, x1, y1 in self.alt:
            self.bild[y0:y1, x0:x1] = self.grund[y0:y1, x0:x1]
        alt, self.neu = self.alt, []
        weg = (self.zeit * 3.5) % 1040          # die Schnecke kriecht hin und zurueck
        self.setze(self.schnecke[weg >= 520][0], round((weg if weg < 520 else 1040 - weg) - 36), 291)
        for i, (bilder, x, y) in enumerate(self.pflanzen):
            self.setze(bilder[int(self.zeit * 2.2 + i * 3) % 8], x, y)
        self.leit.bewege(dt)
        bilder, x, y = self.leit.bilder, self.leit.x, self.leit.y
        links = self.leit.v < 0
        for dx, dy, versatz in self.schwarm:
            t = self.zeit + versatz
            self.setze(bilder[links][int(t * 7) % 4], round(x + (-dx if links else dx) + 5 * math.sin(t * 0.9)), round(y + dy + 4 * math.sin(t * 1.4)))
        for f in self.fische:
            f.bewege(dt)
            self.setze(*f.lage())
        self.naechste -= dt
        if self.naechste < 0:               # eine kleine Kette von Blasen, mal vom Boden, mal von einem Fisch
            self.naechste = self.zufall.uniform(1.5, 5)
            f = self.zufall.choice(self.fische)
            bx, by = (f.x + (f.b if f.v > 0 else 0), f.y + f.h / 2) if 0 < f.x < B - f.b and self.zufall.random() < 0.6 else (self.zufall.choice((176, 440)), 268)
            self.blasen += [[bx, by + 13 * k, self.zufall.randrange(3), self.zufall.uniform(0, 6)] for k in range(self.zufall.randint(1, 4))]
        for b in self.blasen:
            b[1] -= (26 + 7 * b[2]) * dt
            self.setze(self.blasen_bilder[b[2]], round(b[0] + 4 * math.sin(self.zeit * 2 + b[3])), round(b[1]))
        self.blasen = [b for b in self.blasen if b[1] > -14]
        self.alt = self.neu
        return alt + self.neu

    def male(self, feld, rechtecke, drehen=0):
        # Schreibt die geaenderten Stellen in den Bildspeicher des Displays
        for x0, y0, x1, y1 in rechtecke:
            teil = rgb565(self.bild[y0:y1, x0:x1])
            if drehen:
                feld[H - y1:H - y0, B - x1:B - x0] = teil[::-1, ::-1]
            else:
                feld[y0:y1, x0:x1] = teil
