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
