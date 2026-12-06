# OutSound – Sonos as a speaker for your Linux computer

**Česky:** [níže](#outsound--sonos-jako-reproduktor-počítače-s-linuxem)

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

The story behind it (what broke and how it was fixed):
[How I taught Linux to play to Sonos](https://orif.cz/how-i-taught-linux-to-play-to-sonos/).
The detailed guide (how it works, the manual steps without the app, the PipeWire fixes and
troubleshooting) is in Czech: [docs/navod.md](docs/navod.md).

## Installation

For CachyOS and Arch with PipeWire. The computer must be on the same network as the Sonos.

```sh
sudo pacman -S --needed python-pyqt6 base-devel git openssl pipewire-zeroconf
git clone https://github.com/brbla/outsound.git
cd outsound
./install.sh
```

The script checks what is missing (packages, Avahi, firewall rules for your home network if ufw
or firewalld is on), says what it will do and asks once. Then it installs everything, restarts
audio (music stops for a few seconds) and checks that the Sonos showed up. You type the `sudo`
password yourself; `./install.sh -y` says yes without asking. If something breaks later (a package removed, Avahi
off, the firewall blocking the Sonos), the OutSound window says what's wrong and offers a fix.

**Firewall by hand.** Without the first rule the Sonos won't play, without the second its buttons
won't work. Replace `192.168.1.0/24` with your home network: the one of the interface in
`ip -4 route show default` (`ip -4 route show scope link dev wlan0`, e.g. `192.168.50.0/24`).
With a wrong network the Sonos shows up in the list, but after you pick it, it stays silent and
disappears in ~30 s.

```sh
sudo ufw allow from 192.168.1.0/24 proto udp to any port 6001:6010 comment 'AirPlay (PipeWire RAOP)'
sudo ufw allow from 192.168.1.0/24 proto tcp to any port 3689 comment 'AirPlay DACP (Sonos buttons)'
```

**Restart audio by hand.** `reset-failed` is needed if PipeWire failed to start before.

```sh
systemctl --user reset-failed pipewire.socket pipewire.service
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
updated, run `./install.sh` again.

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

## Thanks

Thanks to Jakub ([@kubva8-max](https://github.com/kubva8-max)) for testing on a fresh install
and fixing the installer.

## License

MIT, like PipeWire, which the fixed module comes from.

---

# OutSound – Sonos jako reproduktor počítače s Linuxem

Pouští zvuk z počítače s Linuxem (CachyOS, Arch, KDE) do reproduktorů **Sonos** (třeba IKEA
Symfonisk) přes AirPlay. Aplikace **OutSound** je jednoduché okno, ve kterém zvolíš:

- **kam hraje zvuk:** Sonos, reproduktory počítače nebo monitor či televize přes HDMI. Seznam se
  obnovuje sám, vypnutý Sonos zešedne a tlačítkem **Hledat zařízení v síti** se síť zeptá hned,
- **hlasitost,**
- **zpoždění Sonosu (buffer):** delší buffer znamená méně výpadků při slabé Wi-Fi, ale zvuk začne hrát později.

Fungují i **tlačítka na Sonosu**: hlasitost + a − a přehrávání či pauza.

![](docs/outsound.png)

Příběh, co se rozbilo a jak se to opravilo:
[Jak jsem naučil Linux hrát do Sonosu](https://orif.cz/cs/jak-jsem-naucil-linux-hrat-do-sonosu/).

**Podrobný návod** (jak to funguje, ruční postup bez aplikace, opravy PipeWire a řešení problémů):
[docs/navod.md](docs/navod.md), online také na https://claude.ai/artifact/1UNSyF7WDsKNkVT7A4cCuc

## Instalace

Postup platí pro CachyOS a Arch s PipeWire. Počítač musí být ve stejné síti jako Sonos.

```sh
sudo pacman -S --needed python-pyqt6 base-devel git openssl pipewire-zeroconf
git clone https://github.com/brbla/outsound.git
cd outsound
./install.sh
```

Skript zkontroluje, co chybí (balíčky, Avahi, a když běží ufw nebo firewalld, i pravidla pro
tvou domácí síť), řekne, co udělá, a zeptá se jednou. Pak vše nainstaluje, restartuje zvuk (hudba
se na pár sekund přeruší) a ověří, že se Sonos objevil. Heslo pro `sudo` zadáváš ty;
`./install.sh -y` se nic neptá. Když se později něco pokazí (odinstalovaný balíček,
vypnuté Avahi, firewall blokuje Sonos), okno OutSound napíše, co je špatně, a nabídne opravu.

**Firewall ručně.** Bez prvního pravidla Sonos nehraje, bez druhého nefungují jeho tlačítka.
Adresu `192.168.1.0/24` nahraď svou domácí sítí: tou rozhraní z `ip -4 route show default`
(`ip -4 route show scope link dev wlan0`, třeba `192.168.50.0/24`). Se špatnou sítí se Sonos
v seznamu objeví, ale po výběru mlčí a asi za 30 s zmizí.

```sh
sudo ufw allow from 192.168.1.0/24 proto udp to any port 6001:6010 comment 'AirPlay (PipeWire RAOP)'
sudo ufw allow from 192.168.1.0/24 proto tcp to any port 3689 comment 'AirPlay DACP (Sonos buttons)'
```

**Restart zvuku ručně.** `reset-failed` je potřeba, když se PipeWire předtím nespustil.

```sh
systemctl --user reset-failed pipewire.socket pipewire.service
systemctl --user restart pipewire pipewire-pulse wireplumber
```

Volitelně můžeš vypnout úsporu energie Wi-Fi, která způsobuje krátké výpadky:

```sh
sudo cp config/wifi-powersave-off.conf /etc/NetworkManager/conf.d/
sudo systemctl restart NetworkManager
```

## Co instalace dělá

Instalace nepotřebuje `sudo` a všechno ukládá do domovské složky:

| Co | Kam |
| --- | --- |
| Hledání AirPlay reproduktorů a buffer Sonosu | `~/.config/pipewire/pipewire.conf.d/raop-discover.conf` |
| Opravený modul `raop-sink` | `~/.local/lib/pipewire-0.3-raopfix/` |
| Načtení opraveného modulu | `~/.config/systemd/user/pipewire.service.d/raop-retransmit.conf` |
| Aplikace | `~/.local/bin/outsound`, `~/.local/share/applications/outsound.desktop` |
| Tlačítka na Sonosu (služba) | `~/.local/bin/outsound-buttons`, `~/.config/systemd/user/outsound-buttons.service` |

**Proč opravený modul.** PipeWire 1.6 má v modulu pro AirPlay dvě chyby, kvůli kterým Sonos
přestává hrát:

1. Modul neposílá znovu pakety, které se na Wi-Fi ztratily.
2. Když se probudí jiné zvukové zařízení (mikrofon, reproduktory, HDMI), časové značky zvuku
   skočí a Sonos zmlkne.

Obojí je opravené v PipeWire na GitLabu (commity `d56d5fa8` a `593bfe23`), ale zatím ne ve
vydané verzi. Opravy jsou ve složce `fix/`.

**Proč služba pro tlačítka.** Při AirPlay Sonos hlasitost sám nemění. Stisk tlačítka pošle
počítači (protokol DACP) a o hlasitosti rozhoduje počítač. PipeWire takové požadavky
nepřijímá. Úprava `fix/raop-dacp.patch` proto Sonosu řekne, kam je posílat, a služba
`outsound-buttons` je přijímá na portu 3689. Každý stisk pohne hlasitostí o 5 %, play a pauza
ovládají přehrávač (třeba prohlížeč). Co služba dostala, ukáže `journalctl --user -u outsound-buttons`.

## Po aktualizaci PipeWire

Opravený modul je přeložený pro konkrétní verzi PipeWire. Po aktualizaci balíčku `pipewire`
spusť znovu `./install.sh`.

Pokud skript napíše, že se oprava `raop-retransmit` nebo `rtp-timestamp-continuity` nedá použít,
nová verze PipeWire ji nejspíš už obsahuje. Odstraň ji ze skriptu `fix/build-module.sh`.

## Odinstalace

```sh
rm ~/.config/systemd/user/pipewire.service.d/raop-retransmit.conf   # opravený modul
rm -r ~/.local/lib/pipewire-0.3-raopfix
rm ~/.config/pipewire/pipewire.conf.d/raop-discover.conf            # AirPlay výstupy
systemctl --user disable --now outsound-buttons                        # tlačítka
rm ~/.config/systemd/user/outsound-buttons.service ~/.local/bin/outsound-buttons
rm ~/.local/bin/outsound ~/.local/share/applications/outsound.desktop
systemctl --user daemon-reload
systemctl --user restart pipewire pipewire-pulse wireplumber
```

## Poděkování

Díky Jakubovi ([@kubva8-max](https://github.com/kubva8-max)) za vyzkoušení na čisté instalaci
a opravu instalace.

## Licence

MIT, stejně jako PipeWire, ze kterého pochází opravený modul.
