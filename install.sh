#!/bin/sh
# Installs everything for the current user (no sudo):
#   1. AirPlay outputs in PipeWire (Sonos found automatically on the home network)
#   2. the fixed raop-sink module (no dropouts), built for the installed PipeWire
#   3. the "OutSound" app (menu entry + ~/.local/bin/outsound)
#   4. outsound-buttons: volume/play buttons on the Sonos during AirPlay (user service)
# The firewall rules need sudo; see README.md.
set -e
cd "$(dirname "$0")"

missing=
python3 -c 'import PyQt6.QtWidgets' 2>/dev/null || missing="$missing python-pyqt6"
for c in gcc pkg-config git; do command -v $c >/dev/null || missing="$missing base-devel git"; done
pkg-config --exists libpipewire-0.3 openssl 2>/dev/null || missing="$missing pipewire openssl"
# raop-discover.conf loads this module as mandatory: without it PipeWire won't start at all
# (no sound, no outputs). On Arch it is in the pipewire-zeroconf package.
pw_moddir=$(pkg-config --variable=moduledir libpipewire-0.3 2>/dev/null || echo /usr/lib/pipewire-0.3)
[ -e "$pw_moddir/libpipewire-module-raop-discover.so" ] || missing="$missing pipewire-zeroconf"
if [ -n "$missing" ]; then
    echo "Nejdřív doinstaluj balíčky:" >&2
    echo "  sudo pacman -S --needed python-pyqt6 base-devel git openssl pipewire-zeroconf" >&2
    exit 1
fi
if ! systemctl is-active --quiet avahi-daemon 2>/dev/null; then
    echo "Pozor: avahi-daemon neběží, Sonos se v síti nenajde. Zapni ho:" >&2
    echo "  sudo systemctl enable --now avahi-daemon" >&2
fi

echo "== 1/4 AirPlay výstupy"
conf="$HOME/.config/pipewire/pipewire.conf.d/raop-discover.conf"
if [ -e "$conf" ]; then
    echo "   $conf už existuje, nechávám ho být"
else
    install -Dm644 config/raop-discover.conf "$conf"
fi

echo "== 2/4 Opravený modul raop-sink (stahuje zdroj PipeWire, chvíli to trvá)"
fix/build-module.sh --install >/dev/null

echo "== 3/4 Aplikace OutSound"
# Older versions were called "Zvuk" (sonos-zvuk, sonos-tlacitka): remove them.
systemctl --user disable --now sonos-tlacitka >/dev/null 2>&1 || true
rm -f "$HOME/.local/bin/sonos-zvuk" "$HOME/.local/bin/sonos-tlacitka" \
      "$HOME/.local/share/applications/sonos-zvuk.desktop" \
      "$HOME/.config/systemd/user/sonos-tlacitka.service"
install -Dm755 app/outsound.py "$HOME/.local/bin/outsound"
mkdir -p "$HOME/.local/share/applications"
cat > "$HOME/.local/share/applications/outsound.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=OutSound
GenericName=Audio output and volume
GenericName[cs]=Výstup a hlasitost zvuku
Comment=Where the sound plays (Sonos, speakers), volume and the Sonos buffer
Comment[cs]=Kam hraje zvuk (Sonos, reproduktory), hlasitost a buffer Sonosu
Exec=$HOME/.local/bin/outsound
Icon=audio-speakers
Terminal=false
Categories=AudioVideo;Audio;
Keywords=sonos;airplay;sound;output;volume;speaker;
Keywords[cs]=sonos;airplay;zvuk;výstup;hlasitost;reproduktor;
EOF
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

echo "== 4/4 Tlačítka na Sonosu (služba outsound-buttons)"
install -Dm755 app/outsound-buttons.py "$HOME/.local/bin/outsound-buttons"
mkdir -p "$HOME/.config/systemd/user"
cat > "$HOME/.config/systemd/user/outsound-buttons.service" <<EOF
[Unit]
Description=Sonos volume buttons during AirPlay (DACP helper)
After=pipewire.service

[Service]
ExecStart=/usr/bin/python3 -u $HOME/.local/bin/outsound-buttons
Restart=on-failure
RestartSec=10

[Install]
WantedBy=default.target
EOF
systemctl --user daemon-reload
systemctl --user enable outsound-buttons >/dev/null 2>&1
systemctl --user restart outsound-buttons

echo
echo "Hotovo. Zbývá restartovat zvuk (hudba se na pár sekund přeruší):"
echo "  systemctl --user restart pipewire pipewire-pulse wireplumber"
echo "Pak spusť z nabídky aplikaci „OutSound“."
