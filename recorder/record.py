#!/usr/bin/python3
"""Microphone Profiler: the same read-aloud sentences, recorded raw on every microphone.

For benchmarking input chains and ASR accuracy per mic, and for matching or comparing
microphones and headsets on identical speech (formerly ASR Bench Recorder, v1.0 to v1.1).

Records a fixed sentence set on one microphone at a time, raw (the mic's native channels at
48 kHz, no effects), with levels, gain and ASR Mic Tuner's state saved per take. Nothing is
processed here: chains, sample rates and bit depths are applied afterwards to the same raw
takes, so any of them can be tested later without recording again.

    mic-profiler                       # the window; pick the mic in its list
    mic-profiler --list                # show inputs and exit
    mic-profiler --subset all          # all 50 sentences instead of core24

Keys: Space start/stop a take · R redo · D delete this take · ← → move · Esc discard the take.

One mic at a time (2026-12-08): pick the mic in the window's list (Rescan after plugging or
pairing one); every pass goes into the same session and manifest. Several mics at once (repeat
--mic) works in principle, but on one laptop a USB headset intermittently delivered silence while
another mic recorded with it.

Needs PipeWire (`pw-record`, `pactl`) and PyQt6 (Ubuntu: python3-pyqt6); standard library
otherwise. Docs: docs/recording.md in https://github.com/Hebrish-ASR/ASR-Input-Chain-Benchmark.
"""

import argparse
import json
import math
import os
import re
import signal
import subprocess
import sys
import time
import wave
from array import array
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QApplication, QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

VERSION = "1.7"
APP = "mic-profiler"
ROOT = Path(__file__).resolve().parent.parent
# From a source checkout: the repo's sentences/ and recordings/. Installed (.deb): sentences in
# /usr/share/mic-profiler, recordings in ~/Microphone-Profiler.
FROM_SOURCE = (ROOT / "sentences" / "v1.json").exists() and (ROOT / "recorder").is_dir()
SENTENCES = ROOT / "sentences/v1.json" if FROM_SOURCE else Path(f"/usr/share/{APP}/sentences/v1.json")
RECORDINGS = ROOT / "recordings" if FROM_SOURCE else Path.home() / "Microphone-Profiler"
TUNER_STATE = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "asr-mic-tuner/asr-mic-state.json"
RATE = 48000
TAIL_S = 0.4                 # keep recording this long after Space, so the last word is whole
ROOM_S = 5.0                 # length of the room-tone take
CLIP_DBFS = -0.5             # a peak at or above this counts as clipped
QUIET_DBFS = -45.0           # speech RMS under this is too quiet to be a fair test
TUNER_SETTINGS = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "asr-mic-tuner/settings.json"
ROOM = {"id": "room", "kind": "room", "text": "Room tone: stay quiet for 5 seconds."}

# How to place each mic, shown in the banner. Matched on the label or description, first hit wins.
PLACEMENT = [(("internal", "laptop", "pci"), "laptop mic: sit at your normal distance from the laptop"),
             (("headset", "ath", "yealink", "jabra", "evolve"), "headset: wear it, mic boom at your mouth"),
             (("q2u", "handheld", "dynamic"), "hold it up to your mouth"),
             (("lav", "lapel", "ulanzi", "wm10"), "clip it to your collar"),
             (("conference", "speakerphone"), "on the desk where it sits for a call, at your usual sitting distance"),
             (("at2020", "condenser"), "condenser on a stand: about a hand's width from your mouth, slightly off-axis; 48V phantom on")]


def placement(m):
    text = (m["label"] + " " + m["description"]).lower()
    return next((hint for keys, hint in PLACEMENT if any(k in text for k in keys)), "use it as you normally would")


# ---------------------------------------------------------------- devices

def sources():
    out = subprocess.run(["pactl", "-f", "json", "list", "sources"], capture_output=True, text=True).stdout
    found = []
    for s in json.loads(out or "[]"):
        if s["name"].endswith(".monitor") or not s["name"].startswith(("alsa_input.", "bluez_input.")):
            continue
        spec = s.get("sample_specification", "")
        ch = re.search(r"(\d+)ch", spec)
        found.append({"node": s["name"], "description": s.get("description", s["name"]),
                      "channels": int(ch.group(1)) if ch else 1, "spec": spec,
                      "port": s.get("active_port")})
    return found


