# Zvuk – Sonos jako reproduktor počítače s Linuxem

Pouští zvuk z počítače s Linuxem (CachyOS, Arch, KDE) do reproduktorů **Sonos** (třeba IKEA
Symfonisk) přes AirPlay. Aplikace **Zvuk** je jednoduché okno, ve kterém zvolíš:

- **kam hraje zvuk:** Sonos, reproduktory počítače nebo monitor či televize přes HDMI,
- **hlasitost,**
- **zpoždění Sonosu (buffer):** delší buffer znamená méně výpadků při slabé Wi-Fi, ale zvuk začne hrát později.

![](docs/zvuk.png)

## Instalace

Postup platí pro CachyOS a Arch s PipeWire. Počítač musí být ve stejné síti jako Sonos.

```sh
sudo pacman -S --needed python-pyqt6 base-devel git openssl
git clone https://github.com/brbla/sonos-zvuk.git
cd sonos-zvuk
./install.sh
```

**Firewall.** Pokud ho máš zapnutý, povol Sonosu dotazy na čas. Bez toho se Sonos nepřipojí.
Adresu `192.168.1.0/24` nahraď rozsahem své domácí sítě.

```sh
sudo ufw allow from 192.168.1.0/24 proto udp to any port 6001:6010 comment 'AirPlay (PipeWire RAOP)'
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
| Aplikace | `~/.local/bin/sonos-zvuk`, `~/.local/share/applications/sonos-zvuk.desktop` |

**Proč opravený modul.** PipeWire 1.6 má v modulu pro AirPlay dvě chyby, kvůli kterým Sonos
přestává hrát:

1. Modul neposílá znovu pakety, které se na Wi-Fi ztratily.
2. Když se probudí jiné zvukové zařízení (mikrofon, reproduktory, HDMI), časové značky zvuku
   skočí a Sonos zmlkne.

Obojí je opravené v PipeWire na GitLabu (commity `d56d5fa8` a `593bfe23`), ale zatím ne ve
vydané verzi. Opravy jsou ve složce `fix/`.

## Po aktualizaci PipeWire

Opravený modul je přeložený pro konkrétní verzi PipeWire. Po aktualizaci balíčku `pipewire`
spusť znovu `./install.sh` a restartuj zvuk.

Pokud skript napíše, že se oprava nedá použít, nová verze PipeWire už ji nejspíš obsahuje.
Vypni ji podle postupu v části Odinstalace.

## Odinstalace

```sh
rm ~/.config/systemd/user/pipewire.service.d/raop-retransmit.conf   # opravený modul
rm -r ~/.local/lib/pipewire-0.3-raopfix
rm ~/.config/pipewire/pipewire.conf.d/raop-discover.conf            # AirPlay výstupy
rm ~/.local/bin/sonos-zvuk ~/.local/share/applications/sonos-zvuk.desktop
systemctl --user daemon-reload
systemctl --user restart pipewire pipewire-pulse wireplumber
```

## Licence

MIT, stejně jako PipeWire, ze kterého pochází opravený modul.
