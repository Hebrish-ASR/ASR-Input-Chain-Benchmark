# Recording

`recorder/record.py` (PyQt6, PipeWire; standard library otherwise; run with the system
`/usr/bin/python3`, which has `python3-pyqt6`).

- **Both mics at once.** One `pw-record` stream per mic, started together for every take, raw:
  48 kHz, the mic's native channel count (a laptop array mic is often 2 channels; both are kept),
  32-bit PCM WAV. The streams are not sample-locked (separate device clocks); each file is
  scored against the sentence on its own, so they need not be.
- **Takes:** `recordings/<session>/<mic label>/<sentence id>.wav`; `manifest.json` holds per take
  and mic: text, kind, duration, peak and speech level (dBFS, loudest channel; speech = RMS of the
  loudest 30% of 20 ms frames), analog gain index and dB, and flags. A session folder resumes at
  the first sentence without a take.
- **First item: room tone** (5 s of silence, stops by itself): the noise floor per mic, and a
  check that no chain makes a model "hear" words in silence.
- **Gain stays fixed.** Set each mic's gain once before starting (ASR Mic Tuner's tune is fine),
  then leave it. The recorder reads each mic's analog gain and PipeWire volume from
  `asr-mic-tuner --list --json` at the start and after every take; a change is flagged
  ("gain changed since start") and the take should be redone. It refuses to start while ASR Mic
  Tuner's **ASR auto gain** is on (it moves the hardware gain while you speak); turn it off in the
  Tuner's tray menu for the session (`--allow-autogain` overrides).
- **Flags after each take:** CLIPPED (peak ≥ −0.5 dBFS), too quiet (speech under −45 dBFS),
  gain changed. A flagged take does not advance: R to redo, → to keep it.
- **Read the sentence exactly**, at normal dictation pace and distance, as you would dictate.

Tested 2026-12-08 (offscreen, one take, a USB headset mic and a laptop internal array mic):
both files written at the same length, levels and gains logged.
