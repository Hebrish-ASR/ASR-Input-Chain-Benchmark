# ASR Input-Chain Benchmark

Which input processing (high-pass, limiter, auto gain, compression, EQ, dereverberation,
denoisers) actually lowers **word error rate**, measured on one speaker's real dictation, for a
**USB headset mic** and a **laptop's internal mic**. It is the evidence behind the chains in
[ASR Mic Tuner](https://github.com/Hebrish-ASR/ASR-Mic-Tuner) (its `docs/effects.md`), and a
one-off: a fixed sentence set, recorded once on both mics at the same time, then every candidate
chain rendered offline over the same raw takes.

Status (2026-12-08): sentence set and recorder ready; recording not yet done; no results.

## Method in one paragraph

50 fresh sentences (`sentences/v1.json`: everyday dictation, developer prompts, numbers as digits,
English-Hebrew code-switching, sibilant/plosive/soft-ending stress), plus 5 s of room tone, are
read once and captured **raw** from both mics simultaneously (`recorder/record.py`). Gain is fixed
for the whole session (logged per take; any change is flagged). Each chain is then applied
offline to the identical raw takes, transcribed by the same models, and scored against the
sentence text. Because every chain sees the same audio, differences are the chain's alone.
Full plan: [`docs/plan.md`](docs/plan.md).

## Record: Microphone Profiler

**Microphone Profiler** (package `mic-profiler`, formerly `asr-bench-recorder`) records the same sentences on every mic, which also makes it useful for comparing and matching microphones and headsets on identical speech. Capture is kept apart from processing: the recorder only takes **raw** audio (native channels,
48 kHz) per microphone, with levels, gain and ASR Mic Tuner's state per take. Chains, sample rates
and bit depths are applied afterwards to the same takes, so new ones can be tested without
recording again.

Install (Ubuntu 26.04, from the Hebrish APT repository):

```bash
curl -fsSL https://ppa.hebrish.app/setup.sh | sudo sh -s mic-profiler
mic-profiler
```

Or the `.deb` from the [releases](https://github.com/Hebrish-ASR/ASR-Input-Chain-Benchmark/releases),
or from a checkout: `/usr/bin/python3 recorder/record.py`. Pick the mic in the list at the top
(Rescan after plugging or pairing one), Space starts and stops a take, R redoes, D deletes, ← →
move. A yellow note warns when ASR Mic or ASR auto gain is running. Recordings: `~/Microphone-Profiler/<session>/`
when installed, `recordings/<session>/` from a checkout (not in Git; published as a dataset with the
results). Details: [`docs/recording.md`](docs/recording.md). On a phone, the Hebrish capture app's
Module menu has the same sentences (see `docs/recording.md`).

## Results

None yet.

## Data

Dataset: [`danielrosehill/ASR-Input-Chain-Benchmark`](https://huggingface.co/datasets/danielrosehill/ASR-Input-Chain-Benchmark):
`desktop/<session>/` raw WAV takes per mic plus a public manifest (device identifiers removed), published by
`with-secrets uv run scripts/sync_hf.py --session <session>` (rerun after each mic); phone takes as `data/validation-*.parquet`
from the Hebrish capture app's Chain benchmark module.

## Results: microphone profile, 2026-12-08

22 microphone setups (20 devices including the laptop and a phone; two Bluetooth headsets recorded directly and via dongle), the same 24 sentences, raw (`results/2026-12-08/scores.md`; explore in the Space
[danielrosehill/Microphone-Profiler-Explorer](https://huggingface.co/spaces/danielrosehill/Microphone-Profiler-Explorer);
takes, metrics and EQ curves in [danielrosehill/Microphone-Profiler-Takes](https://huggingface.co/datasets/danielrosehill/Microphone-Profiler-Takes)).
Same room, same day, one mic at a time: every mic has its own take, intonation kept as consistent as possible.

- **Sabich-Rolling (the speaker's fine-tune) barely cares about the mic**: 17 of 22 mics score 0.7-1.0% WER, inside each other's
  95% intervals. The outliers are single-sentence failures on the short soft-ending sentence (s48): the laptop's built-in mic
  (4.7%, decoded as "Mm.") and the Jabra Evolve 30 II (4.0%, the known "My mother's mother" hallucination); then the Yealink BH70
  over the laptop's own Bluetooth (3.0%), the ATH-M20x StreamSet (2.0%) and the Saramonic BTW (1.7%).
- **Base Parakeet v2 spreads the mics far more** (4.0-10.7%): Bluetooth headsets and the Bluetooth lav are worst (BH70 dongle 9.7%,
  BTW 10.7%), wideband desk and studio mics best. Fine-tuning on the speaker's voice flattened the mic effect.
- **Bluetooth link**: BH70 direct to the laptop 3.0% vs via its dongle 1.0% (Sabich); BH71 1.0% either way.
- **Clipping did not hurt**: the two AT2020 passes with 5-8% of samples clipped scored 0.5% and 1.3%.
- Errors every mic shares are the model's, not the mic's: "shekels" written "NIS", "savta" as "Safta", "zehut" as "zehud".

Run: `MODAL_PROFILE=danielrosehill with-secrets modal run scripts/modal_profile.py` (CPU stage: listening copies, metrics, EQ,
dataset push; L40S stage: both models), then `uv run scripts/score_profile.py`. Cost about US$0.25 including one failed run.

### Processing chains (`results/2026-12-08/chains/scores.md`)

11 chains over all 528 takes, re-implementing ASR Mic Tuner's effects with its default settings (`scripts/modal_chains.py`;
same algorithms, not PipeWire itself). The room is very quiet (almost no background noise), so this tests chains in a quiet room.

- **Nothing measurably helps Sabich-Rolling**: high-pass, limiter, auto gain ("Dictation clean"), compressor, shelf, presence,
  WPE and DeepFilterNet all land within about 0.1 point of raw (1.35% WER), intervals spanning zero.
- **RNNoise hurts**: +0.94 points for Sabich (95% CI +0.56 to +1.4, 5 setups worse), +2.0 for base v2 (15 of 22 worse).
- DeepFilterNet (30 dB cap) is neutral for Sabich, slightly worse for base v2 (+0.38). 8 kHz narrowband costs Sabich +0.18.
- Recommendation for a quiet room: high-pass + auto gain + limiter (ASR Mic "Dictation clean") as a harmless level guard; no denoiser.
  A noisy room is untested here.

### Sound profiles against the AT2020 (`results/2026-12-08/profiles.json`, `scripts/mic_profiles.py`)

The AT2020 is the reference for the speaker's real voice; every mic gets an EQ delta, closeness (RMS dB over 100 Hz-8 kHz), noise
floor and SNR deltas and a generated sound description.

## Previous art

This supersedes [One-Shot Transcription Microphone Eval](https://github.com/danielrosehill/One-Shot-Transcription-Microphone-Eval)
(December 2025 to February 2026: one ~2-minute passage per mic, one take, Whisper-1, 10 to 12 mics; finding: most mics within 4-6% WER,
environment matters more than the mic). This run keeps its conclusion for the speaker's own model and adds per-sentence statistics,
twice the mics, typed categories, a reference mic, processing chains and a browsable dataset. Mics in both: UGREEN CM564 gooseneck,
Samson Q2U, EMEET speakerphone, OnePlus Nord 3. Published per-mic WERs from other studies: [Microphone-WER-Studies](https://huggingface.co/datasets/danielrosehill/Microphone-WER-Studies).


Tag `v1.6` was pushed before its version bump and has no release; v1.7 carries those changes.
