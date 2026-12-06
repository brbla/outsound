#!/bin/sh
# Installs everything for the current user, so that it works on the first try:
#   0. finds what is missing (packages, Avahi, firewall rules), says what it will do
#      and asks ONCE; the sudo password is typed by you
#   1. AirPlay outputs in PipeWire (Sonos found automatically on the home network)
#   2. the fixed raop-sink module (no dropouts), built for the installed PipeWire
#   3. the "OutSound" app (menu entry + ~/.local/bin/outsound)
#   4. outsound-buttons: volume/play buttons on the Sonos during AirPlay (user service)
#   5. firewall rules for the real home network (ufw / firewalld), if a firewall is on
#   6. restarts the audio and checks that the Sonos outputs appeared
# Safe to run again: it only does what is missing.   ./install.sh -y = yes to all
set -e
cd "$(dirname "$0")"

YES=0
case "$1" in -y|--yes) YES=1 ;; esac

# ask "question" -> 0 for yes. Without a terminal (and without -y) the answer is no.
ask() {
    [ "$YES" = 1 ] && return 0
    [ -t 0 ] || return 1
    printf '%s [A/n] ' "$1"
    read -r answer || return 1
    case "$answer" in [nN]*) return 1 ;; *) return 0 ;; esac
}

# ---- 0. what is missing, the plan, one question --------------------------------
pw_moddir() {
    pkg-config --variable=moduledir libpipewire-0.3 2>/dev/null || echo /usr/lib/pipewire-0.3
}
check_missing() {
    missing=
    python3 -c 'import PyQt6.QtWidgets' 2>/dev/null || missing="$missing python-pyqt6"
    for c in gcc make pkg-config; do command -v $c >/dev/null || { missing="$missing base-devel"; break; }; done
    command -v git >/dev/null || missing="$missing git"
    { command -v pipewire >/dev/null && pkg-config --exists libpipewire-0.3 2>/dev/null; } || missing="$missing pipewire"
    pkg-config --exists openssl 2>/dev/null || missing="$missing openssl"
    # raop-discover and raop-sink are not in "pipewire" on Arch, but in pipewire-zeroconf.
    # Without raop-discover PipeWire would not start at all (no sound).
    [ -e "$(pw_moddir)/libpipewire-module-raop-discover.so" ] || missing="$missing pipewire-zeroconf"
    command -v pactl >/dev/null || missing="$missing libpulse"
    command -v avahi-browse >/dev/null || missing="$missing avahi"
    return 0
}

echo "== 0/6 Kontrola"
check_missing
if [ -n "$missing" ] && ! command -v pacman >/dev/null; then
    echo "Chybí:$missing" >&2
    echo "Tohle není Arch/CachyOS: nainstaluj ekvivalenty těch balíčků sám a spusť ./install.sh znovu." >&2
    exit 1
fi
avahi_off=0
systemctl is-active --quiet avahi-daemon 2>/dev/null || avahi_off=1

# The home network = the network of the interface with the default route (not the
# first private network in the list: Docker, VPN or libvirt bridges sort before it).
dev=$(ip -4 route show default 2>/dev/null | awk '{for (i = 1; i < NF; i++) if ($i == "dev") {print $(i+1); exit}}')
net=
[ -n "$dev" ] && net=$(ip -4 route show scope link dev "$dev" 2>/dev/null | awk '$1 ~ /\// {print $1; exit}')
if systemctl is-active --quiet ufw 2>/dev/null; then
    fw=ufw
elif systemctl is-active --quiet firewalld 2>/dev/null; then
    fw=firewalld
else
    fw=
fi

echo
echo "Udělám tohle:"
[ -n "$missing" ] && echo " • nainstaluju balíčky (sudo):$missing"
[ "$avahi_off" = 1 ] && echo " • zapnu Avahi, bez něj se Sonos v síti nenajde (sudo systemctl enable --now avahi-daemon)"
echo " • zapnu AirPlay výstupy, přeložím opravený modul raop-sink (stáhne zdroj PipeWire),"
echo "   nainstaluju aplikaci OutSound a službu pro tlačítka na Sonosu"
[ -n "$fw" ] && [ -n "$net" ] &&
    echo " • povolím ve firewallu $fw AirPlay z domácí sítě $net (rozhraní $dev) (sudo)"
echo " • restartuju zvuk: hudba se na pár sekund přeruší"
echo
if ! ask "Pokračovat?"; then
    echo "Nic jsem neměnil. Spusť ./install.sh v terminálu (nebo ./install.sh -y)." >&2
    exit 1
fi

