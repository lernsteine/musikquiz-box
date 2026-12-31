#!/bin/bash
# Musikquiz-Box - richtet alles auf dem Raspberry Pi ein. Kann beliebig oft laufen.
# Aufruf als normaler Benutzer (nicht mit sudo):  bash install.sh
set -u
HIER="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BOX="$HIER/box"
SPIELER="$HOME/.local/share/musikquiz-box"
WER="$(id -un)"
VERSION="v0.10.8"
fehler() { echo; echo "=== FEHLER: $1 ==="; exit 1; }

[ "$(id -u)" != 0 ] || fehler "Bitte ohne sudo starten. Das Programm fragt selbst nach dem Passwort"
[ -f "$BOX/anzeige.py" ] || fehler "Der Ordner box fehlt. Bitte das ganze Projekt herunterladen"
case "$HIER$SPIELER" in *[[:space:]%\"\\]*) fehler "Der Pfad $HIER darf keine Leerzeichen oder Sonderzeichen enthalten" ;; esac
case "$(dpkg --print-architecture)" in
  armhf) DATEI=go-librespot_linux_armv6_rpi.tar.gz; SUMME=78b5ce590013c8823390bd00b8cc3bafd1346fc672768a95e04afdcfdc4c1b66 ;;
  arm64) DATEI=go-librespot_linux_arm64.tar.gz; SUMME=eb479598e2fc42654c10541621bb4762d20f3af751d9fe528836b63faa0a6444 ;;
  *) fehler "Das ist kein Raspberry Pi OS (32 oder 64 Bit)" ;;
esac

echo "1/6 Pakete installieren (dauert auf einem alten Pi eine Viertelstunde)"
sudo apt-get update -qq || fehler "Kein Internet?"
sudo apt-get install -y -qq --no-install-recommends python3-opencv python3-picamera2 python3-gpiozero python3-lgpio \
  python3-requests python3-pyzbar python3-qrcode python3-numpy python3-pil python3-mutagen fonts-dejavu-core mpv alsa-utils curl \
  network-manager || fehler "Installation der Pakete"
sudo usermod -aG video,audio,input,gpio,spi "$WER" || fehler "Gruppen"

echo "2/6 Spotify (freiwillig)"
C="$HOME/.config/go-librespot/config.yml"
SPOTIFY=""
if [ -f "$C" ]; then
  SPOTIFY=ja
else
  echo "    Das Quiz braucht kein Spotify. Mit Spotify Premium kann die Box zusaetzlich Alben,"
  echo "    Playlists und Hoerspiele abspielen. Der Player dafuer (go-librespot) ist inoffiziell."
  ANTWORT=""; read -r -p "    Spotify einrichten? (j/n) " ANTWORT || true
  case "$ANTWORT" in [jJ]*) SPOTIFY=ja ;; esac
fi
if [ -n "$SPOTIFY" ]; then
echo "    Player go-librespot $VERSION"
mkdir -p "$SPIELER" "$HOME/.config/go-librespot"
if [ ! -x "$SPIELER/go-librespot" ]; then
  curl -fsSL -o "$SPIELER/player.tar.gz" "https://github.com/devgianlu/go-librespot/releases/download/$VERSION/$DATEI" || fehler "Download des Players"
  echo "$SUMME  $SPIELER/player.tar.gz" | sha256sum -c --quiet || fehler "Der Player ist beschaedigt angekommen"
  tar xzf "$SPIELER/player.tar.gz" -C "$SPIELER" go-librespot || fehler "Auspacken"
  rm -f "$SPIELER/player.tar.gz"
fi
if [ -f "$C" ]; then
  echo "    $C gibt es schon und bleibt, wie sie ist."
else
  cat > "$C" <<'ENDE'
device_name: "Musikquiz-Box"
audio_backend: alsa
audio_device: "alpha"
zeroconf_enabled: false
credentials:
  type: device_auth
server:
  enabled: true
  address: 127.0.0.1
  port: 3678
search:
  enabled: true
metadata:
  enabled: true
ENDE
fi
fi

echo "3/6 Ton"
# Player, Radio und Signaltoene teilen sich eine Soundkarte. USB zuerst, sonst der Kopfhoererausgang
if ! grep -qs "^pcm.alpha " "$HOME/.asoundrc"; then
  KARTE="${KARTE:-}"
  if [ -z "$KARTE" ]; then
    for k in /proc/asound/card[0-9]*; do [ -f "$k/usbid" ] && [ -d "$k/pcm0p" ] && KARTE=$(cat "$k/id") && break; done
  fi
  [ -n "$KARTE" ] || { [ -d /proc/asound/Headphones ] && KARTE=Headphones; }
  [ -n "$KARTE" ] || fehler "Keine Soundkarte gefunden. Bitte anstecken und noch einmal starten"
  echo "    Soundkarte: $KARTE"
  cat >> "$HOME/.asoundrc" <<ENDE