# XLR mics come through an audio interface, which names the device; the mic is mapped here
# (2026-12-08: an AT2020 on an Alctron XU-2MK3). Another mic on the same interface: --label.
LABELS = [(("pci", "internal"), "internal"), (("q2u",), "q2u"), (("ath-m",), "headset"),
          (("boya", "by-cm"), "boya"), (("alctron", "xu-2mk3"), "at2020"),
          (("um02",), "um02-conference"),
          # generic chipset name; on 2026-12-08 the only Jieli device was the Ulanzi WM-10 receiver
          (("jieli",), "ulanzi-wm10"), (("sc230",), "sc230-speakerphone")]
# label -> (microphone, audio interface): written into the manifest's mic entry as parametric data
INTERFACE_MICS = {"at2020": ("Audio-Technica AT2020", "Alctron XU-2MK3")}
# label -> extra facts written into the manifest's mic entry (inventory asset ids are the owner's own)
MIC_FACTS = {"ulanzi-wm10": {"mic": "Ulanzi WM-10 wireless lavalier (USB-C receiver)", "form": "lavalier", "link": "2.4 GHz wireless to its USB receiver", "inventory_asset": "000-012"},
             "um02-conference": {"mic": "UM02 USB conference microphone", "form": "conference", "inventory_asset": "007-194"}}


def label_for(m):
    """A short, stable label per mic; Bluetooth gets '-bt' so the same headset wired and over
    Bluetooth stay apart (e.g. yealink-usb, yealink-bt)."""
    text = (m["node"] + " " + m["description"]).lower()
    base = next((lab for keys, lab in LABELS if any(k in text for k in keys)), None)
    if base is None:
        base = slug(" ".join(m["description"].split()[:2]))
    if m["node"].startswith("bluez_input."):
        return base + "-bt"
    return base + ("-usb" if base not in {"internal", "q2u", "headset", "boya", "at2020", "um02-conference", "sc230-speakerphone", "ulanzi-wm10"} and "usb" in m["node"] else "")


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "mic"


def pick(mics_arg):
    have = sources()
    if not mics_arg:
        return [dict(m, label=label_for(m)) for m in have]
    chosen = []
    for spec in mics_arg:
        label, _, needle = spec.partition("=") if "=" in spec else (None, "", spec)
        hits = [m for m in have if needle.lower() in (m["node"] + " " + m["description"]).lower()]
        if len(hits) != 1:
            sys.exit(f"--mic {spec!r} matches {len(hits)} inputs; use --list and a more specific name")
        chosen.append(dict(hits[0], label=label or label_for(hits[0])))
    return chosen


def gains():
    """Analog gain per node from ASR Mic Tuner, if installed ({node: {...}}); else {}."""
    try:
        out = subprocess.run(["asr-mic-tuner", "--list", "--json"], capture_output=True, text=True, timeout=20).stdout
        return {d["name"]: dict(d.get("gain") or {}, mic_key=d.get("mic_key"),
                                pipewire_volume_percent=d.get("pipewire_volume_percent"))
                for d in json.loads(out) if d.get("hardware")}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


def autogain_on():
    try:
        return bool(json.loads(TUNER_SETTINGS.read_text()).get("asr_autogain"))
    except (OSError, ValueError):
        return False


def tuner_state():
    """What ASR Mic Tuner is doing, written with every take (None if it is not installed): whether ASR Mic
    runs and with which chain, and the gain automation. The takes are raw hardware captures either way;
    this documents the conditions."""
    if not TUNER_SETTINGS.parent.is_dir():
        return None
    try:
        settings = json.loads(TUNER_SETTINGS.read_text())
    except (OSError, ValueError):
        settings = {}
    try:
        state = json.loads(TUNER_STATE.read_text())
    except (OSError, ValueError):
        state = {}
    active = subprocess.run(["systemctl", "--user", "is-active", "asr-mic-tuner-asr-mic.service"],
                            capture_output=True, text=True).stdout.strip() == "active"
    tray = subprocess.run(["pgrep", "-f", "asr-mic-tuner --tray"], capture_output=True).returncode == 0
    return {"asr_mic_running": active, "tray_running": tray,
            "asr_mic_chain": state.get("chain") if active else None,
            "asr_mic_fed_by": state.get("device") if active else None,
            "asr_autogain": settings.get("asr_autogain"), "follow_default_mic": settings.get("follow_default_mic")}


