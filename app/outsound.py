#!/usr/bin/env python3
"""OutSound – simple window for choosing the audio output (speakers, HDMI, Sonos over
AirPlay), its volume, and the Sonos buffer length. Uses only pactl/systemctl, so it
works on any PipeWire desktop (CachyOS/KDE) without anything else running.

The buffer is the raop.latency.ms rule in
~/.config/pipewire/pipewire.conf.d/raop-discover.conf; changing it restarts PipeWire.
"""
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.request

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont, QIcon
from PyQt6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QGroupBox, QHBoxLayout,
                             QLabel, QMessageBox, QPushButton, QSlider, QVBoxLayout, QWidget)

CONF = os.path.expanduser("~/.config/pipewire/pipewire.conf.d/raop-discover.conf")
CONF_TEMPLATE = """\
# AirPlay (RAOP) outputs: Sonos speakers, HomePods, Apple TV.
# Encryption is picked per device from its "et" record (Sonos: auth_setup, not RSA).
# Sonos over Wi-Fi: receiver buffer (raop.latency.ms) so short Wi-Fi stalls aren't heard.
# The "OutSound" app (outsound) changes the number below.
context.modules = [
    {   name = libpipewire-module-raop-discover
        # Optional: if the module is missing (pipewire-zeroconf not installed),
        # PipeWire keeps running instead of failing to start with no sound at all.
        flags = [ ifexists nofail ]
        args = {
            stream.rules = [
                {   matches = [ { raop.hostname = "~Sonos.*" } ]
                    actions = { create-stream = { raop.latency.ms = %d } }
                }
            ]
        }
    }
]
"""
BUFFERS_MS = [1500, 2000, 3000, 4000, 5000]
DEFAULT_BUFFER_MS = 3000
LATENCY_RE = re.compile(r"raop\.latency\.ms\s*=\s*(\d+)")
ENV = dict(os.environ, LC_ALL="C")

# Czech on a Czech system, English everywhere else.
CZECH = next((os.environ[v] for v in ("LC_ALL", "LC_MESSAGES", "LANG") if os.environ.get(v)),
             "").startswith("cs")


def tr(cs, en):
    return cs if CZECH else en


def seconds(ms):
    text = f"{ms / 1000:g} s"
    return text.replace(".", ",") if CZECH else text


def run(*args):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=5, env=ENV).stdout
    except (subprocess.SubprocessError, OSError):
        return ""


def pactl_json(*what):
    try:
        return json.loads(run("pactl", "-f", "json", "list", *what) or "[]")
    except ValueError:
        return []


# ---- output names ----------------------------------------------------------

_sonos_names = {}   # ip -> friendly name (looked up in the background)

# AirPlay speakers that were switched off without saying goodbye stay in Avahi's
# cache (and so as PipeWire outputs) for a while: check that they answer.
_reachable = {}     # (ip, port) -> True/False
_checking = threading.Lock()
_last_check = 0.0
CHECK_EVERY = 10    # seconds


def airplay_addr(sink):
    m = re.match(r"raop_sink\..*\.(\d+\.\d+\.\d+\.\d+)\.(\d+)$", sink["name"])
    return (m.group(1), int(m.group(2))) if m else None


def _check_reachable(addrs):
    if not _checking.acquire(blocking=False):
        return
    try:
        for addr in addrs:
            try:
                socket.create_connection(addr, timeout=1.5).close()
                _reachable[addr] = True
            except OSError:
                _reachable[addr] = False
    finally:
        _checking.release()


def check_reachable(sinks, force=False):
    global _last_check
    now = time.monotonic()
    if force or now - _last_check >= CHECK_EVERY:
        _last_check = now
        addrs = [a for a in map(airplay_addr, sinks) if a]
        threading.Thread(target=_check_reachable, args=(addrs,), daemon=True).start()


def is_reachable(sink):
    addr = airplay_addr(sink)
    return addr is None or _reachable.get(addr, True)


_search = {"running": False, "result": None}


