# Musikquiz-Box - nimmt auf, was jemand sagt, und hoert von allein auf
import io
import re
import subprocess
import time
import wave

import numpy as np

RATE, BLOCK = 16000, 1600       # 0,1 Sekunden je Block
LAENGSTE, STILLE, WARTEN = 9.0, 1.3, 6.0


def karten(befehl):
    try:
        text = subprocess.run([befehl, "-l"], capture_output=True, text=True, timeout=5, env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"}).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return [(int(a), int(b)) for a, b in re.findall(r"^card (\d+):.*?device (\d+):", text, re.M)]


def finde():
    # Ein eigenes USB-Mikrofon zuerst, sonst der Mikrofoneingang der Soundkarte
    ein, aus = karten("arecord"), {k for k, _ in karten("aplay")}
    ein.sort(key=lambda k: k[0] in aus)
    return "plughw:%d,%d" % ein[0] if ein else None


def nimm_auf(geraet, weiter, fertig):
    # weiter() False: abgebrochen. fertig() True: jemand hat auf Fertig getippt. -> WAV, None = nichts gehoert
    p = subprocess.Popen(["arecord", "-q", "-D", geraet, "-f", "S16_LE", "-r", str(RATE), "-c", "1", "-t", "raw"], stdout=subprocess.PIPE)
    bloecke, grund, gehoert, still, beginn = [], [], False, 0.0, time.monotonic()
    try:
        while weiter() and time.monotonic() - beginn < LAENGSTE + 2:
            roh = p.stdout.read(BLOCK * 2)
            if len(roh) < BLOCK * 2:
                break
            bloecke.append(roh)
            x = np.frombuffer(roh, np.int16).astype(np.float32)
            laut = float(np.sqrt(((x - x.mean()) ** 2).mean()))
            if len(bloecke) > 2:                # das Knacken beim Einschalten zaehlt nicht
                grund.append(laut)
            ruhe = float(np.percentile(grund[-40:], 20)) if len(grund) >= 3 else 1e9
            if laut > max(3 * ruhe, 250):
                gehoert, still = True, 0.0
            else:
                still += BLOCK / RATE
            dauer = len(bloecke) * BLOCK / RATE
            if fertig() or (gehoert and still >= STILLE) or dauer >= LAENGSTE or (not gehoert and dauer >= WARTEN):
                gehoert = gehoert or fertig()
                break
    finally:
        p.terminate()
        p.wait()
    if not weiter() or not gehoert or len(bloecke) < 4:
        return None
    ausgabe = io.BytesIO()
    with wave.open(ausgabe, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(bloecke))
    return ausgabe.getvalue()