if [ -n "$missing" ]; then
    echo "== Instaluji balíčky:$missing"
    # shellcheck disable=SC2086
    if ! sudo pacman -S --needed $missing; then
        echo "Instalace se nepovedla. Když pacman hlásí chybu 404 nebo konflikt verzí, je databáze" >&2
        echo "balíčků zastaralá: aktualizuj nejdřív celý systém (sudo pacman -Syu) a spusť ./install.sh znovu." >&2
        exit 1
    fi
    check_missing
    if [ -n "$missing" ]; then
        echo "Pořád chybí:$missing. Bez nich to nebude fungovat." >&2
        exit 1
    fi
fi
if [ "$avahi_off" = 1 ]; then
    sudo systemctl enable --now avahi-daemon ||
        echo "   Avahi se nezapnulo, Sonos se nenajde. Zkus: sudo systemctl enable --now avahi-daemon" >&2
fi

# ---- 1. AirPlay outputs -----------------------------------------------------
echo "== 1/6 AirPlay výstupy"
conf="$HOME/.config/pipewire/pipewire.conf.d/raop-discover.conf"
if [ ! -e "$conf" ]; then
    install -Dm644 config/raop-discover.conf "$conf"
elif grep -q 'libpipewire-module-raop-discover' "$conf" && ! grep -q 'ifexists' "$conf"; then
    # older install: make the module optional, so that PipeWire still starts without it
    sed -i 's/^\([[:space:]]*\)\({[[:space:]]*name = libpipewire-module-raop-discover\)[[:space:]]*$/\1\2\n\1    flags = [ ifexists nofail ]/' "$conf"
    echo "   $conf: modul je teď volitelný (flags = [ ifexists nofail ])"
else
    echo "   $conf už existuje, nechávám ho být"
fi

# ---- 2. fixed module --------------------------------------------------------
echo "== 2/6 Opravený modul raop-sink (stahuje zdroj PipeWire, chvíli to trvá)"
fix/build-module.sh --install >/dev/null

# ---- 3. app -----------------------------------------------------------------
echo "== 3/6 Aplikace OutSound"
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

# ---- 4. buttons -------------------------------------------------------------
echo "== 4/6 Tlačítka na Sonosu (služba outsound-buttons)"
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

# ---- 5. firewall ------------------------------------------------------------
echo "== 5/6 Firewall"
if [ -z "$fw" ]; then
    echo "   ufw ani firewalld neběží, není co nastavovat."
elif [ -z "$net" ]; then
    echo "   Nepodařilo se zjistit domácí síť (žádná výchozí trasa). Pravidla nastav podle README." >&2
elif [ "$fw" = ufw ]; then
    # ufw skips rules that already exist
    sudo sh -c "ufw allow from $net proto udp to any port 6001:6010 comment 'AirPlay (PipeWire RAOP)' && ufw allow from $net proto tcp to any port 3689 comment 'AirPlay DACP (Sonos buttons)'" ||
        echo "   Pravidla se nepřidala. Bez nich Sonos mlčí a asi za 30 s zmizí. Viz README, Firewall." >&2
else
    # rich rules in the default zone: only this network, zones stay as they are
    sudo sh -c "firewall-cmd --permanent --add-rich-rule='rule family=ipv4 source address=$net port port=6001-6010 protocol=udp accept' && firewall-cmd --permanent --add-rich-rule='rule family=ipv4 source address=$net port port=3689 protocol=tcp accept' && firewall-cmd --reload" ||
        echo "   Pravidla se nepřidala. Bez nich Sonos mlčí a asi za 30 s zmizí. Viz README, Firewall." >&2
fi

# ---- 6. restart and check ---------------------------------------------------
echo "== 6/6 Restart zvuku"
units="pipewire.socket pipewire.service pipewire-pulse.socket pipewire-pulse.service wireplumber.service"
# reset-failed: after a failed start (start-limit-hit) a plain restart is refused
# shellcheck disable=SC2086
systemctl --user reset-failed $units 2>/dev/null || true
systemctl --user restart pipewire pipewire-pulse wireplumber || true
printf '   Čekám na výstupy AirPlay'
n=0
for _ in 1 2 3 4 5 6 7 8 9 10; do
    sleep 1; printf '.'
    n=$(pactl list sinks short 2>/dev/null | grep -c raop_sink || true)
    [ "$n" -gt 0 ] && break
done
echo
if ! systemctl --user is-active --quiet pipewire; then
    echo "   PipeWire se nespustil. Log: journalctl --user -u pipewire -n 30" >&2
    exit 1
elif [ "$n" -gt 0 ]; then
    echo "   Výstupů AirPlay: $n. Hotovo, spusť z nabídky aplikaci „OutSound“."
else
    echo "   Zvuk běží, ale AirPlay výstup zatím žádný. Je Sonos zapnutý a ve stejné síti?"
    echo "   Zkus avahi-browse -rt _raop._tcp. Aplikace „OutSound“ taky napoví, co chybí."
fi