pcm.alpha_mix {
    type dmix
    ipc_key 5678
    slave {
        pcm "hw:CARD=$KARTE,DEV=0"
        format S16_LE
        rate 44100
        channels 2
        period_size 2048
        buffer_size 16384
    }
}
pcm.alpha {
    type plug
    slave.pcm "alpha_mix"
}
ENDE
fi
python3 "$BOX/toene.py" || fehler "Signaltoene"

echo "4/6 Rechte und WLAN-Helfer"
sudo install -m 755 -o root -g root "$BOX/alpha-wlan" /usr/local/sbin/alpha-wlan &&
sudo install -m 755 -o root -g root "$BOX/alpha-wlanwache" /usr/local/sbin/alpha-wlanwache || fehler "WLAN-Helfer"
R=$(mktemp)
cat > "$R" <<ENDE
# Nur diese Befehle darf die Box ohne Passwort ausfuehren
$WER ALL=(root) NOPASSWD: /usr/bin/systemctl poweroff
$WER ALL=(root) NOPASSWD: /usr/bin/systemctl stop alpha-player, /usr/bin/systemctl start alpha-player
$WER ALL=(root) NOPASSWD: /usr/local/sbin/alpha-wlan ""
ENDE
sudo visudo -cf "$R" >/dev/null && sudo install -m 440 -o root -g root "$R" /etc/sudoers.d/musikquiz-box || fehler "Rechte"
rm -f "$R"

echo "5/6 Dienste"
dienst() {  # Name, Beschreibung, After, Ordner, Befehl
  sudo tee "/etc/systemd/system/$1.service" >/dev/null <<ENDE
[Unit]
Description=Musikquiz-Box - $2
After=$3
Wants=network-online.target
StartLimitIntervalSec=0

[Service]
User=$WER
WorkingDirectory=$4
ExecStart=$5
KillSignal=SIGINT
TimeoutStopSec=15
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
ENDE
}
[ -z "$SPOTIFY" ] || dienst alpha-player "Spotify-Player" "network-online.target sound.target" "$SPIELER" "$SPIELER/go-librespot"
dienst alpha-quiz "Radio und Quiz" "network-online.target sound.target" "$BOX" "/usr/bin/python3 -u $BOX/quiz.py"
dienst alpha-scanner "QR-Scanner" "alpha-quiz.service" "$BOX" "/usr/bin/python3 -u $BOX/qr_scanner.py"
dienst alpha-anzeige "Display" "alpha-quiz.service" "$BOX" "/usr/bin/python3 -u $BOX/anzeige.py"
dienst alpha-regler "Drehregler" "alpha-quiz.service" "$BOX" "/usr/bin/python3 -u $BOX/regler.py"
sudo tee /etc/systemd/system/alpha-wlanwache.service >/dev/null <<'ENDE'
[Unit]
Description=Musikquiz-Box - WLAN-Wache
After=NetworkManager.service

[Service]
ExecStart=/usr/local/sbin/alpha-wlanwache
Restart=always
RestartSec=10
Nice=5

[Install]
WantedBy=multi-user.target
ENDE
sudo systemctl daemon-reload
sudo systemctl enable ${SPOTIFY:+alpha-player} alpha-quiz alpha-scanner alpha-anzeige alpha-regler alpha-wlanwache 2>/dev/null || fehler "Dienste"

echo "6/6 Display"
T="${CONFIG_TXT:-/boot/firmware/config.txt}"
if grep -q "^dtoverlay=piscreen" "$T" 2>/dev/null; then
  echo "    Der Treiber ist schon eingetragen."
elif [ -f "$T" ]; then
  echo "    Unterstuetzt wird das Waveshare 3.5 Zoll LCD (A) und baugleiche Displays zum Aufstecken."
  ANTWORT=""; read -r -p "    Ist so ein Display vorgesehen? (j/n) " ANTWORT || true
  case "$ANTWORT" in
    [jJ]*) sudo cp -n "$T" "$T.vor-musikquiz"
           printf '\n[all]\ndtoverlay=piscreen,speed=16000000,rotate=90\n' | sudo tee -a "$T" >/dev/null || fehler "Display-Treiber" ;;
    *) sudo systemctl disable alpha-anzeige 2>/dev/null
       echo "    Dann geht die Bedienung mit dem Handy: http://$(hostname).local:8080" ;;
  esac
fi

echo
echo "=== FERTIG ==="
echo "Jetzt neu starten:            sudo reboot"
if [ -n "$SPOTIFY" ]; then
  echo "Danach Spotify verbinden:     journalctl -u alpha-player -n 20"
  echo "Den Code von dort auf https://spotify.com/pair eingeben (Spotify Premium noetig)."
fi
