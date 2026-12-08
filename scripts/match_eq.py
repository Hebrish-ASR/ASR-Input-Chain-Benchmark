"""Microphone matching EQ: derive a filter that makes one mic sound like another, from the same speaker's same sentences.

    /usr/bin/python3 scripts/match_eq.py --source samson-q2u --target ath-m20x-sts [--session 2026-12-08] [--taps 4095]

Method (audio to audio, tone only):
  1. Long-term average spectrum (LTAS) of each mic's speech: mono fold, 48 kHz, Welch (4096-point), loud frames only
     (the top 40% of 20 ms frames), averaged over the derivation sentences.
  2. Correction curve = target LTAS / source LTAS in dB, smoothed to 1/6 octave, limited to +/-12 dB, held flat below
     60 Hz, and boosts capped at +3 dB where the source has little energy (above its 99.5% energy point) so its noise
     is not lifted.
  3. A linear-phase FIR from that curve (scipy firwin2), applied with fftconvolve; output level matched to the
     target's median speech loudness.
Validation: odd sentences derive the filter, even sentences test it (held out). Reported: RMS dB distance from the
target's LTAS over 100 Hz-8 kHz and 100 Hz-16 kHz, before and after. EQ cannot change the noise floor, the room, the
mic's distance or the take itself; it only matches tone.
Writes results/<session>/match-eq/<source>__to__<target>.{json,npy} and a few processed held-out examples (WAV).
Needs numpy and scipy (python3-numpy, python3-scipy on Ubuntu).
"""
import argparse, json, math, wave
from pathlib import Path
import numpy as np
from scipy.signal import welch, firwin2, fftconvolve, resample_poly

ROOT = Path(__file__).resolve().parent.parent
FS = 48000


def load(path):
    with wave.open(str(path)) as w:
        ch, sw, sr, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        raw = w.readframes(n)
    dt = {2: np.int16, 4: np.int32}[sw]
    x = np.frombuffer(raw, dt).reshape(-1, ch).astype(np.float64).mean(1) / (2 ** (8 * sw - 1))
    return resample_poly(x, FS, sr) if sr != FS else x


def speech(x):
    f = int(FS * 0.02); n = len(x) // f
    fr = x[: n * f].reshape(n, f); rms = np.sqrt((fr ** 2).mean(1))
    return fr[rms >= np.percentile(rms, 60)].reshape(-1)


def ltas(xs):
    acc = None
    for x in xs:
        fq, p = welch(speech(x), FS, nperseg=4096)
        acc = p if acc is None else acc + p
    return fq, acc / len(xs)


def smooth_oct(fq, db, frac=6):
    out = np.empty_like(db)
    for i, f in enumerate(fq):
        lo, hi = f / 2 ** (1 / (2 * frac)), f * 2 ** (1 / (2 * frac))
        m = (fq >= lo) & (fq <= hi); out[i] = db[m].mean() if m.any() else db[i]
    return out


def dist(fq, a, b, lo, hi):
    m = (fq >= lo) & (fq <= hi)
    d = 10 * np.log10(a[m] / a[(fq >= 900) & (fq <= 1100)].mean()) - 10 * np.log10(b[m] / b[(fq >= 900) & (fq <= 1100)].mean())
    d = smooth_oct(fq[m], d, 3)
    return round(float(np.sqrt((d ** 2).mean())), 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True); ap.add_argument("--target", required=True)
    ap.add_argument("--session", default="2026-12-08"); ap.add_argument("--taps", type=int, default=4095)
    a = ap.parse_args()
    sess = ROOT/"recordings"/a.session; man = json.loads((sess/"manifest.json").read_text())
    ids = json.loads((ROOT/"sentences/v1.json").read_text())["subsets"]["core24"]["ids"]
    both = [s for s in ids if a.source in man["takes"].get(s, {}).get("mics", {}) and a.target in man["takes"][s]["mics"]]
    derive, test = both[0::2], both[1::2]
    get = lambda mic, sids: [load(sess/man["takes"][s]["mics"][mic]["file"]) for s in sids]
    src_d, tgt_d = get(a.source, derive), get(a.target, derive)
    fq, Ps = ltas(src_d); _, Pt = ltas(tgt_d)
    corr = smooth_oct(fq, 10 * np.log10(Pt / Ps))
    corr -= np.interp(1000, fq, corr)                       # tone only; level handled separately
    c = np.cumsum(Ps); edge = fq[np.searchsorted(c, 0.995 * c[-1])]
    corr = np.clip(corr, -12, 12)
    corr[fq > edge] = np.minimum(corr[fq > edge], 3.0)       # do not lift what the source never captured
    corr[fq < 60] = corr[np.searchsorted(fq, 60)]
    gains = 10 ** (corr / 20); gains[-1] = gains[-2]
    h = firwin2(a.taps, fq / (FS / 2), gains)
    apply = lambda x: fftconvolve(x, h, mode="same")
    src_t, tgt_t = get(a.source, test), get(a.target, test)
    out_t = [apply(x) for x in src_t]
    lv = lambda xs: np.median([np.sqrt((speech(x) ** 2).mean()) for x in xs])
    gain = lv(tgt_t) / lv(out_t); out_t = [x * gain for x in out_t]
    fq2, Pst = ltas(src_t); _, Ptt = ltas(tgt_t); _, Pot = ltas(out_t)
    res = {"source": a.source, "target": a.target, "session": a.session, "derived_on": derive, "tested_on": test,
           "taps": a.taps, "source_energy_edge_hz": int(edge), "level_gain_db": round(20 * math.log10(gain), 1),
           "distance_db": {"before": {"100-8k": dist(fq2, Pst, Ptt, 100, 8000), "100-16k": dist(fq2, Pst, Ptt, 100, 16000)},
                           "after": {"100-8k": dist(fq2, Pot, Ptt, 100, 8000), "100-16k": dist(fq2, Pot, Ptt, 100, 16000)}},
           "curve_db": {str(int(f)): round(float(v), 1) for f, v in zip(fq[::8], corr[::8])},
           "note": "Tone only: EQ cannot change the noise floor, room, distance or the take itself."}
    od = ROOT/"results"/a.session/"match-eq"; od.mkdir(parents=True, exist_ok=True)
    name = f"{a.source}__to__{a.target}"
    (od/f"{name}.json").write_text(json.dumps(res, indent=1) + "\n"); np.save(od/f"{name}.npy", h)
    ex = od/f"{name}-examples"; ex.mkdir(exist_ok=True)
    for s, x, y, t in list(zip(test, src_t, out_t, tgt_t))[:3]:
        for tag, sig in (("1-source", x), ("2-matched", y), ("3-target", t)):
            with wave.open(str(ex/f"{s}-{tag}.wav"), "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(FS)
                w.writeframes((np.clip(sig, -1, 1) * 32767).astype(np.int16).tobytes())
    print(json.dumps({k: res[k] for k in ("source", "target", "source_energy_edge_hz", "level_gain_db", "distance_db")}, indent=1))


if __name__ == "__main__":
    main()
