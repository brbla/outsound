#!/usr/bin/env python3
"""Makes the volume (and play/pause) buttons on Sonos speakers work while they play
from this computer over AirPlay.

During AirPlay the speaker does not change its own volume: it forwards the button
press to the sender (DACP). The patched raop-sink module (raop-dacp.patch) sends an
Active-Remote header and puts raop.dacp-id / raop.active-remote on the sink node.
This helper publishes iTunes_Ctrl_<dacp-id>._dacp._tcp via Avahi, answers the
speaker's GET /ctrl-int/1/<command> requests and changes the matching sink's volume
with pactl (the module passes it on to the speaker). Play/pause/next go to the
MPRIS player (Brave etc.).

Needs TCP PORT open in the firewall for the home network. Logs every request.
"""
import http.server
import json
import os
import subprocess
import sys
import threading
import time
import urllib.parse

PORT = 3689
STEP = 5          # % per button press
POLL = 2          # seconds between looking for new AirPlay connections
ENV = dict(os.environ, LC_ALL="C")
OBSERVE = "--observe" in sys.argv  # log volume requests without applying them


def log(msg):
    print(msg, flush=True)


def run(*args):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=5, env=ENV).stdout
    except (subprocess.SubprocessError, OSError):
        return ""


def raop_sinks():
    """{active-remote: sink} for AirPlay sinks with a live connection."""
    try:
        sinks = json.loads(run("pactl", "-f", "json", "list", "sinks") or "[]")
    except ValueError:
        return {}
    res = {}
    for s in sinks:
        p = s.get("properties", {})
        if p.get("raop.active-remote") and p.get("raop.dacp-id"):
            res[p["raop.active-remote"]] = s
    return res


def volume_percent(sink):
    vols = [int(v["value_percent"].rstrip("%")) for v in sink.get("volume", {}).values()]
    return max(vols) if vols else 0


def mpris(method):
    out = run("busctl", "--user", "--json=short", "list")
    try:
        names = [n["name"] for n in json.loads(out) if n["name"].startswith("org.mpris.MediaPlayer2.")]
    except (ValueError, KeyError, TypeError):
        names = []
    # prefer a player that is playing, else the first one
    def status(n):
        o = run("busctl", "--user", "--json=short", "get-property", n, "/org/mpris/MediaPlayer2",
                "org.mpris.MediaPlayer2.Player", "PlaybackStatus")
        try:
            return json.loads(o)["data"]
        except (ValueError, KeyError):
            return ""
    names.sort(key=lambda n: status(n) != "Playing")
    if names:
        run("busctl", "--user", "call", names[0], "/org/mpris/MediaPlayer2",
            "org.mpris.MediaPlayer2.Player", method)
        return names[0].rsplit(".", 1)[-1]
    return "no player"


# The Sonos does not change its volume itself: per button press it asks for the
# volume it last got from us +/- 0.6 dB (2 %). It learns our new volume only about a
# second later, so fast presses repeat the same value. Taking the value literally
# moves 2 % per press and stalls; instead derive the direction (which of the volumes
# we recently had is 0.6 dB away) and step STEP % from the current volume.
SONOS_STEP_DB = 0.6
_recent = {}            # sink -> [(time, dB)] volumes the speaker may still believe
_lock = threading.Lock()


def pct_to_db(v):       # the module: cbrt(linear) * 30 - 30, pactl % = cbrt(linear)
    return v * 0.3 - 30


def volume_button(name, sink, db):
    with _lock:
        now = time.monotonic()
        cur = volume_percent(sink)
        hist = [(t, d) for t, d in _recent.get(name, []) if now - t < 5]
        hist.append((now, pct_to_db(cur)))
        if db <= -144:
            run("pactl", "set-sink-mute", name, "1")
            _recent[name] = hist
            return "muted"
        up = any(abs(db - SONOS_STEP_DB - d) < 0.15 for _, d in hist)
        down = any(abs(db + SONOS_STEP_DB - d) < 0.15 for _, d in hist)
        if up == down:  # unknown origin (or both): compare with the current volume
            up, down = db > pct_to_db(cur) + 0.15, db < pct_to_db(cur) - 0.15
        if not (up or down):
            return f"no change ({cur}%)"
        v = min(100, cur + STEP) if up else max(0, cur - STEP)
        run("pactl", "set-sink-volume", name, f"{v}%")
        run("pactl", "set-sink-mute", name, "0")
        hist.append((now, pct_to_db(v)))
        _recent[name] = hist
        return f"{'up' if up else 'down'} {cur}% -> {v}%"


MPRIS = {"playpause": "PlayPause", "play": "Play", "pause": "Pause", "stop": "Stop",
         "nextitem": "Next", "previtem": "Previous", "beginff": None, "beginrew": None,
         "playresume": None,
         # Sonos sends these for its play/pause button
         "discrete-pause": "Pause", "discrete-play": "Play", "discrete-stop": "Stop"}


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def reply(self, code=204):
        self.send_response(code)
        self.send_header("Content-Length", "0")
        self.send_header("DAAP-Server", "outsound-buttons/1.0")
        self.end_headers()

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        cmd = url.path.rsplit("/", 1)[-1]
        query = urllib.parse.parse_qs(url.query)
        remote = self.headers.get("Active-Remote", "")
        sink = raop_sinks().get(remote)
        who = f"{self.client_address[0]} {self.path} Active-Remote={remote or '-'}"
        if sink is None:
            log(f"REQUEST {who} -> unknown sink")
            self.reply(404 if remote else 400)
            return
        name = sink["name"]
        result = ""
        if cmd in ("volumeup", "volumedown"):
            v = volume_percent(sink)
            v = min(100, v + STEP) if cmd == "volumeup" else max(0, v - STEP)
            run("pactl", "set-sink-volume", name, f"{v}%")
            result = f"volume {v}%"
        elif cmd == "mutetoggle":
            run("pactl", "set-sink-mute", name, "toggle")
            result = "mute toggled"
        elif cmd == "setproperty" and OBSERVE:
            result = "observe only"
        elif cmd == "setproperty" and "dmcp.device-volume" in query:
            result = volume_button(name, sink, float(query["dmcp.device-volume"][0]))
        elif cmd in MPRIS and MPRIS[cmd]:
            result = f"{MPRIS[cmd]} -> {mpris(MPRIS[cmd])}"
        else:
            result = "ignored"
        log(f"REQUEST {who} sink={name} -> {result}")
        self.reply()


class Publisher:
    """One avahi-publish-service per live AirPlay connection."""

    def __init__(self):
        self.procs = {}   # dacp-id -> Popen

    def sync(self):
        want = {s["properties"]["raop.dacp-id"]: s["name"] for s in raop_sinks().values()}
        for did in list(self.procs):
            if did not in want or self.procs[did].poll() is not None:
                self.procs.pop(did).terminate()
                log(f"unpublish iTunes_Ctrl_{did}")
        for did, sink in want.items():
            if did not in self.procs:
                self.procs[did] = subprocess.Popen(
                    ["avahi-publish-service", f"iTunes_Ctrl_{did}", "_dacp._tcp", str(PORT)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                log(f"publish iTunes_Ctrl_{did} for {sink}")

    def stop(self):
        for p in self.procs.values():
            p.terminate()


def main():
    server = http.server.ThreadingHTTPServer(("", PORT), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    log(f"listening on TCP {PORT}")
    pub = Publisher()
    try:
        while True:
            pub.sync()
            time.sleep(POLL)
    except KeyboardInterrupt:
        pass
    finally:
        pub.stop()
        server.shutdown()


if __name__ == "__main__":
    sys.exit(main())
