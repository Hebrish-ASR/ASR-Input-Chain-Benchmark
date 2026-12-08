### Hebrish/Sabich-Rolling

| Chain | WER % | vs raw (95% CI) | Mics helped / hurt | Empty |
|---|---|---|---|---|
| c00-raw: raw (mono fold only) | 1.35 | +0.0 (+0.0 to +0.0) | 0 / 0 | 0 |
| c01-hp: high-pass 80 Hz, 24 dB/oct | 1.35 | +0.0 (-0.09 to +0.09) | 1 / 1 | 0 |
| c02-hp-lim: high-pass + limiter -3 dB | 1.37 | +0.02 (-0.08 to +0.11) | 1 / 1 | 0 |
| c03-hp-agc-lim: high-pass + auto gain -20 LUFS + limiter (ASR Mic 'Dictation clean') | 1.35 | +0.0 (-0.11 to +0.11) | 1 / 1 | 0 |
| c04-hp-agc-comp-lim: c03 + compressor 3:1 before the limiter | 1.38 | +0.03 (-0.09 to +0.17) | 0 / 1 | 0 |
| c05-hp-shelf-lim: high-pass + low-shelf -4 dB at 200 Hz (proximity) + limiter | 1.37 | +0.02 (-0.08 to +0.11) | 1 / 1 | 0 |
| c06-hp-presence-lim: high-pass + presence +3 dB at 3 kHz + limiter | 1.37 | +0.02 (-0.08 to +0.09) | 1 / 1 | 0 |
| c07-wpe-hp-lim: WPE dereverberation + high-pass + limiter | 1.38 | +0.03 (-0.06 to +0.12) | 0 / 0 | 0 |
| c08-hp-rnnoise-lim: high-pass + RNNoise + limiter | 2.3 | +0.94 (+0.56 to +1.4) | 1 / 5 | 0 |
| c09-hp-dfn-lim: high-pass + DeepFilterNet (30 dB cap) + limiter | 1.35 | +0.0 (-0.09 to +0.09) | 1 / 1 | 0 |
| c10-narrowband-8k: raw through 8 kHz (telephone band) and back | 1.54 | +0.18 (+0.0 to +0.36) | 1 / 2 | 0 |

### nvidia/parakeet-tdt-0.6b-v2

| Chain | WER % | vs raw (95% CI) | Mics helped / hurt | Empty |
|---|---|---|---|---|
| c00-raw: raw (mono fold only) | 6.73 | +0.0 (+0.0 to +0.0) | 0 / 0 | 2 |
| c01-hp: high-pass 80 Hz, 24 dB/oct | 6.72 | -0.02 (-0.26 to +0.24) | 3 / 3 | 2 |
| c02-hp-lim: high-pass + limiter -3 dB | 6.73 | +0.0 (-0.27 to +0.23) | 2 / 3 | 2 |
| c03-hp-agc-lim: high-pass + auto gain -20 LUFS + limiter (ASR Mic 'Dictation clean') | 6.9 | +0.17 (-0.05 to +0.37) | 0 / 3 | 2 |
| c04-hp-agc-comp-lim: c03 + compressor 3:1 before the limiter | 6.84 | +0.11 (-0.2 to +0.38) | 3 / 7 | 2 |
| c05-hp-shelf-lim: high-pass + low-shelf -4 dB at 200 Hz (proximity) + limiter | 6.78 | +0.05 (-0.15 to +0.24) | 3 / 3 | 2 |
| c06-hp-presence-lim: high-pass + presence +3 dB at 3 kHz + limiter | 6.69 | -0.05 (-0.3 to +0.21) | 3 / 2 | 2 |
| c07-wpe-hp-lim: WPE dereverberation + high-pass + limiter | 6.67 | -0.06 (-0.36 to +0.2) | 4 / 3 | 2 |
| c08-hp-rnnoise-lim: high-pass + RNNoise + limiter | 8.76 | +2.02 (+1.34 to +2.75) | 2 / 15 | 1 |
| c09-hp-dfn-lim: high-pass + DeepFilterNet (30 dB cap) + limiter | 7.11 | +0.38 (-0.02 to +0.81) | 0 / 7 | 2 |
| c10-narrowband-8k: raw through 8 kHz (telephone band) and back | 6.63 | -0.11 (-0.77 to +0.62) | 9 / 8 | 2 |

