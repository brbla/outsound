# OutSound – Sonos jako reproduktor počítače s Linuxem

**English:** [README.en.md](README.en.md)

Pouští zvuk z počítače s Linuxem (CachyOS, Arch, KDE) do reproduktorů **Sonos** (třeba IKEA
Symfonisk) přes AirPlay. Aplikace **OutSound** je jednoduché okno, ve kterém zvolíš:

- **kam hraje zvuk:** Sonos, reproduktory počítače nebo monitor či televize přes HDMI. Seznam se
  obnovuje sám, vypnutý Sonos zešedne a tlačítkem **Hledat zařízení v síti** se síť zeptá hned,
- **hlasitost,**
- **zpoždění Sonosu (buffer):** delší buffer znamená méně výpadků při slabé Wi-Fi, ale zvuk začne hrát později.

Fungují i **tlačítka na Sonosu**: hlasitost + a − a přehrávání či pauza.

![](docs/outsound.png)

**Podrobný návod** (jak to funguje, ruční postup bez aplikace, opravy PipeWire a řešení problémů):
[docs/navod.md](docs/navod.md), online také na https://claude.ai/artifact/1UNSyF7WDsKNkVT7A4cCuc

## Instalace

Postup platí pro CachyOS a Arch s PipeWire. Počítač musí být ve stejné síti jako Sonos.

```sh
sudo pacman -S --needed python-pyqt6 base-devel git openssl
git clone https://github.com/brbla/outsound.git
cd outsound
./install.sh
```

**Firewall.** Pokud ho máš zapnutý, povol Sonosu přístup k počítači. Bez prvního pravidla se
Sonos nepřipojí, bez druhého nefungují jeho tlačítka. Adresu `192.168.1.0/24` nahraď rozsahem
své domácí sítě.

```sh
sudo ufw allow from 192.168.1.0/24 proto udp to any port 6001:6010 comment 'AirPlay (PipeWire RAOP)'
sudo ufw allow from 192.168.1.0/24 proto tcp to any port 3689 comment 'AirPlay DACP (Sonos buttons)'
```

**Restart zvuku.** Hudba se na pár sekund přeruší, pak se Sonos objeví mezi výstupy.

```sh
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
spusť znovu `./install.sh` a restartuj zvuk.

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

## Licence

MIT, stejně jako PipeWire, ze kterého pochází opravený modul.
