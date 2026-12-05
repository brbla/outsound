# OutSound – Sonos as a speaker for your Linux computer

**Česky:** [README.md](README.md)

Plays sound from a Linux computer (CachyOS, Arch, KDE) to **Sonos** speakers (IKEA Symfonisk
included) over AirPlay. **OutSound** is a simple window where you choose:

- **where the sound plays:** a Sonos, the computer's speakers, or a monitor or TV over HDMI. The
  list updates by itself, a switched-off Sonos is greyed out, and **Search the network** asks the
  network right away,
- **the volume,**
- **the Sonos delay (buffer):** a longer buffer means fewer dropouts on weak Wi-Fi, but the sound
  starts later.

The **buttons on the Sonos** work too: volume + and −, and play/pause.

The app is in English, or in Czech on a Czech system.

![](docs/outsound-en.png)

The detailed guide (how it works, the manual steps without the app, the PipeWire fixes and
troubleshooting) is in Czech: [docs/navod.md](docs/navod.md).

## Installation

For CachyOS and Arch with PipeWire. The computer must be on the same network as the Sonos.

```sh
sudo pacman -S --needed python-pyqt6 base-devel git openssl
git clone https://github.com/brbla/outsound.git
cd outsound
./install.sh
```

**Firewall.** If you have one enabled, let the Sonos reach the computer. Without the first rule
the Sonos won't connect, without the second its buttons won't work. Replace `192.168.1.0/24`
with your home network.

```sh
sudo ufw allow from 192.168.1.0/24 proto udp to any port 6001:6010 comment 'AirPlay (PipeWire RAOP)'
sudo ufw allow from 192.168.1.0/24 proto tcp to any port 3689 comment 'AirPlay DACP (Sonos buttons)'
```

**Restart audio.** Music stops for a few seconds, then the Sonos shows up among the outputs.

```sh
systemctl --user restart pipewire pipewire-pulse wireplumber
```

Optionally, turn off Wi-Fi power saving, which causes short dropouts:

```sh
sudo cp config/wifi-powersave-off.conf /etc/NetworkManager/conf.d/
sudo systemctl restart NetworkManager
```

## What the installer does

It needs no `sudo` and keeps everything in your home folder:

| What | Where |
| --- | --- |
| Finding AirPlay speakers, Sonos buffer | `~/.config/pipewire/pipewire.conf.d/raop-discover.conf` |
| Fixed `raop-sink` module | `~/.local/lib/pipewire-0.3-raopfix/` |
| Loading the fixed module | `~/.config/systemd/user/pipewire.service.d/raop-retransmit.conf` |
| The app | `~/.local/bin/outsound`, `~/.local/share/applications/outsound.desktop` |
| Sonos buttons (service) | `~/.local/bin/outsound-buttons`, `~/.config/systemd/user/outsound-buttons.service` |

**Why a fixed module.** PipeWire 1.6 has two bugs in its AirPlay module that make a Sonos go
silent:

1. The module doesn't resend packets lost on Wi-Fi.
2. When another audio device wakes up (microphone, speakers, HDMI), the audio timestamps jump
   and the Sonos goes quiet.

Both are fixed in PipeWire on GitLab (commits `d56d5fa8` and `593bfe23`), but not in a release
yet. The fixes are in `fix/`.

**Why a service for the buttons.** With AirPlay, a Sonos doesn't change its own volume. A button
press is sent to the computer (the DACP protocol), and the computer decides the volume. PipeWire
doesn't accept these requests. So `fix/raop-dacp.patch` tells the Sonos where to send them, and
the `outsound-buttons` service receives them on port 3689. Each press moves the volume by 5 %,
play and pause control the player (a browser, say). To see what the service received:
`journalctl --user -u outsound-buttons`.

## After a PipeWire update

The fixed module is built for one specific PipeWire version. After the `pipewire` package is
updated, run `./install.sh` again and restart audio.

If the script says the `raop-retransmit` or `rtp-timestamp-continuity` fix can't be applied,
the new PipeWire most likely includes it already. Remove it from `fix/build-module.sh`.

## Uninstall

```sh
rm ~/.config/systemd/user/pipewire.service.d/raop-retransmit.conf   # fixed module
rm -r ~/.local/lib/pipewire-0.3-raopfix
rm ~/.config/pipewire/pipewire.conf.d/raop-discover.conf            # AirPlay outputs
systemctl --user disable --now outsound-buttons                        # buttons
rm ~/.config/systemd/user/outsound-buttons.service ~/.local/bin/outsound-buttons
rm ~/.local/bin/outsound ~/.local/share/applications/outsound.desktop
systemctl --user daemon-reload
systemctl --user restart pipewire pipewire-pulse wireplumber
```

## License

MIT, like PipeWire, which the fixed module comes from.