def _search_network():
    """Ask the network for AirPlay speakers now (new ones show up at once)."""
    try:
        out = subprocess.run(["avahi-browse", "-t", "-r", "-p", "_raop._tcp"],
                             capture_output=True, text=True, timeout=8).stdout
        found = {}  # ip -> name
        for line in out.splitlines():
            f = line.split(";")
            if line.startswith("=") and f[2] == "IPv4" and len(f) > 7:
                name = re.sub(r"\\(\d{3})", lambda m: chr(int(m.group(1))), f[3])
                # avahi escapes UTF-8 bytes one by one: undo that
                name = name.encode("latin-1", "replace").decode("utf-8", "replace")
                found[f[7]] = name.split("@", 1)[-1]
        _search["result"] = found
    except (subprocess.SubprocessError, OSError):
        _search["result"] = -1
    _search["running"] = False


def _lookup_sonos(ip):
    try:
        with urllib.request.urlopen(f"http://{ip}:1400/xml/device_description.xml", timeout=3) as r:
            xml = r.read().decode(errors="replace")
    except OSError:
        return
    room = re.search(r"<roomName>([^<]*)", xml)
    disp = re.search(r"<displayName>([^<]*)", xml)
    room = room.group(1) if room else "Sonos"
    if disp and room.strip().lower() == "sonos":
        room = f"Sonos {disp.group(1)}"
    _sonos_names[ip] = room


def friendly(sink):
    name, desc = sink["name"], sink.get("description") or sink["name"]
    m = re.match(r"raop_sink\..*\.(\d+\.\d+\.\d+\.\d+)\.\d+$", name)
    if m:
        ip = m.group(1)
        if ip not in _sonos_names:
            _sonos_names[ip] = None
            threading.Thread(target=_lookup_sonos, args=(ip,), daemon=True).start()
        base = _sonos_names.get(ip) or desc
        if not is_reachable(sink):
            return f"📡  {base}   " + tr("(nedostupný – vypnutý?)", "(unavailable – switched off?)")
        return f"📡  {base}   " + tr("(přes Wi-Fi)", "(over Wi-Fi)")
    if "Speaker" in name or "speaker" in desc.lower():
        return "💻  " + tr("Reproduktory počítače", "Computer speakers")
    m = re.search(r"HDMI(\d+)", name)
    if m:
        return "🖥  " + tr("Monitor / televize", "Monitor / TV") + f" (HDMI {m.group(1)})"
    if "Headphones" in name or "headphone" in desc.lower():
        return "🎧  " + tr("Sluchátka", "Headphones")
    if name.startswith("bluez"):
        return f"🎧  {desc}   (Bluetooth)"
    return f"🔈  {desc}"


def plugged_in(sink):
    """False for outputs with nothing connected (HDMI without a monitor)."""
    ports = {p["name"]: p.get("availability") for p in sink.get("ports", [])}
    return ports.get(sink.get("active_port")) != "not available"


def sort_key(sink):
    n = sink["name"]
    return (0 if n.startswith("raop") else 1 if "Speaker" in n else 2, friendly(sink))


# ---- buffer config ---------------------------------------------------------

def read_buffer_ms():
    try:
        with open(CONF) as f:
            m = LATENCY_RE.search(f.read())
        return int(m.group(1)) if m else None
    except OSError:
        return None


def write_buffer_ms(ms):
    os.makedirs(os.path.dirname(CONF), exist_ok=True)
    try:
        with open(CONF) as f:
            text = f.read()
    except OSError:
        text = ""
    if LATENCY_RE.search(text):
        text = LATENCY_RE.sub(f"raop.latency.ms = {ms}", text, count=1)
    else:
        text = CONF_TEMPLATE % ms
    tmp = CONF + ".tmp"
    with open(tmp, "w") as f:
        f.write(text)
    os.replace(tmp, CONF)


# ---- window ----------------------------------------------------------------