def set_autogain(on):
    """Turn ASR Mic Tuner's ASR auto gain on or off through its own settings store (atomic; a
    running tray picks the change up within about 2 s). True if it worked."""
    for lib in ("/usr/lib/asr-mic-tuner",):
        if Path(lib).is_dir() and lib not in sys.path:
            sys.path.append(lib)
    try:
        from asrmictuner import store
        settings = store.load_settings()
        settings["asr_autogain"] = bool(on)
        store.save_settings(settings)
        return autogain_on() == bool(on)
    except Exception:
        return False


# ---------------------------------------------------------------- audio checks

def levels(path):
    """Peak and RMS in dBFS of the loudest channel, plus duration."""
    with wave.open(str(path)) as w:
        ch, width, n = w.getnchannels(), w.getsampwidth(), w.getnframes()
        raw = w.readframes(n)
    if width != 4 or n == 0:
        return {"seconds": n / RATE, "peak_dbfs": None, "rms_dbfs": None}
    a = array("i"); a.frombytes(raw)
    full = 2 ** 31
    best = None
    for c in range(ch):
        x = a[c::ch]
        peak = max(abs(min(x)), abs(max(x))) / full
        # RMS of the loudest 30% of 20 ms frames: the speech part, not the pauses.
        f = int(RATE * 0.02)
        frames = sorted((sum(v * v for v in x[i:i + f]) / f) ** 0.5 / full for i in range(0, len(x) - f, f))
        top = frames[int(len(frames) * 0.7):] or [0.0]
        rms = (sum(v * v for v in top) / len(top)) ** 0.5
        db = lambda v: round(20 * math.log10(v), 1) if v > 0 else -120.0
        cand = {"peak_dbfs": db(peak), "rms_dbfs": db(rms)}
        if best is None or cand["peak_dbfs"] > best["peak_dbfs"]:
            best = cand
    return dict(best, seconds=round(n / RATE, 2))


# ---------------------------------------------------------------- the window

