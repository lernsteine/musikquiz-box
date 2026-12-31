# Musikquiz-Box - erzeugt die Signaltoene
import math
import os
import struct
import wave

RATE = 44100
LAUT = 9000             # hoechstens 32000
TOENE = {"ton_erkannt.wav": [(1047, 0.09), (1568, 0.16)],
         "ton_bereit.wav": [(523, 0.12), (659, 0.12), (784, 0.25)],
         "ton_aus.wav": [(784, 0.15), (659, 0.15), (523, 0.35)]}

for datei, noten in TOENE.items():
    daten = []
    for hz, sekunden in noten:
        n = int(RATE * sekunden)
        for i in range(n):
            huelle = min(1, i / 400, (n - i) / 1500)
            daten += [int(LAUT * huelle * math.sin(2 * math.pi * hz * i / RATE))] * 2
    with wave.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), datei), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(struct.pack("<%dh" % len(daten), *daten))
