# Recording

`recorder/record.py` (PyQt6, PipeWire; standard library otherwise; run with the system
`/usr/bin/python3`, which has `python3-pyqt6`).

- **One mic at a time (recommended; found 2026-12-08).** Pick the mic in the list at the top of
  the window (it shows each mic's progress, e.g. `Q2U 7/16`; **Rescan** after plugging in or pairing
  one). Every pass goes into the same session `manifest.json`; a sentence counts as done per mic.
  Labels are short and stable (`label_for`): `internal`, `q2u`, `headset` (ATH), `jabra`, others
  from their name with `-usb`, and `-bt` for a Bluetooth input, so one headset wired and over
  Bluetooth stays two mics. `--mic` only preselects one. Simultaneous capture (below) works in principle, but on the test laptop the USB
  headset intermittently delivered silence (noise floor, about −73 dBFS) while another mic recorded
  at the same time, and worked alone. `pw-top` showed it running as a follower of the internal
  mic's driver. Not resolved; sequential passes avoid it. The cost: mic-vs-mic differences include
  reading-to-reading variation; chain-vs-chain differences within a mic do not.
- **Several mics at once** (`--mic` repeated). One `pw-record` stream per mic, started together for every take, raw:
  48 kHz, the mic's native channel count (a laptop array mic is often 2 channels; both are kept),
  32-bit PCM WAV. The streams are not sample-locked (separate device clocks); each file is
  scored against the sentence on its own, so they need not be.
- **Phone (added 2026-12-08):** the capture app's Module menu (General) → **Chain benchmark** serves the same `core15`
  sentences, verbatim (set `cb1.0`), one take each; the phone's input is recorded as `microphone` with every take, and
  takes publish to the public dataset [`danielrosehill/ASR-Input-Chain-Benchmark`](https://huggingface.co/datasets/danielrosehill/ASR-Input-Chain-Benchmark).
- **Takes:** `recordings/<session>/<mic label>/<sentence id>.wav`; `manifest.json` holds per take
  and mic: text, kind, duration, peak and speech level (dBFS, loudest channel; speech = RMS of the
  loudest 30% of 20 ms frames), analog gain index and dB, and flags. A session folder resumes at
  the first sentence without a take.
- **First item: room tone** (5 s of silence, stops by itself): the noise floor per mic, and a
  check that no chain makes a model "hear" words in silence.
- **Gain stays fixed.** Set each mic's gain once before starting (ASR Mic Tuner's tune is fine),
  then leave it. The recorder reads each mic's analog gain and PipeWire volume from
  `asr-mic-tuner --list --json` at the start and after every take; a change is flagged
  ("gain changed since start") and the take should be redone. ASR Mic Tuner's **ASR auto gain**
  moves the hardware gain while you speak, so the recorder turns it off when it opens (through the
  Tuner's own settings store, `asrmictuner.store`) and back on when the window closes;
  `--allow-autogain` leaves it alone. If it cannot be turned off, Space shows why and does not record.
  (Before 2026-12-08 evening it only refused to start, with a one-line message cut off by the
  window edge: it looked as if Space did nothing.)
- **Room tone** counts down 5 s and stops by itself; Space does nothing during it.
- **Flags after each take:** CLIPPED (peak ≥ −0.5 dBFS), too quiet (speech under −45 dBFS),
  gain changed. A flagged take does not advance: R to redo, → to keep it.
- **Sentences per mic:** the `core24` subset by default since v1.1 (`--subset all` for the 50): 14 everyday,
  3 developer, 2 numbers, 3 code-switching, 2 short/soft-ending. It is `core15` (v1.0) without s41, a
  tongue-twister that was unpleasant to read, plus 10 everyday sentences (Daniel, 2026-12-08). About 240
  words per mic.
- **D** deletes the current sentence's take on this pass's mics (file and manifest entry).
- **Read the sentence exactly**, at normal dictation pace and distance, as you would dictate.

Tested 2026-12-08 (offscreen, one take, a USB headset mic and a laptop internal array mic):
both files written at the same length, levels and gains logged.