class Recorder(QWidget):
    def __init__(self, mics, items, out, allow_autogain):
        super().__init__()
        self.mics, self.items, self.out, self.allow_autogain = mics, items, out, allow_autogain
        # ASR auto gain moves the hardware gain while you speak: off for the session, back on at close.
        self.restore_autogain = False
        if autogain_on() and not allow_autogain:
            if set_autogain(False):
                self.restore_autogain = True
                time.sleep(2.5)            # let a running Tuner tray take the change in
        self.manifest_path = out / "manifest.json"
        self.manifest = json.loads(self.manifest_path.read_text()) if self.manifest_path.exists() else {
            "created": datetime.now().astimezone().isoformat(timespec="seconds"), "takes": {}}
        self.manifest.setdefault("mics", {}); self.manifest.setdefault("gains_at_start", {})
        self.procs, self.started = [], None
        self.setWindowTitle("Microphone Profiler")
        self.resize(1100, 560)
        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        row.addWidget(QLabel("Microphone:"))
        self.picker = QComboBox(); self.picker.setFont(QFont("Sans", 12))
        self.picker.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.picker.activated.connect(self._picked)
        row.addWidget(self.picker, 1)
        rescan = QPushButton("Rescan"); rescan.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        rescan.setToolTip("Look for mics plugged in or paired since the window opened")
        rescan.clicked.connect(self._fill_picker)
        row.addWidget(rescan)
        lay.addLayout(row)
        self.note = QLabel(); self.note.setWordWrap(True)
        self.note.setStyleSheet("background: #fff4ce; color: #5c4400; padding: 6px; border-radius: 4px")
        lay.addWidget(self.note)
        self.banner = QLabel()
        self.banner.setFont(QFont("Sans", 20, QFont.Weight.Bold)); self.banner.setWordWrap(True)
        self.banner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.banner.setStyleSheet("background: #1f4e8c; color: white; padding: 10px; border-radius: 6px")
        lay.addWidget(self.banner)
        self.count = QLabel(); self.count.setFont(QFont("Sans", 13))
        self.text = QLabel(); self.text.setWordWrap(True); self.text.setFont(QFont("Sans", 30))
        self.text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.state = QLabel(); self.state.setFont(QFont("Sans", 16)); self.state.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.state.setWordWrap(True)
        self.result = QLabel(); self.result.setFont(QFont("Monospace", 12)); self.result.setWordWrap(True)
        self.help = QLabel("Space: start / stop   ·   R: redo   ·   D: delete take   ·   ← →: move   ·   Esc: discard take")
        self.help.setStyleSheet("color: #888")
        for w in (self.count, self.text, self.state, self.result, self.help):
            lay.addWidget(w)
        lay.setStretch(2, 1)
        self.timer = QTimer(self); self.timer.timeout.connect(self._tick)
        self._fill_picker(select=mics[0]["node"] if mics else None)

    # -- the mic of this pass
    def _progress(self, label):
        n = sum(1 for it in self.items if label in self.manifest["takes"].get(it["id"], {}).get("mics", {}))
        return f"{n}/{len(self.items)}"

    def _fill_picker(self, select=None):
        if self.procs:
            return
        current = select or (self.mics[0]["node"] if self.mics else None)
        self.choices = [dict(m, label=label_for(m)) for m in sources()]
        self.picker.clear()
        for m in self.choices:
            self.picker.addItem(f"{m['label'].upper()}   {self._progress(m['label'])}   ·   {m['description']}", m["node"])
        idx = max(0, self.picker.findData(current)) if current else 0
        if self.choices:
            self.picker.setCurrentIndex(idx)
            self._use(self.choices[idx])

    def _picked(self, idx):
        if self.procs:
            return
        self.picker.setCurrentIndex(idx)
        self._use(self.choices[idx])
        self.setFocus()

    def _use(self, mic):
        """Make `mic` the one this pass records; record its details and gain in the manifest."""
        # A label already used in this session by a different device gets a suffix, so plugging in
        # another mic of the same brand never takes over an earlier pass (Jabra Evolve2 / Speak 510, 2026-12-08).
        base, k = mic["label"], 2
        while (self.manifest["mics"].get(mic["label"], {}).get("node") not in (None, mic["node"])):
            mic = dict(mic, label=f"{base}-{k}"); k += 1
        self.mics = [mic]
        self.manifest["mics"][mic["label"]] = {k: mic[k] for k in ("node", "description", "channels", "spec", "port")}
        if mic["label"] in INTERFACE_MICS:
            self.manifest["mics"][mic["label"]].update(zip(("mic", "interface"), INTERFACE_MICS[mic["label"]]))
        self.manifest["mics"][mic["label"]].update(MIC_FACTS.get(mic["label"], {}))
        self.start_gains = gains()
        self.manifest["gains_at_start"].setdefault(mic["label"], self.start_gains.get(mic["node"]))
        self._save()
        self.banner.setText(f"MIC: {mic['label'].upper()}   —   {placement(mic)}")
        self.i = next((k for k, it in enumerate(self.items) if not self._done(it["id"])), len(self.items) - 1)
        self._show()

    # -- helpers
    def _done(self, sid):
        """Recorded on every mic of this pass."""
        take = self.manifest["takes"].get(sid)
        return bool(take) and all(m["label"] in take["mics"] for m in self.mics)

    def _save(self):
        tmp = self.manifest_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.manifest, indent=2, ensure_ascii=False) + "\n")
        tmp.replace(self.manifest_path)

    def _safety(self):
        """The yellow note: anything that could make a raw take less than raw."""
        t = tuner_state()
        lines = []
        if t and t["asr_mic_running"]:
            lines.append("ASR Mic is running: for the cleanest raw takes, stop it for the session "
                         "(ASR Mic Tuner tray → untick 'ASR Mic running'). Its state is saved with every take either way.")
        if t and t["asr_autogain"]:
            lines.append("ASR auto gain is on and will move the mic gain while you speak: turn it off in the Tuner's tray.")
        self.note.setText("⚠ " + "  ".join(lines) if lines else "")
        self.note.setVisible(bool(lines))

    def _show(self, note=""):
        self._safety()
        it = self.items[self.i]
        done = sum(1 for x in self.items if self._done(x["id"]))
        self.count.setText(f"{self.i + 1} / {len(self.items)}   ·   {it['id']} ({it['kind']})   ·   "
                           f"{done} recorded   ·   mics: {', '.join(m['label'] for m in self.mics)}")
        self.text.setText(it["text"])
        taken = self._done(it["id"])
        self.text.setStyleSheet("color: #2ea44f" if taken else "")
        if self.procs:
            self.state.setText("● Recording: read the sentence, then press Space")
            self.state.setStyleSheet("color: #d43333")
        else:
            self.state.setText(note or ("Recorded. Space or → for the next, R to redo." if taken
                                        else "Press Space, then read the sentence."))
            self.state.setStyleSheet("")
        if not self.procs:
            take = self.manifest["takes"].get(it["id"])
            mine = {k: v for k, v in (take or {}).get("mics", {}).items() if k in {m["label"] for m in self.mics}}
            self.result.setText(self._describe({"mics": mine}) if mine else "")

    def _describe(self, take):
        lines = []
        for label, r in take["mics"].items():
            flag = []
            if r.get("clipped"): flag.append("CLIPPED")
            if r.get("too_quiet"): flag.append("too quiet")
            if r.get("gain_changed"): flag.append("gain changed since start")
            lines.append(f"{label:>14}: peak {r.get('peak_dbfs')} dBFS, speech {r.get('rms_dbfs')} dBFS, "
                         f"{r.get('seconds')} s  {'  ⚠ ' + ', '.join(flag) if flag else ''}")
        return "\n".join(lines)

    # -- recording
    def _start(self):
        if autogain_on() and not self.allow_autogain:
            self._show("ASR auto gain is on in ASR Mic Tuner and could not be turned off from here. "
                       "Turn it off in the Tuner's tray menu, then press Space.")
            self.state.setStyleSheet("color: #d43333")
            return
        it = self.items[self.i]
        self.pending = {}
        for m in self.mics:
            d = self.out / m["label"]; d.mkdir(parents=True, exist_ok=True)
            path = d / f"{it['id']}.wav.part"
            self.pending[m["label"]] = path
            self.procs.append(subprocess.Popen(
                ["pw-record", "--target", m["node"], "--rate", str(RATE), "--channels", str(m["channels"]),
                 "--format", "s32", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        self.started = time.monotonic()
        if it["id"] == "room":
            QTimer.singleShot(int(ROOM_S * 1000), self._stop)
        self.timer.start(100)
        self._show()

    def _tick(self):
        if self.procs:
            t = time.monotonic() - self.started
            self.state.setText(f"● Room tone: stay quiet, {max(0.0, ROOM_S - t):3.1f} s left"
                               if self.items[self.i]["id"] == "room"
                               else f"● Recording {t:4.1f} s: press Space when done")

    def _halt(self):
        procs, self.procs = self.procs, []
        for p in procs:
            p.send_signal(signal.SIGINT)
        for p in procs:
            try:
                p.wait(timeout=3)
            except subprocess.TimeoutExpired:
                p.kill()
        self.timer.stop()

    def _stop(self):
        if not self.procs:
            return
        QApplication.processEvents()
        time.sleep(TAIL_S)
        self._halt()
        it = self.items[self.i]
        now = gains()
        take = self.manifest["takes"].get(it["id"]) or {"text": it["text"], "kind": it["kind"], "mics": {}}
        take["recorded"] = datetime.now().astimezone().isoformat(timespec="seconds")
        tuner = tuner_state()
        for m in self.mics:
            part = self.pending[m["label"]]
            final = part.with_suffix("")          # drop .part
            part.replace(final)
            r = levels(final)
            g0, g1 = self.start_gains.get(m["node"]) or {}, now.get(m["node"]) or {}
            r.update(file=str(final.relative_to(self.out)), gain=g1.get("index"), gain_db=g1.get("db"),
                     clipped=r["peak_dbfs"] is not None and r["peak_dbfs"] >= CLIP_DBFS,  # not `or`: 0.0 dBFS is falsy (missed every clip until v1.4)
                     too_quiet=it["id"] != "room" and (-120 if r["rms_dbfs"] is None else r["rms_dbfs"]) < QUIET_DBFS,
                     gain_changed=bool(g0) and (g0.get("index"), g0.get("pipewire_volume_percent"))
                     != (g1.get("index"), g1.get("pipewire_volume_percent")))
            r["recorded"] = take["recorded"]
            r["asr_mic_tuner"] = tuner
            r["recorder_version"] = VERSION
            take["mics"][m["label"]] = r
        self.manifest["takes"][it["id"]] = take
        self._save()
        self.picker.setItemText(max(0, self.picker.findData(self.mics[0]["node"])), f"{self.mics[0]['label'].upper()}   "
                                f"{self._progress(self.mics[0]['label'])}   ·   {self.mics[0]['description']}")
        bad = any(take["mics"][m["label"]][k] for m in self.mics for k in ("clipped", "too_quiet", "gain_changed"))
        if not bad and self.i < len(self.items) - 1:
            self.i += 1
            self._show("Saved. Next one:")
            self.result.setText(f"previous ({it['id']}):\n" + self._describe(
                {"mics": {m["label"]: take["mics"][m["label"]] for m in self.mics}}))
        else:
            self._show("Check the warning below; R to redo, → to keep it and go on." if bad else
                       "This mic is done. Pick the next mic in the list at the top (Rescan after plugging one in).")

    def _discard(self):
        if self.procs:
            self._halt()
            for path in self.pending.values():
                path.unlink(missing_ok=True)
            self._show("Discarded. Space to record it again.")

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key.Key_Space:
            if self.procs and self.items[self.i]["id"] == "room":
                return                     # room tone stops by itself after ROOM_S
            self._stop() if self.procs else self._start()
        elif self.procs:
            if k == Qt.Key.Key_Escape:
                self._discard()
        elif k == Qt.Key.Key_R:
            self._start()
        elif k == Qt.Key.Key_D:
            self._delete()
        elif k == Qt.Key.Key_Right and self.i < len(self.items) - 1:
            self.i += 1; self._show()
        elif k == Qt.Key.Key_Left and self.i > 0:
            self.i -= 1; self._show()

    def _delete(self):
        """D: delete this sentence's take on this pass's mics (files and manifest entry)."""
        it = self.items[self.i]
        take = self.manifest["takes"].get(it["id"])
        if not take:
            return
        for m in self.mics:
            r = take["mics"].pop(m["label"], None)
            if r:
                (self.out / r["file"]).unlink(missing_ok=True)
        if not take["mics"]:
            del self.manifest["takes"][it["id"]]
        self._save()
        self._show("Take deleted. Space to record it again.")

    def closeEvent(self, e):
        self._discard()
        if self.restore_autogain:
            set_autogain(True)
        super().closeEvent(e)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--mic", action="append", metavar="[LABEL=]NAME",
                    help="an input to record, by part of its node name or description; repeat for each mic. "
                         "Default: every hardware input")
    ap.add_argument("--sentences", default=str(SENTENCES))
    ap.add_argument("--out", default=str(RECORDINGS), help=f"folder for sessions (default {RECORDINGS})")
    ap.add_argument("--version", action="version", version=f"{APP} {VERSION}")
    ap.add_argument("--subset", default="core24",
                    help="named subset in the sentences file (default core24, read on every mic); 'all' for every sentence")
    ap.add_argument("--session", default=datetime.now().strftime("%Y-%m-%d"),
                    help="folder under recordings/ (default: today); an existing one resumes")
    ap.add_argument("--no-room-tone", action="store_true", help="skip the 5 s room-tone take at the start")
    ap.add_argument("--allow-autogain", action="store_true",
                    help="leave ASR Mic Tuner's ASR auto gain as it is (by default it is turned off for the "
                         "session and back on when the window closes; gain may move between takes if on)")
    ap.add_argument("--list", action="store_true", help="list inputs and exit")
    a = ap.parse_args()
    if a.list:
        for m in sources():
            print(f"{m['node']}\n    {m['description']} · {m['spec']} · port {m['port']}")
        return 0
    mics = pick(a.mic)[:1] if a.mic else []     # the window's picker chooses; --mic preselects one
    if len({m["label"] for m in mics}) != len(mics):
        sys.exit("two mics have the same label; name them with --mic LABEL=NAME")
    data = json.loads(Path(a.sentences).read_text())
    items = data["sentences"]
    if a.subset != "all":
        keep = data.get("subsets", {}).get(a.subset, {}).get("ids")
        if not keep:
            sys.exit(f"no subset {a.subset!r} in {a.sentences}")
        items = [it for it in items if it["id"] in keep]
    if not a.no_room_tone:
        items = [ROOM] + items
    out = Path(a.out).expanduser() / a.session
    out.mkdir(parents=True, exist_ok=True)
    app = QApplication(sys.argv)
    w = Recorder(mics, items, out, a.allow_autogain)
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
