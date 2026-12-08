# Plan

## Inputs

- Sentences: `sentences/v1.json` (50, written 2026-12-08, none in the speaker's training bank: an
  exact-match check against the fine-tune's `data/bank.json` found 0).
- Mics (first session): a USB headset (Audio-Technica ATH-M20x STS, mono) and a laptop's internal
  array mic (2 channels), recorded together.

## Chains (each rendered offline over the same raw takes; mono fold first, as in ASR Mic)

| # | Chain | Question |
|---|---|---|
| 0 | raw (mono fold only) | baseline |
| 1 | high-pass 80 Hz | rumble removal |
| 2 | 1 + limiter −3 dB | clipping protection |
| 3 | 2 + auto gain (EBU R128, −20 LUFS) | level |
| 4 | 3 + compressor 3:1 | soft endings vs lifted noise |
| 5 | 2 + low-shelf cut (proximity effect) | close-mic tilt |
| 6 | 2 + presence +3 dB at 3 kHz | consonants |
| 7 | WPE dereverberation + 2 | reverb, mostly the internal mic |
| 8 | 2 + RNNoise | light neural denoise |
| 9 | 2 + DeepFilterNet (30 dB cap) | strong neural denoise |
| 10 | chain 2 at 16 kHz (ASR Mic "Match ASR model") | does PipeWire's resample help vs the app's |

Renders must match ASR Mic: the same plugins (PipeWire builtin biquads, ebur128, swh LADSPA,
RNNoise, DeepFilterNet) with the same settings as `asrmictuner/engine.py`. WPE has no PipeWire
plugin; it is tested offline first (`nara_wpe`, assumed online variant) and built into the live
chain only if it wins.

## Models

The speaker's daily model (Sabich-Rolling, a Parakeet TDT 0.6B v2 fine-tune) and the base
`nvidia/parakeet-tdt-0.6b-v2`; optionally one Whisper (large-v3-turbo) for a different frontend.
Decoding runs on a cloud GPU, never on the recording laptop. Cost is estimated and approved
before the full run; a pilot on a few takes first.

## Scoring

WER per sentence, model, mic and chain, after a shared normalisation (case, punctuation,
digits as written in the sentences). Report per mic: mean WER per chain, the difference from raw
with a paired bootstrap interval over the 50 sentences, and words "heard" in room tone. A chain is
only called better if its interval excludes zero.
