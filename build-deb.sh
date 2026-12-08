#!/usr/bin/env bash
# Build the asr-bench-recorder .deb into dist/. Runs on GitHub Actions (release.yml), never on a
# maintainer's laptop. Version: VERSION in recorder/record.py.
set -euo pipefail
cd "$(dirname "$0")"
VERSION="${1:-$(sed -n 's/^VERSION = "\(.*\)"/\1/p' recorder/record.py)}"
PKG=asr-bench-recorder
ROOT="dist/${PKG}_${VERSION}_all"
rm -rf "$ROOT"
mkdir -p "$ROOT/DEBIAN" "$ROOT/usr/bin" "$ROOT/usr/lib/$PKG" "$ROOT/usr/share/$PKG/sentences" \
         "$ROOT/usr/share/applications" "$ROOT/usr/share/doc/$PKG"
install -m 644 recorder/record.py "$ROOT/usr/lib/$PKG/record.py"
install -m 644 sentences/v1.json "$ROOT/usr/share/$PKG/sentences/v1.json"
install -m 644 packaging/$PKG.desktop "$ROOT/usr/share/applications/"
install -m 644 README.md docs/recording.md docs/plan.md "$ROOT/usr/share/doc/$PKG/"
cat > "$ROOT/usr/bin/$PKG" <<'WRAPPER'
#!/bin/sh
exec /usr/bin/python3 /usr/lib/asr-bench-recorder/record.py "$@"
WRAPPER
chmod 755 "$ROOT/usr/bin/$PKG"
cat > "$ROOT/DEBIAN/control" <<CONTROL
Package: $PKG
Version: $VERSION
Section: sound
Priority: optional
Architecture: all
Depends: python3, python3-pyqt6, pipewire-bin, pulseaudio-utils
Suggests: asr-mic-tuner
Maintainer: Hebrish <info@hebrish.app>
Homepage: https://github.com/Hebrish-ASR/ASR-Input-Chain-Benchmark
Description: Raw per-microphone read-aloud recorder for ASR input-chain benchmarking
 Records a fixed sentence set on one microphone at a time, raw (native channels,
 48 kHz), with levels, gain and ASR Mic Tuner state per take, so processing chains,
 sample rates and bit depths can be applied afterwards and scored by word error rate.
CONTROL
dpkg-deb --root-owner-group --build "$ROOT" "dist/${PKG}_${VERSION}_all.deb"