class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("OutSound")
        self.setWindowIcon(QIcon.fromTheme("audio-speakers"))
        self.setMinimumWidth(460)
        f = self.font()
        f.setPointSizeF(f.pointSizeF() * 1.25)
        self.setFont(f)

        self.sinks = []
        self.default = None
        self.buttons = {}          # sink name -> QPushButton
        self.user_volume_until = 0  # ignore refreshes right after the user moves the slider
        self.search_pending = False

        root = QVBoxLayout(self)

        # 1) output
        box = QGroupBox(tr("Kam má hrát zvuk", "Where to play sound"))
        box_lay = QVBoxLayout(box)
        self.out_layout = QVBoxLayout()
        box_lay.addLayout(self.out_layout)
        self.search = QPushButton("🔄  " + tr("Hledat zařízení v síti", "Search the network"))
        self.search.setToolTip(tr("Seznam se obnovuje sám. Tímhle se síť zeptá hned teď.",
                                   "The list updates by itself. This asks the network right now."))
        self.search.clicked.connect(self.on_search)
        box_lay.addWidget(self.search, 0, Qt.AlignmentFlag.AlignRight)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        root.addWidget(box)

        # 2) volume
        box = QGroupBox(tr("Hlasitost", "Volume"))
        lay = QHBoxLayout(box)
        self.mute = QPushButton("🔊")
        self.mute.setCheckable(True)
        self.mute.setToolTip(tr("Ztlumit / zapnout zvuk", "Mute / unmute"))
        self.mute.setFixedWidth(56)
        self.mute.toggled.connect(self.on_mute)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 100)
        self.slider.setPageStep(5)
        self.slider.valueChanged.connect(self.on_volume)
        self.vol_label = QLabel("– %")
        self.vol_label.setMinimumWidth(60)
        self.vol_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lay.addWidget(self.mute)
        lay.addWidget(self.slider, 1)
        lay.addWidget(self.vol_label)
        root.addWidget(box)

        # 3) Sonos buffer
        box = QGroupBox(tr("Zpoždění Sonosu (buffer)", "Sonos delay (buffer)"))
        lay = QVBoxLayout(box)
        row = QHBoxLayout()
        self.buffer = QComboBox()
        for ms in BUFFERS_MS:
            self.buffer.addItem(seconds(ms), ms)
        self.apply = QPushButton(tr("Použít", "Apply"))
        self.apply.clicked.connect(self.on_apply_buffer)
        self.buffer.currentIndexChanged.connect(self.update_apply)
        row.addWidget(self.buffer, 1)
        row.addWidget(self.apply)
        lay.addLayout(row)
        hint = QLabel(tr("Delší = méně výpadků při slabé Wi-Fi, ale zvuk začne hrát později.\n"
                         "Při změně se zvuk na pár sekund přeruší.",
                         "Longer = fewer dropouts on weak Wi-Fi, but the sound starts later.\n"
                         "Changing it interrupts the sound for a few seconds."))
        hint.setWordWrap(True)
        small = QFont(self.font())
        small.setPointSizeF(self.font().pointSizeF() * 0.8)
        hint.setFont(small)
        lay.addWidget(hint)
        root.addWidget(box)

        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.setFont(small)
        root.addWidget(self.status)

        self.load_buffer()
        self.refresh()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(2000)

    # -- outputs --
    def refresh(self):
        self.default = run("pactl", "get-default-sink").strip()
        sinks = [s for s in pactl_json("sinks")
                 if s["name"] == self.default or plugged_in(s)]
        sinks.sort(key=sort_key)
        check_reachable(sinks)
        if self.search_pending and not _search["running"]:
            self.search_pending = False
            self.search.setEnabled(True)
            found = _search["result"]
            if found is None or found == -1:
                self.status.setText(tr("Hledání se nepovedlo (chybí avahi?).",
                                           "The search failed (is avahi missing?)."))
            else:
                ours = {a[0] for a in map(airplay_addr, sinks) if a}
                other = sorted(n for ip, n in found.items() if ip not in ours)
                text = tr(f"V síti je AirPlay zařízení: {len(found)}, v seznamu: {len(found) - len(other)}.",
                          f"AirPlay devices on the network: {len(found)}, in the list: {len(found) - len(other)}.")
                if other:
                    text += "\n" + tr("Nejdou použít (AirPlay 2): ", "Can't be used (AirPlay 2): ") + ", ".join(other)
                self.status.setText(text)
        names = [s["name"] for s in sinks]
        if names != [s["name"] for s in self.sinks]:
            for b in self.buttons.values():
                self.group.removeButton(b)
                b.deleteLater()
            self.buttons = {}
            for s in sinks:
                b = QPushButton()
                b.setCheckable(True)
                b.setMinimumHeight(44)
                b.setStyleSheet("text-align: left; padding-left: 12px;")
                b.clicked.connect(lambda _=False, n=s["name"]: self.on_select(n))
                self.group.addButton(b)
                self.out_layout.addWidget(b)
                self.buttons[s["name"]] = b
            if not sinks:
                self.status.setText(tr("Žádný zvukový výstup nenalezen.", "No audio output found."))
        self.sinks = sinks
        for s in sinks:
            b = self.buttons[s["name"]]
            b.setText(friendly(s))
            b.setChecked(s["name"] == self.default)
            b.setEnabled(is_reachable(s) or s["name"] == self.default)
        self.show_volume()

    def on_search(self):
        if _search["running"]:
            return
        _search["running"] = True
        self.search_pending = True
        self.search.setEnabled(False)
        self.status.setText(tr("Hledám zařízení v síti…", "Searching the network…"))
        threading.Thread(target=_search_network, daemon=True).start()
        check_reachable(self.sinks, force=True)

    def current(self):
        return next((s for s in self.sinks if s["name"] == self.default), None)

    def on_select(self, name):
        run("pactl", "set-default-sink", name)
        moved = 0
        for si in pactl_json("sink-inputs"):
            run("pactl", "move-sink-input", str(si["index"]), name)
            moved += 1
        self.status.setText(tr("Výstup přepnut.", "Output switched.") if moved else
                            tr("Výstup přepnut (zatím nic nehraje).", "Output switched (nothing is playing yet)."))
        self.user_volume_until = 0
        self.refresh()

    # -- volume --
    def show_volume(self):
        s = self.current()
        enabled = s is not None
        for w in (self.slider, self.mute):
            w.setEnabled(enabled)
        if not enabled:
            self.vol_label.setText("– %")
            return
        if self.slider.isSliderDown() or time.monotonic() < self.user_volume_until:
            return
        vols = [int(v["value_percent"].rstrip("%")) for v in s.get("volume", {}).values()] or [0]
        v = max(vols)
        self.slider.blockSignals(True)
        self.slider.setValue(min(v, 100))
        self.slider.blockSignals(False)
        self.vol_label.setText(f"{v} %")
        self.mute.blockSignals(True)
        self.mute.setChecked(bool(s.get("mute")))
        self.mute.setText("🔇" if s.get("mute") else "🔊")
        self.mute.blockSignals(False)

    def on_volume(self, v):
        s = self.current()
        if s is None:
            return
        self.user_volume_until = time.monotonic() + 1.5
        self.vol_label.setText(f"{v} %")
        run("pactl", "set-sink-volume", s["name"], f"{v}%")

    def on_mute(self, on):
        s = self.current()
        if s is None:
            return
        run("pactl", "set-sink-mute", s["name"], "1" if on else "0")
        self.mute.setText("🔇" if on else "🔊")

    # -- buffer --
    def load_buffer(self):
        self.buffer_ms = read_buffer_ms()
        ms = self.buffer_ms or DEFAULT_BUFFER_MS
        i = self.buffer.findData(ms)
        if i < 0:
            self.buffer.addItem(seconds(ms), ms)
            i = self.buffer.count() - 1
        self.buffer.blockSignals(True)
        self.buffer.setCurrentIndex(i)
        self.buffer.blockSignals(False)
        self.update_apply()

    def update_apply(self):
        self.apply.setEnabled(self.buffer.currentData() != self.buffer_ms)

    def on_apply_buffer(self):
        ms = self.buffer.currentData()
        ok = QMessageBox.question(
            self, tr("Změnit buffer", "Change buffer"),
            tr(f"Nastavit buffer Sonosu na {self.buffer.currentText()}?\n\n"
               "Zvuk se na pár sekund přeruší.",
               f"Set the Sonos buffer to {self.buffer.currentText()}?\n\n"
               "The sound will stop for a few seconds."))
        if ok != QMessageBox.StandardButton.Yes:
            return
        try:
            write_buffer_ms(ms)
        except OSError as e:
            QMessageBox.warning(self, tr("Chyba", "Error"),
                                tr("Nastavení se nepodařilo uložit:", "Could not save the setting:") + f"\n{e}")
            return
        self.status.setText(tr("Restartuji zvuk…", "Restarting audio…"))
        self.apply.setEnabled(False)
        subprocess.Popen(["systemctl", "--user", "restart",
                          "pipewire.service", "pipewire-pulse.service", "wireplumber.service"])
        QTimer.singleShot(4000, lambda: self.status.setText(
            tr("Hotovo. Sonos se znovu objeví do pár sekund.",
               "Done. Sonos will be back in a few seconds.")))
        self.load_buffer()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("OutSound")
    app.setDesktopFileName("outsound")
    w = Window()
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
