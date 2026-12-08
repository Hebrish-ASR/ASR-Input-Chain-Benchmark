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

## Record

```bash
/usr/bin/python3 recorder/record.py --list                        # inputs
/usr/bin/python3 recorder/record.py --mic headset=ATH --mic internal=pci
```

Space starts and stops a take, R redoes it, ← → move, Esc discards. Details and the gain rules:
[`docs/recording.md`](docs/recording.md). Recordings go to `recordings/<date>/` (not in Git;
published as a dataset with the results).

## Results

None yet.
