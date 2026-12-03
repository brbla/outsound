#!/bin/sh
# Installs everything for the current user (no sudo):
#   1. AirPlay outputs in PipeWire (Sonos found automatically on the home network)
#   2. the fixed raop-sink module (no dropouts), built for the installed PipeWire
#   3. the "Zvuk" app (menu entry + ~/.local/bin/sonos-zvuk)
#   4. sonos-tlacitka: volume/play buttons on the Sonos during AirPlay (user service)
# The firewall rules need sudo; see README.md.
set -e
cd "$(dirname "$0")"

missing=
python3 -c 'import PyQt6.QtWidgets' 2>/dev/null || missing="$missing python-pyqt6"
for c in gcc pkg-config git; do command -v $c >/dev/null || missing="$missing base-devel git"; done
pkg-config --exists libpipewire-0.3 openssl 2>/dev/null || missing="$missing pipewire openssl"
if [ -n "$missing" ]; then
    echo "Nejdřív doinstaluj balíčky:" >&2
    echo "  sudo pacman -S --needed python-pyqt6 base-devel git openssl" >&2
    exit 1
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

echo "== 3/4 Aplikace Zvuk"
install -Dm755 app/sonos-zvuk.py "$HOME/.local/bin/sonos-zvuk"
mkdir -p "$HOME/.local/share/applications"
cat > "$HOME/.local/share/applications/sonos-zvuk.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Zvuk
GenericName=Výstup a hlasitost zvuku
Comment=Kam hraje zvuk (Sonos, reproduktory), hlasitost a buffer Sonosu
Exec=$HOME/.local/bin/sonos-zvuk
Icon=audio-speakers
Terminal=false
Categories=AudioVideo;Audio;
Keywords=sonos;airplay;hlasitost;reproduktor;
EOF
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

echo "== 4/4 Tlačítka na Sonosu (služba sonos-tlacitka)"
install -Dm755 app/sonos-tlacitka.py "$HOME/.local/bin/sonos-tlacitka"
mkdir -p "$HOME/.config/systemd/user"
cat > "$HOME/.config/systemd/user/sonos-tlacitka.service" <<EOF
[Unit]
Description=Sonos volume buttons during AirPlay (DACP helper)
After=pipewire.service

[Service]
ExecStart=/usr/bin/python3 -u $HOME/.local/bin/sonos-tlacitka
Restart=on-failure
RestartSec=10

[Install]
WantedBy=default.target
EOF
systemctl --user daemon-reload
systemctl --user enable sonos-tlacitka >/dev/null 2>&1
systemctl --user restart sonos-tlacitka

echo
echo "Hotovo. Zbývá restartovat zvuk (hudba se na pár sekund přeruší):"
echo "  systemctl --user restart pipewire pipewire-pulse wireplumber"
echo "Pak spusť z nabídky aplikaci „Zvuk“."
