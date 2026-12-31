# Musikquiz-Box

Ein günstiges Musikquiz zum Selberbauen: ein Raspberry Pi, eine kleine Kamera, ein Touchdisplay und ein Lautsprecher.
Die Box spielt ein Lied, alle raten Titel, Interpret und Jahr, dann kommt die Auflösung.
Kein Abo, kein Konto, keine App. Nebenbei ist sie Internetradio und Wetteranzeige.

*A low-cost, self-built music quiz box for the Raspberry Pi (German user interface).*

![Startseite, Quizkarte, Auflösung, Radio-Quiz und Wetter auf dem Display](bilder/display.png)

## Zwei Arten zu spielen

**Radio-Quiz, ganz ohne Karten.** Rubrik wählen (Gemischt, 80er/90er, 2000 bis 2025, Indie), die Box sucht ein
Lied im Internetradio. Stopp drücken, raten, *Auflösung* antippen: Titel, Interpret, Jahr und ein kurzer Text aus Wikipedia.
Niemand kennt die Lieder vorher.

**Texte immer auf Deutsch.** Gibt es zu einem Lied keinen deutschen Wikipedia-Artikel, übersetzt ein eigener FredKI-Agent den
englischen (Einrichtung siehe unten bei der Kassette). Ohne FredKI bleibt der Text in diesem Fall weg.

**Quizkarten mit eigener Musik.** Vorn ein QR-Code, hinten Jahr, Titel und Interpret. Karte vor die Kamera halten, die Box
spielt das Lied aus dem eigenen Musikordner und verrät nichts. Danach die Karte umdrehen oder am Display *Auflösung*
antippen. Wer mag, legt die Karten nach Jahr in eine Reihe. Das geht auch ohne Internet.

![Vorder- und Rückseiten der Quizkarten](bilder/karten.png)

## Teile

| Teil | Getestet mit | Hinweis |
|---|---|---|
| Raspberry Pi | Pi 2 Model B V1.1 | Ein Pi 3 oder 4 sollte ebenso gehen, ist aber nicht getestet |
| Speicherkarte | microSD, 8 GB | für viel eigene Musik lieber 32 GB |
| Kamera | Pi-Kamera mit OV5647 | eine USB-Webcam geht auch, liest aber schlechter |
| Display | Waveshare 3.5" LCD (A) V3, 480 x 320 | freiwillig, sonst per Handy bedienen |
| Ton | USB-Soundkarte und kleiner Verstärker mit Lautsprecher | aktive Lautsprecher mit Klinke gehen auch |
| Drehregler | KY-040 | freiwillig: laut, leise, drücken für Pause |
| WLAN | beim Pi 2 ein USB-Stick | neuere Pis haben es eingebaut |

**Drehregler anschließen** (Stiftnummern der Pi-Leiste, neben dem Display frei): CLK 29, DT 31, SW 33, + 35, GND 39.
Stift 35 liefert die 3,3 V für den Regler. Vor dem Anschließen den Strom trennen.

## Installieren

1. Mit dem Raspberry Pi Imager **Raspberry Pi OS Lite** auf die Karte schreiben. Dabei Benutzer, WLAN und SSH einrichten.
2. Per SSH verbinden und das Projekt auf den Pi holen:

   ```bash
   sudo apt-get install -y git
   git clone https://github.com/lernsteine/musikquiz-box.git
   cd musikquiz-box
   bash install.sh
   sudo reboot
   ```

