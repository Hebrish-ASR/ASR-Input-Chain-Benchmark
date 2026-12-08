# CLAUDE.md

One-off WER benchmark of ASR input-processing chains (headset vs internal mic). Start at
`README.md`, then `docs/plan.md` and `docs/recording.md`. Public: no hostnames, serials,
tokens or personal paths in committed files. Recordings stay out of Git (`recordings/`).
Decoding never runs on the recording laptop. Release tier: small.

Releases: `v1.0`, `v1.1` … (tier small). VERSION in `recorder/record.py`; tag `v<VERSION>` →
`.github/workflows/release.yml` builds the .deb (never locally). Then publish it to the Hebrish APT
repo from the Hebrish app repo: `gh release download v<VERSION> -R Hebrish-ASR/ASR-Input-Chain-Benchmark
-p '*.deb' -D <dir>` and, in `Hebrish-App/desktop`, `with-secrets scripts/publish-apt.sh <dir>/<deb>`
(packages `mic-profiler` and the old `asr-bench-recorder` are in its KNOWN list).
