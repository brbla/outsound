# Sonos přes Wi-Fi na Linuxu (PipeWire + AirPlay)

Stav k 3. 12. 2026 · online verze: https://claude.ai/artifact/1UNSyF7WDsKNkVT7A4cCuc

Reproduktory Sonos (i IKEA Symfonisk) fungují jako běžný zvukový výstup Linuxu přes AirPlay, který umí PipeWire. Stačí čtyři kroky: zapnout AirPlay výstupy, otevřít ve firewallu dva UDP porty, vybrat správný výstup a, dokud vaše verze PipeWire nemá dvě opravy z vývojové větve (vydané verze do 1.6.12 včetně je nemají), přeložit opravený modul. Bez nich Sonos zmlkne po prvním ztraceném paketu na Wi-Fi, nebo když se na počítači zapne mikrofon, ozve se zvuk z jeho reproduktoru či se připojí monitor.

## Rychlá cesta: aplikace OutSound

Na Archu a CachyOS můžete kroky 1 a 4 přeskočit a nainstalovat [OutSound](https://github.com/brbla/outsound). Instalační skript zapne AirPlay výstupy, přeloží a nainstaluje opravený modul se všemi opravami z kroku 4 a přidá jednoduchou aplikaci a službu pro tlačítka na reproduktoru. Předtím zkontroluje, co chybí, a nabídne instalaci; když běží ufw nebo firewalld, nabídne i pravidla z kroku 2 pro vaši síť. Nakonec restartuje zvuk a ověří, že se Sonos objevil.

```
sudo pacman -S --needed python-pyqt6 base-devel git openssl pipewire-zeroconf
git clone https://github.com/brbla/outsound.git
cd outsound
./install.sh
systemctl --user restart pipewire pipewire-pulse wireplumber
```

V aplikaci OutSound zvolíte, kam hraje zvuk (Sonos, reproduktory počítače, monitor), nastavíte hlasitost a buffer Sonosu. Vypnutý Sonos v seznamu zešedne. Tlačítka hlasitosti a přehrávání na Sonosu pak ovládají počítač (krok 4, Tlačítka na reproduktoru).

## Jak to funguje

PipeWire najde reproduktory AirPlay v síti přes mDNS (Avahi) a pro každý vytvoří zvukový výstup, do kterého může hrát kterákoli aplikace. Sonos přitom hraje starší protokol AirPlay 1 (RAOP), který podporují všechny reproduktory Sonos s AirPlay 2, včetně IKEA Symfonisk.

Potřebujete:

- PipeWire 1.0 nebo novější s moduly `raop-discover` a `raop-sink` (na Archu je `raop-discover` v balíčku `pipewire-zeroconf`, který se s PipeWire neinstaluje, na Debianu/Ubuntu v `libspa-0.2-modules` / `pipewire`) a běžící `avahi-daemon`.
- Počítač a Sonos ve stejné síti (stejná podsíť, mDNS mezi nimi neblokované).
- Přístup ke `sudo` kvůli firewallu.

Spojení používá tyto porty. Pozor na směr: reproduktor se během přehrávání sám připojuje zpátky k počítači, a to firewall ve výchozím stavu zahodí.

| Port | Protokol | Směr | K čemu slouží |
| --- | --- | --- | --- |
| 5353 | UDP (mDNS) | obousměrně | nalezení reproduktoru v síti |
| 7000 | TCP (RTSP) | počítač → Sonos | navázání a řízení spojení, hlasitost |
| náhodný, Sonos ~7100 | UDP (RTP) | počítač → Sonos | samotný zvuk |
| 6001 (control) | UDP | obousměrně | synchronizace, žádosti o znovuposlání ztracených paketů |
| 6002 (timing) | UDP | Sonos → počítač | dotazy reproduktoru na čas počítače |
| 3689 | TCP (DACP) | Sonos → počítač | tlačítka na reproduktoru (jen s úpravou z kroku 4) |

PipeWire zkouší porty od 6001 výš, takže při více reproduktorech najednou mohou být i 6003, 6004 a další.

## Krok 1: zapnout AirPlay výstupy

Vytvořte soubor `~/.config/pipewire/pipewire.conf.d/raop-discover.conf` s tímto obsahem. Buffer 3 s pro Sonos pomáhá přečkat krátké zakolísání Wi-Fi:

```
context.modules = [
    {   name = libpipewire-module-raop-discover
        flags = [ ifexists nofail ]
        args = {
            stream.rules = [
                {   matches = [ { raop.hostname = "~Sonos.*" } ]
                    actions = { create-stream = { raop.latency.ms = 3000 } }
                }
            ]
        }
    }
]
```

Pak zapněte Avahi a restartujte PipeWire:

```
sudo systemctl enable --now avahi-daemon
systemctl --user restart pipewire pipewire-pulse wireplumber
pactl list short sinks | grep raop
```

Poslední příkaz by měl vypsat řádky `raop_sink.…` pro každé AirPlay zařízení v síti.

- **Nevynucujte šifrování.** Častá rada `raop.encryption.type = "RSA"` Sonos rozbije: Sonos RSA neumí (v mDNS hlásí `et=0,4`). PipeWire si správný způsob (`auth_setup`) vybere sám.
- **`pactl load-module module-raop-discover`** pod PipeWire hlásí `No such entity`. To je v pořádku, modul se zapíná jen konfiguračním souborem výše.
- **Shell fish** nezná `cat << EOF`. Soubor vytvořte v editoru.

## Krok 2: firewall

Sonos se během přehrávání připojuje zpátky na UDP porty 6001 a 6002 počítače. Když mu firewall odpovědi zahodí, spojení se naváže, ale reproduktor nezačne hrát a po chvíli ho zavře. V logu PipeWire je pak `setup status: 500` nebo `error -32`.

Zjistěte, jestli máte firewall zapnutý, a povolte porty jen pro domácí síť (`192.168.1.0/24` nahraďte svou: síť rozhraní z `ip -4 route show default`, vypíše ji `ip -4 route show scope link dev wlan0`, třeba `192.168.50.0/24`; první soukromá síť v seznamu to být nemusí, Docker nebo VPN mají vlastní):

```
# ufw (Ubuntu, CachyOS, Manjaro…)
sudo ufw allow from 192.168.1.0/24 proto udp to any port 6001:6010 comment 'AirPlay (PipeWire RAOP)'
sudo ufw allow from 192.168.1.0/24 proto tcp to any port 3689 comment 'AirPlay DACP (Sonos buttons)'

# firewalld (Fedora, openSUSE…)
sudo firewall-cmd --permanent --zone=home --add-source=192.168.1.0/24
sudo firewall-cmd --permanent --zone=home --add-port=6001-6010/udp
sudo firewall-cmd --permanent --zone=home --add-port=3689/tcp
sudo firewall-cmd --reload
```

Port TCP 3689 potřebují jen tlačítka na reproduktoru (krok 4).

Jestli firewall něco blokuje, poznáte v logu jádra: `journalctl -k | grep "UFW BLOCK"` ukáže pakety z IP adresy reproduktoru na `DPT=6002`.

## Krok 3: najít správný výstup

Názvy výstupů nemusí odpovídat tomu, co zařízení doopravdy je. Sonos se v seznamu často jmenuje `Sonos-<MAC>`, kdežto výstup pojmenovaný podle místnosti může být HomePod nebo Apple TV. Model zjistíte z mDNS, z pole `am=`:

```
avahi-browse -rpt _raop._tcp | grep '^=' | grep IPv4 | grep -oE '[0-9A-F]{12}@[^;]*|;[0-9.]{7,15};|am=[^"]*'
```

| `am=` | Zařízení |
| --- | --- |
| `Table`, `Bookshelf`, `One`, `Era100`, … | Sonos / IKEA Symfonisk (`Table` = lampa, `Bookshelf` = polička) |
| `AudioAccessory5,1`, `AudioAccessory6,1` | HomePod mini / HomePod |
| `AppleTV…` | Apple TV |
| `Mac…` | Mac s funkcí AirPlay přijímač |

Test přehráním (název výstupu doplňte klávesou Tab):

```
pactl set-sink-volume raop_sink.Sonos-XXXXXXXXXXXX.local.192.168.1.50.7000 20%
paplay --device=raop_sink.Sonos-XXXXXXXXXXXX.local.192.168.1.50.7000 /usr/share/sounds/freedesktop/stereo/complete.oga
```

Zvuk se ozve asi 2–3 s po spuštění. Příkazy používejte s celým názvem výstupu, ne s číslem: čísla se po každém restartu PipeWire nebo znovuohlášení zařízení mění.

## Krok 4: oprava výpadků (PipeWire do 1.6.12)

Opravují se dvě chyby a třetí úprava zprovozní tlačítka na reproduktoru. Všechny se aplikují najednou a přeloží do jednoho modulu.

### Ztracené pakety

Když Sonos přes Wi-Fi ztratí paket, požádá na control portu o jeho znovuposlání a do té doby mlčí. Vydané verze PipeWire do 1.6.12 včetně tyto žádosti jen zapíšou do logu a nic dalšího neudělají. Reproduktor pak o stejný paket žádá zhruba 10× za sekundu, třeba i dvě minuty, než ho vzdá a hraje dál. Navenek to vypadá tak, že Sonos chvíli hraje, pak dlouho mlčí a sám se zase rozehraje. Přitom hlásí stav „PLAYING“.

V hlavní vývojové větvi PipeWire je oprava od května 2026 ([commit d56d5fa8 „raop: implement retransmission“](https://gitlab.freedesktop.org/pipewire/pipewire/-/commit/d56d5fa87adcf01ee5b2be999dcc593cc460b7d0)), do vydané verze se ale zatím nedostala. Dokud ji vaše distribuce nemá, lze opravit jen jeden modul. Systémové balíčky přitom zůstanou beze změny.

### Skoky časových značek

Sonos zmlkne natrvalo (do restartu PipeWire nebo do další skladby), když se na počítači probudí jiné zvukové zařízení. Typicky se spustí nahrávání z mikrofonu, stisknete klávesy hlasitosti (desktop přehraje krátký zvuk z reproduktoru počítače) nebo zapnete zrcadlení obrazovky na monitor. PipeWire tehdy přesune výstup Sonosu na hodiny probuzeného zařízení a znovu se synchronizuje. Ve verzích do 1.6.12 přitom přepočítá časové značky RTP od nuly a pošle reproduktoru čísla, která na předchozí vůbec nenavazují (třeba skok z 1,5 na 3,5 miliardy). Sonos pak dál hlásí „PLAYING“, data mu chodí, ale nehraje. V logu je ve chvíli výpadku `timestamp: expected 763934943 != actual 911` a `(re)sync to timestamp:…`. Ve vývojové větvi to opravuje [commit 593bfe23 „module-rtp: fix the sender timestamp alignment“](https://gitlab.freedesktop.org/pipewire/pipewire/-/commit/593bfe2334aa791c4f0d28b1a192ac992d83ca83) (říjen 2026). Oprava níže dělá totéž jednodušeji: po každé resynchronizaci časové značky plynule navazují.

### Tlačítka na reproduktoru

Při AirPlay Sonos hlasitost sám nemění. Stisk tlačítka pošle počítači jako požadavek protokolu DACP: v síti najde službu `iTunes_Ctrl_<DACP-ID>._dacp._tcp` a pošle na ni třeba `GET /ctrl-int/1/setproperty?dmcp.device-volume=-23.7` nebo `GET /ctrl-int/1/discrete-pause` s hlavičkou `Active-Remote`. PipeWire posílá jen `DACP-ID`, hlavičku `Active-Remote` ne, a žádnou takovou službu nespouští. Tlačítka hlasitosti a přehrávání proto nic nedělají.

Patch `raop-dacp.patch` přidá hlavičku `Active-Remote` a obě čísla zapíše do vlastností výstupu (`raop.dacp-id`, `raop.active-remote`). Na požadavky pak odpovídá malá služba [outsound-buttons](https://github.com/brbla/outsound/blob/main/app/outsound-buttons.py): zveřejní `iTunes_Ctrl_…` přes Avahi, poslouchá na TCP 3689, mění hlasitost výstupu a ovládá přehrávač přes MPRIS. Sonos u hlasitosti vždy pošle hodnotu, kterou od počítače naposledy dostal, zvýšenou nebo sníženou o 0,6 dB, a o nové hlasitosti se dozví asi za sekundu. Služba proto z požadavku bere jen směr a každý stisk změní hlasitost o 5 %. Bez služby patch nic nezmění.

### Ověření a postup

**Ověření, že vás to trápí.** Zapněte podrobný log modulu, pusťte hudbu do Sonosu a počkejte na ticho:

```
systemctl --user set-environment PIPEWIRE_DEBUG='mod.raop-sink:4'
systemctl --user restart pipewire pipewire-pulse wireplumber
journalctl --user -u pipewire -f | grep 'retransmit request'
```

Řádky `retransmit request seq:8195 num:1` opakované stále se stejným číslem znamenají ztracené pakety. Řádek `timestamp: expected … != actual …` těsně před tichem znamená skok časových značek. Log pak vypněte: `systemctl --user unset-environment PIPEWIRE_DEBUG` a znovu restart.

**Postup opravy** (přeloží se jen modul `raop-sink`, asi 20 s, meson není potřeba):

1. Nainstalujte nástroje: Arch `sudo pacman -S --needed git gcc pkgconf`, Debian/Ubuntu `sudo apt install git gcc pkg-config libpipewire-0.3-dev libspa-0.2-dev libssl-dev`.
2. Stáhněte zdrojový kód **přesně ve verzi**, kterou máte (`pipewire --version`), např. 1.6.12:
    ```
    git clone --depth 1 --branch 1.6.12 https://gitlab.freedesktop.org/pipewire/pipewire.git
    cd pipewire
    ```
3. Uložte oba patche níže jako `raop-retransmit.patch` a `rtp-timestamp-continuity.patch` a aplikujte je: `git apply raop-retransmit.patch rtp-timestamp-continuity.patch`.
    Kdo chce i tlačítka, aplikuje ještě `raop-dacp.patch` (také níže): `git apply raop-dacp.patch`.
4. Vytvořte `raopfix/config.h` a `raopfix/build.sh` (obsah níže) a spusťte `sh raopfix/build.sh`.
5. Nainstalujte modul do domovské složky a řekněte PipeWire, ať ho hledá nejdřív tam. Cesta k systémovým modulům je na Archu `/usr/lib/pipewire-0.3`, na Debianu/Ubuntu `/usr/lib/x86_64-linux-gnu/pipewire-0.3`:
    ```
    mkdir -p ~/.local/lib/pipewire-0.3-raopfix ~/.config/systemd/user/pipewire.service.d
    cp raopfix/libpipewire-module-raop-sink.so ~/.local/lib/pipewire-0.3-raopfix/
    printf '[Service]\nEnvironment=PIPEWIRE_MODULE_DIR=%s:/usr/lib/pipewire-0.3\n' ~/.local/lib/pipewire-0.3-raopfix \
      > ~/.config/systemd/user/pipewire.service.d/raop-retransmit.conf
    systemctl --user daemon-reload
    systemctl --user restart pipewire pipewire-pulse wireplumber
    ```
6. Ověřte, že se načetl opravený modul: `grep raop-sink /proc/$(pgrep -xu $USER pipewire)/maps | awk '{print $6}' | sort -u` musí ukázat cestu v `~/.local/lib/…`. V podrobném logu pak každou žádost doprovází `resent:1` a stejné číslo paketu se už neopakuje. Po spuštění nahrávání z mikrofonu (`pw-record x.wav`) Sonos krátce zaškobrtne, ale hraje dál.

**Po aktualizaci PipeWire** modul přeložte znovu pro novou verzi (kroky 2–5), jinak by nový PipeWire načítal modul ze staré verze. **Vypnutí:** smažte `~/.config/systemd/user/pipewire.service.d/raop-retransmit.conf`, spusťte `systemctl --user daemon-reload` a PipeWire restartujte. Až vaše distribuce dodá verzi s oběma opravami z hlavní větve (d56d5fa8 a 593bfe23), náš modul smažte.

`raopfix/config.h`:

```
#pragma once
#define PACKAGE_VERSION "1.6.12"
#define PACKAGE "pipewire"
#define GETTEXT_PACKAGE "pipewire"
```

`raopfix/build.sh`:

```
#!/bin/sh
# Builds only libpipewire-module-raop-sink.so from this PipeWire tree (no meson needed).
set -e
cd "$(dirname "$0")/.."
OUT=${1:-raopfix/libpipewire-module-raop-sink.so}
gcc -O2 -g -fPIC -shared -fvisibility=hidden -D_GNU_SOURCE -std=gnu11 \
  -Iraopfix -Isrc -Isrc/modules -Ispa/include $(pkg-config --cflags libpipewire-0.3 openssl) \
  src/modules/module-raop-sink.c src/modules/module-raop/rtsp-client.c src/modules/module-rtp/stream.c \
  -o "$OUT" $(pkg-config --libs libpipewire-0.3 openssl) -lm -Wl,-z,defs
```

Patch pro PipeWire 1.6.12 (`raop-retransmit.patch`, leží i vedle tohoto návodu). Modul si pamatuje posledních 1024 odeslaných paketů (asi 8 s zvuku) a na žádost reproduktoru je pošle znovu přes control port s hlavičkou `0x80 0xd6 0x00 0x01`, kterou přijímače AirPlay očekávají:

```diff
--- a/src/modules/module-raop-sink.c
+++ b/src/modules/module-raop-sink.c
@@ -155,6 +155,9 @@ PW_LOG_TOPIC(mod_topic, "mod." NAME);
 #define RAOP_LATENCY_MS		250
 #define DEFAULT_LATENCY_MS	1500
 
+/* ~8 s of audio at 352 samples/packet, 44.1 kHz; must be a power of two */
+#define RETRANSMIT_SLOTS	1024
+
 #define MAX_CHANNELS		SPA_AUDIO_MAX_CHANNELS
 #define VOLUME_MAX		0.0
 #define VOLUME_MIN		-30.0
@@ -260,6 +263,14 @@ struct impl {
 	uint32_t stride;
 	uint32_t latency;
 
+	/* Copies of the last RETRANSMIT_SLOTS UDP audio packets as sent (RTP header
+	 * + payload), indexed by sequence number, so that packets the receiver
+	 * reports as lost can be sent again. */
+	uint8_t *retransmit_buf;
+	uint16_t *retransmit_len;
+	uint16_t *retransmit_seq;
+	size_t retransmit_slot_size;
+
 	uint32_t ssrc;
 	uint32_t sync;
 	uint32_t sync_period;
@@ -455,6 +466,75 @@ static ssize_t send_packet(int fd, struct msghdr *msg)
 	return n;
 }
 
+static void retransmit_store(struct impl *impl, const struct rtp_header *header,
+		const uint8_t *payload, size_t len)
+{
+	uint16_t seq = ntohs(header->sequence_number);
+	uint32_t slot = seq & (RETRANSMIT_SLOTS - 1);
+
+	if (impl->retransmit_buf == NULL) {
+		impl->retransmit_slot_size = 12 + 8 + impl->mtu;
+		impl->retransmit_buf = calloc(RETRANSMIT_SLOTS, impl->retransmit_slot_size);
+		impl->retransmit_len = calloc(RETRANSMIT_SLOTS, sizeof(uint16_t));
+		impl->retransmit_seq = calloc(RETRANSMIT_SLOTS, sizeof(uint16_t));
+		if (impl->retransmit_buf == NULL || impl->retransmit_len == NULL ||
+		    impl->retransmit_seq == NULL) {
+			free(impl->retransmit_buf);
+			free(impl->retransmit_len);
+			free(impl->retransmit_seq);
+			impl->retransmit_buf = NULL;
+			impl->retransmit_len = NULL;
+			impl->retransmit_seq = NULL;
+			return;
+		}
+	}
+	if (12 + len > impl->retransmit_slot_size)
+		return;
+
+	memcpy(impl->retransmit_buf + slot * impl->retransmit_slot_size, header, 12);
+	memcpy(impl->retransmit_buf + slot * impl->retransmit_slot_size + 12, payload, len);
+	impl->retransmit_len[slot] = 12 + len;
+	impl->retransmit_seq[slot] = seq;
+}
+
+/* Answer a receiver's retransmit request (control packet type 0x55) by sending
+ * the stored packets again on the control port, each prefixed with the 4-byte
+ * retransmit reply header 0x80 0xd6 0x00 0x01, as AirPlay receivers expect. */
+static void retransmit_send(struct impl *impl, uint16_t seq, uint16_t num)
+{
+	static const uint8_t reply_header[4] = { 0x80, 0xd6, 0x00, 0x01 };
+	uint16_t i, sent = 0;
+
+	if (impl->retransmit_buf == NULL || impl->control_fd < 0)
+		return;
+
+	num = SPA_MIN(num, (uint16_t)RETRANSMIT_SLOTS);
+	for (i = 0; i < num; i++) {
+		uint16_t s = seq + i;
+		uint32_t slot = s & (RETRANSMIT_SLOTS - 1);
+		struct iovec iov[2];
+		struct msghdr msg;
+
+		if (impl->retransmit_len[slot] == 0 || impl->retransmit_seq[slot] != s)
+			continue;
+
+		iov[0] = (struct iovec) { (void*)reply_header, sizeof(reply_header) };
+		iov[1] = (struct iovec) { impl->retransmit_buf + slot * impl->retransmit_slot_size,
+					  impl->retransmit_len[slot] };
+		spa_zero(msg);
+		msg.msg_iov = iov;
+		msg.msg_iovlen = 2;
+		if (sendmsg(impl->control_fd, &msg, MSG_NOSIGNAL) < 0)
+			pw_log_debug("error sending retransmit packet: %m");
+		else
+			sent++;
+	}
+	pw_log_debug("retransmit request seq:%u num:%u resent:%u", seq, num, sent);
+	if (sent < num)
+		pw_log_info("retransmit seq:%u num:%u: only %u packets still buffered",
+				seq, num, sent);
+}
+
 static void stream_send_packet(void *data, struct iovec *iov, size_t iovlen)
 {
 	struct impl *impl = data;
@@ -519,6 +599,9 @@ static void stream_send_packet(void *data, struct iovec *iov, size_t iovlen)
 	pw_log_debug("raop sending %zu", out_vec[0].iov_len + out_vec[1].iov_len + out_vec[2].iov_len);
 
 	send_packet(impl->server_fd, &msg);
+
+	if (impl->protocol == PROTO_UDP)
+		retransmit_store(impl, header, (uint8_t*)out, len);
 }
 
 static int create_udp_socket(struct impl *impl, uint16_t *port)
@@ -699,8 +782,8 @@ on_control_source_io(void *data, int fd, uint32_t mask)
 
 		switch (hdr >> 16 & 0xff) {
 		case 0xd5:
-			pw_log_debug("retransmit request seq:%u num:%u", seq, num);
 			/* retransmit request */
+			retransmit_send(impl, seq, num);
 			break;
 		}
 	}
@@ -1725,6 +1808,9 @@ static void impl_destroy(struct impl *impl)
 	pw_properties_free(impl->stream_props);
 	pw_properties_free(impl->props);
 	free(impl->password);
+	free(impl->retransmit_buf);
+	free(impl->retransmit_len);
+	free(impl->retransmit_seq);
 	free(impl);
 }
 
```

Patch pro PipeWire 1.6.12 (`rtp-timestamp-continuity.patch`, leží i vedle tohoto návodu). Při resynchronizaci časové značky RTP navazují, místo aby se přepočítaly od nuly:

```diff
--- a/src/modules/module-rtp/audio.c
+++ b/src/modules/module-rtp/audio.c
@@ -705,8 +705,18 @@ static void rtp_audio_process_capture(void *data)
 	 * that resynchronization is needed, then this will be done immediately below. */
 
 	if (!impl->have_sync) {
-		if (!impl->direct_timestamp)
-			impl->ts_align = actual_timestamp - impl->ring.readindex;
+		if (!impl->direct_timestamp) {
+			/* Keep the RTP timestamps continuous: the next packet carries the
+			 * timestamp that would have come next. Recomputing ts_align from
+			 * scratch made the timestamps jump to an unrelated value whenever the
+			 * driver changed (clock.position of another clock), and receivers
+			 * such as Sonos then stay silent. Upstream: 593bfe23. */
+			if (impl->ts_align_valid)
+				impl->ts_align += impl->ring.readindex - actual_timestamp;
+			else
+				impl->ts_align = actual_timestamp - impl->ring.readindex;
+			impl->ts_align_valid = true;
+		}
 		pw_log_info("(re)sync to timestamp:%u seq:%u ts_offset:%u ts_align:%u SSRC:%u",
 				actual_timestamp, impl->seq, impl->ts_offset, impl->ts_align, impl->ssrc);
 		spa_ringbuffer_read_update(&impl->ring, actual_timestamp);
--- a/src/modules/module-rtp/stream.c
+++ b/src/modules/module-rtp/stream.c
@@ -115,6 +115,7 @@ struct impl {
 	uint32_t header_size;
 	uint32_t payload_size;
 	uint32_t ts_align;
+	unsigned int ts_align_valid:1;
 
 	struct spa_ringbuffer ring;
 	uint8_t buffer[BUFFER_SIZE];
```

Patch pro PipeWire 1.6.12 (`raop-dacp.patch`, jen pro tlačítka, aplikuje se po předchozích dvou a potřebuje službu outsound-buttons):

```diff
--- a/src/modules/module-raop-sink.c
+++ b/src/modules/module-raop-sink.c
@@ -1531,6 +1531,21 @@ static void rtsp_connected(void *data)
 	pw_properties_setf(impl->headers, "DACP-ID",
 			"%08X%08X", sci[0], sci[1]);
 
+	/* Remote control from the receiver (DACP): with Active-Remote the receiver
+	 * forwards its volume buttons to iTunes_Ctrl_<DACP-ID>._dacp._tcp as
+	 * GET /ctrl-int/1/volumeup etc. PipeWire has no DACP server; publish both IDs
+	 * on the node so a helper (outsound-buttons) can answer for this sink. */
+	pw_properties_setf(impl->headers, "Active-Remote", "%u", sci[0] ^ sci[1]);
+	{
+		char dacp_id[32], remote[16];
+		struct spa_dict_item items[2];
+		snprintf(dacp_id, sizeof(dacp_id), "%08X%08X", sci[0], sci[1]);
+		snprintf(remote, sizeof(remote), "%u", sci[0] ^ sci[1]);
+		items[0] = SPA_DICT_ITEM_INIT("raop.dacp-id", dacp_id);
+		items[1] = SPA_DICT_ITEM_INIT("raop.active-remote", remote);
+		rtp_stream_update_properties(impl->stream, &SPA_DICT_INIT(items, 2));
+	}
+
 	pw_properties_set(impl->headers, "User-Agent", DEFAULT_USER_NAME "/" PACKAGE_VERSION);
 
 	pw_rtsp_client_send(impl->rtsp, "OPTIONS", &impl->headers->dict,
```

## Doladění

- **Úspora energie Wi-Fi.** Některé karty (např. Realtek 8821CE) se z úspory energie nestihnou včas probudit a pakety pak chodí pozdě. V logu jádra se to projeví hlášením `failed to leave lps state`. Vypnutí, které platí i po restartu:
    ```
    printf '[connection]\nwifi.powersave = 2\n' | sudo tee /etc/NetworkManager/conf.d/wifi-powersave-off.conf
    sudo iw dev wlan0 set power_save off
    ```
- **Jen jedna aplikace do Sonosu.** V ikoně hlasitosti (KDE), v `pavucontrol` na kartě Přehrávání nebo v `qpwgraph` přepněte jen danou aplikaci (třeba prohlížeč) na výstup Sonos. WirePlumber si to zapamatuje i po restartu. Systémové zvuky a upozornění pak hrají dál z počítače a nemají zpoždění.
- **Hlasitost.** Klávesy hlasitosti a hlavní posuvník ovládají výchozí výstup, ne Sonos. Hlasitost Sonosu nastavíte posuvníkem jeho výstupu (v KDE na kartě Zařízení) nebo `pactl set-sink-volume <výstup> 20%`. Změna se projeví asi za 2 s. Tlačítka na reproduktoru fungují jen s úpravou z kroku 4 (Tlačítka na reproduktoru). Změnu hlasitosti v aplikaci Sonos posuvník na počítači neukáže.
- **Buffer.** `raop.latency.ms = 3000` z kroku 1 znamená zhruba 3 s zpoždění zvuku. Na stabilní síti můžete zkusit 1500 (výchozí hodnota), na horší Wi-Fi naopak víc. V aplikaci OutSound buffer přepnete v okně (PipeWire se při tom restartuje).

## Řešení problémů

| Příznak | Příčina | Oprava |
| --- | --- | --- |
| `pactl load-module module-raop-discover` hlásí `No such entity` | pod PipeWire se modul nezapíná přes pactl | konfigurační soubor z kroku 1 |
| Žádný `raop_sink` v seznamu | neběží Avahi, nebo je Sonos v jiné podsíti | `systemctl status avahi-daemon`, `avahi-browse -rt _raop._tcp` |
| Hraje jiný reproduktor, Sonos mlčí | výstup podle místnosti je HomePod nebo Apple TV | krok 3, pole `am=` |
| `setup status: 500`, `error -32`, Sonos nezačne hrát | firewall zahazuje UDP 6001/6002 | krok 2 |
| Sonos je v seznamu, po výběru mlčí a asi za 30 s zmizí | firewall, často pravidlo pro jinou síť (`192.168.1.0/24` místo vlastní) | krok 2, `sudo ufw status` |
| Po instalaci nehraje vůbec nic, PipeWire neběží (`could not load mandatory module "libpipewire-module-raop-discover"`) | chybí balíček s modulem (Arch: `pipewire-zeroconf`) | doinstalovat, `systemctl --user reset-failed pipewire.socket pipewire.service` a restart PipeWire (sám `restart` nestačí, `start-limit-hit`); v kroku 1 pomůže `flags = [ ifexists nofail ]` |
| `No such entity` u výstupu, který před chvílí existoval | po neúspěšném spojení PipeWire výstup zruší a sám ho znovu nevytvoří | `systemctl --user restart pipewire pipewire-pulse wireplumber` |
| Chvíli hraje, pak minuty ticho, Sonos hlásí PLAYING | PipeWire neodpovídá na žádosti o ztracené pakety | krok 4 |
| Sonos zmlkne po spuštění mikrofonu, stisku kláves hlasitosti nebo zapnutí zrcadlení na monitor, hlásí PLAYING | PipeWire přepne časovač a časové značky skočí (v logu `timestamp: expected … != actual …`) | krok 4 |
| Sekání, v logu jádra `failed to leave lps state` | úspora energie Wi-Fi | Doladění |
| Klávesy hlasitosti Sonos neztlumí | ovládají výchozí výstup | Doladění |
| Tlačítka hlasitosti a přehrávání na Sonosu nic nedělají | PipeWire nepřijímá požadavky reproduktoru (DACP) | krok 4 (Tlačítka na reproduktoru), TCP 3689 v kroku 2 |

Stav přímo od Sonosu zjistíte přes jeho UPnP rozhraní na portu 1400. Odpověď `PLAYING` znamená, že Sonos spojení AirPlay přijal:

```
curl -s http://<ip-sonosu>:1400/MediaRenderer/AVTransport/Control \
  -H 'Content-Type: text/xml; charset="utf-8"' \
  -H 'SOAPACTION: "urn:schemas-upnp-org:service:AVTransport:1#GetTransportInfo"' \
  -d '<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><u:GetTransportInfo xmlns:u="urn:schemas-upnp-org:service:AVTransport:1"><InstanceID>0</InstanceID></u:GetTransportInfo></s:Body></s:Envelope>' \
  | grep -oE '<CurrentTransportState>[^<]*'
```

## Omezení

- **Zpoždění 2–3 s.** Na hudbu to nevadí. U videa se zvuk rozejde s obrazem a na hraní nebo hudební nástroje se to nehodí.
- **Žádná synchronizace více reproduktorů.** Jedna aplikace může hrát do více výstupů najednou (třeba v `qpwgraph`), ale každý hraje s jiným zpožděním. Synchronní skupiny umí jen aplikace Sonos.
- **Opravy z kroku 4 platí pro jednu verzi PipeWire.** Po každé aktualizaci modul přeložte znovu, dokud distribuce nedodá verzi s oběma opravami z hlavní větve.
- Ověřeno na CachyOS (Arch) s PipeWire 1.6.12, lampou a reproduktorem Bookshelf IKEA Symfonisk (Sonos, AirPlay 2) přes Wi-Fi.

## Zdroje

- [PipeWire, commit d56d5fa8 „raop: implement retransmission“](https://gitlab.freedesktop.org/pipewire/pipewire/-/commit/d56d5fa87adcf01ee5b2be999dcc593cc460b7d0) (hlavní větev, květen 2026)
- [PipeWire, commit 593bfe23 „module-rtp: fix the sender timestamp alignment“](https://gitlab.freedesktop.org/pipewire/pipewire/-/commit/593bfe2334aa791c4f0d28b1a192ac992d83ca83) (hlavní větev, říjen 2026)
- [PipeWire 1.6.12, src/modules/module-raop-sink.c](https://gitlab.freedesktop.org/pipewire/pipewire/-/blob/1.6.12/src/modules/module-raop-sink.c)
- [PipeWire 1.6.12, src/modules/module-rtp/audio.c](https://gitlab.freedesktop.org/pipewire/pipewire/-/blob/1.6.12/src/modules/module-rtp/audio.c)
- [OutSound](https://github.com/brbla/outsound): aplikace, opravy z tohoto návodu a instalační skript