Das Programm fragt, ob ein Display dabei ist und ob Spotify eingerichtet werden soll. Fürs Quiz ist Spotify nicht nötig,
siehe [Spotify](#spotify-freiwillig).

Beim ersten Start führt das Display durch das Einrichten der Berührung. Ohne Display geht alles im Browser:
`http://NAME-DES-PI.local:8080`. Diese Seite hat kein Passwort, die Box gehört also nur ins eigene Heimnetz.

Neuere Fassung holen: `git pull && bash install.sh && sudo reboot`. Eigene Einstellungen bleiben erhalten.

> **Ehrlicher Stand:** Die Programme laufen auf einem Pi 2, der Schritt für Schritt eingerichtet wurde. Das
> zusammengefasste `install.sh` ist bisher nur in einer Simulation geprüft, noch nicht auf einem frischen Pi.
> Dasselbe gilt für die Quizkarten mit eigener Musik.

## Karten drucken

Das geht auf jedem PC mit Python, oder direkt auf dem Pi.

1. Eigene Musikdateien (MP3, M4A, OGG, FLAC, WAV) in den Ordner `musik` legen, zum Beispiel von eigenen CDs.
2. Karten erzeugen:

   ```bash
   pip install qrcode pillow mutagen        # nur auf dem PC nötig
   python3 karten/karten_drucken.py
   ```

   Das Programm liest Titel, Interpret und Jahr aus den Dateien und schreibt sie in `musik/lieder.csv`.
3. `lieder.csv` mit Excel oder LibreOffice prüfen. **Vor allem die Jahre:** Bei Sammelalben steht dort oft das Jahr des
   Albums und nicht das des Liedes. Die Spalte `nr` bitte nicht ändern, sie steht im QR-Code.
4. Den Befehl noch einmal starten und `karten.pdf` drucken: beidseitig, **an der langen Kante spiegeln**, Größe 100 %,
   festes und mattes Papier. Zwölf Karten zu 6 x 6 cm passen auf ein Blatt.
5. Wurde am PC gearbeitet, den Ordner `musik` mit `lieder.csv` auf den Pi kopieren:

   ```bash
   scp -r musik BENUTZER@NAME-DES-PI.local:musikquiz-box/
   ```

Kommen später Lieder dazu, behalten die alten Karten ihre Nummer. `--ab 25` druckt nur die neuen ab Nummer 25.
`--befehle` druckt Karten für Pause, Auflösung, Ausschalten und das Radio-Quiz.

Karten etwa 25 bis 35 cm vor die Kamera halten, mit gutem Licht. Im Gehäuse hilft ein fester Kartenhalter.

Damit niemand die Lieder vorher kennt, kann jeder Mitspieler heimlich ein paar beisteuern.

## Einstellungen

- **Am Display** (Zahnrad): WLAN, Aussehen, Standby mit Uhr, Wetter oder Bildschirmschonern, und was nach
  einer Geschichte passiert, zum Beispiel Ausschalten.
- **Bild steht auf dem Kopf:** `DREHEN = 180` oben in `box/anzeige.py`.
- **Kontakt für Musikdatenbanken:** MusicBrainz und Wikipedia möchten wissen, wer anfragt. Wer viel spielt, legt
  `box/kontakt.txt` mit einer Webadresse oder E-Mail an.

## Spotify (freiwillig)

Wer Spotify Premium hat, kann die Box zusätzlich als Musik- und Hörspielbox nutzen: Playlists und Alben am Display wählen
oder einen QR-Code mit einem Spotify-Link zeigen. **Für das Quiz ist das nicht gedacht**, die Box zeigt den Titel sofort an.
Bitte [Rechtliches](#rechtliches) lesen.

Einrichten: `bash install.sh` starten, bei Spotify `j` antworten, neu starten. Der folgende Befehl zeigt einen Code, der
auf [spotify.com/pair](https://spotify.com/pair) eingegeben wird. Das Passwort landet dabei nicht auf der Box.

```bash
journalctl -u alpha-player -n 20
```

**Kassette vorhalten:** Die Box kann eine Hörspielhülle fotografieren und eine **eigene** KI nach dem Titel fragen, um
die Geschichte zu starten. Das geht mit FredKI (auf Basis von MaxKB) und einem Modell, das Bilder versteht. Einrichten mit
`python3 box/fredki.py`. Ohne Einrichtung wird nichts verschickt.
Derselbe Agent übersetzt auch die Texte zu den Quizliedern; dafür geht nur der Wikipedia-Text an ihn.

## Aussehen

![Drei weitere Designs](bilder/designs.png)

![Bildschirmschoner](bilder/bildschirmschoner.png)

## Aufbau

| Datei | Aufgabe |
|---|---|
| `box/quiz.py` | Radio, Radio-Quiz und Webseite |
| `box/anzeige.py` | Display und Berührung |
| `box/qr_scanner.py` | Kamera, QR-Codes |
| `box/regler.py` | Drehregler |
| `box/alpha-wlan`, `box/alpha-wlanwache` | WLAN einrichten und überwachen |
| `box/szenen.py`, `box/aquarium.py` | Bildschirmschoner |
| `box/foto.py`, `box/fredki.py`, `box/mikro.py` | Kassette erkennen |
| `box/lieder.py` | Liederliste für die Karten |
| `karten/` | Quizkarten drucken |
| `musik/` | eigene Musik, bleibt immer auf dem eigenen Gerät |

Klemmt etwas, hilft das Protokoll: `journalctl -u alpha-quiz -u alpha-scanner -u alpha-anzeige -n 50`

## Rechtliches

Ein privates Bastelprojekt ohne Gewähr. Bitte selbst prüfen, was erlaubt ist.

- **Eigene Musik:** Nur Musik verwenden, die rechtmäßig erworben ist, und die Dateien nicht mit den Karten weitergeben.
  Der Ordner `musik` wird nie mit hochgeladen.
- **Spotify:** Der Player [go-librespot](https://github.com/devgianlu/go-librespot) (GPL 3) ist inoffiziell und wird nur auf
  Wunsch bei der Installation von dort geladen. Er kann jederzeit ausfallen, die Nutzung geschieht auf eigenes Risiko für das
  Konto. Die [Entwicklerregeln von Spotify](https://developer.spotify.com/policy) schließen Spiele und Quizze mit ihren
  Inhalten aus. Deshalb kommt das Quiz ohne Spotify aus.
- **Radio:** Aufnahmen sind abgeschaltet. Der Schalter `AUFNEHMEN` in `box/quiz.py` darf nur an, wenn das am eigenen
  Wohnort erlaubt ist, und die Aufnahmen dürfen nicht weitergegeben werden.
- **Marken:** Das Projekt gehört zu keinem Musikdienst und zu keinem gekauften Musikquiz. Fremde Kartenlisten sind nicht
  enthalten.
- **Daten von:** [radio-browser.info](https://www.radio-browser.info), [MusicBrainz](https://musicbrainz.org),
  [Wikipedia](https://www.wikipedia.org), Wetter von [Open-Meteo](https://open-meteo.com) (CC BY 4.0, nur nichtkommerziell frei).

Eigener Code: [MIT-Lizenz](LICENSE).
