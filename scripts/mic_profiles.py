"""Per-mic sound profiles graded against a reference mic (default: the AT2020, closest to the speaker's real voice).

    python3 scripts/mic_profiles.py [--session 2026-12-08] [--ref at2020]

Reads results/<session>/metrics.json (from modal_profile.py) and writes results/<session>/profiles.json:
for every mic, its EQ delta against the reference (its long-term average speech spectrum minus the reference's,
per 1/3-octave band; the voice is the same, so the difference approximates the mic's colouring relative to the
reference, which is itself not perfectly flat), band summaries, where its top end falls 10 dB under the reference,
a closeness score (RMS dB difference over 100 Hz-8 kHz, the band 16 kHz ASR sees), noise floor and SNR deltas,
and a one-line description generated from those numbers. Standard library only.
"""
import argparse, json, math, statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SUMMARY = {"low": (100, 250), "low_mid": (315, 800), "presence": (2000, 5000), "air": (6300, 12500)}


def describe(p):
    words = []
    low, pres, air = p["delta_db"]["low"], p["delta_db"]["presence"], p["delta_db"]["air"]
    if low is not None:
        if low >= 3: words.append("bass-heavy")
        elif low <= -3: words.append("bass-light")
    if pres is not None:
        if pres >= 3: words.append("forward presence")
        elif pres <= -3: words.append("recessed presence")
    if p["top_end_hz"] and p["top_end_hz"] < 7000:
        words.append(f"rolled off above {p['top_end_hz'] / 1000:.1f} kHz")
    elif air is not None and air <= -6:
        words.append("dull top end")
    elif air is not None and air >= 3:
        words.append("bright top end")
    fl = p["room_floor_dbfs"]
    if fl is not None:
        words.append("gated to digital silence" if fl <= -100 else "very quiet floor" if fl <= -65 else "quiet floor" if fl <= -50
                     else "noticeable hiss/room" if fl <= -40 else "noisy floor")
    c = p["closeness_db"]
    tone = ("very close to the reference" if c <= 2 else "close to the reference" if c <= 4 else "coloured" if c <= 7 else "strongly coloured")
    return f"{tone}; " + (", ".join(words) if words else "neutral")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--session", default="2026-12-08"); ap.add_argument("--ref", default="at2020")
    a = ap.parse_args()
    d = ROOT/"results"/a.session
    met = json.loads((d/"metrics.json").read_text())
    bands, eq, room = met["bands_hz"], met["eq_db"], met["room_floor_dbfs"]
    rows = {}
    for r in met["rows"]:
        if r["sentence_id"] != "room": rows.setdefault(r["mic"], []).append(r)
    ref = eq[a.ref]
    med = lambda xs: round(statistics.median(xs), 1) if xs else None
    ref_snr = med([r["snr_db"] for r in rows[a.ref] if r.get("snr_db") is not None])
    out = {"session": a.session, "reference": a.ref, "bands_hz": bands, "mics": {}}
    for mic, curve in eq.items():
        delta = [None if (v is None or r0 is None) else round(v - r0, 1) for v, r0 in zip(curve, ref)]
        def band_mean(lo, hi):
            xs = [x for f, x in zip(bands, delta) if lo <= f <= hi and x is not None]
            return round(sum(xs) / len(xs), 1) if xs else None
        inband = [x for f, x in zip(bands, delta) if 100 <= f <= 8000 and x is not None]
        top = next((f for f, x in zip(bands, delta) if f >= 2000 and x is not None and x <= -10), None)
        snr = med([r["snr_db"] for r in rows.get(mic, []) if r.get("snr_db") is not None])
        p = {"eq_delta_db": delta, "delta_db": {k: band_mean(*v) for k, v in SUMMARY.items()},
             "closeness_db": round(math.sqrt(sum(x * x for x in inband) / len(inband)), 1) if inband else None,
             "top_end_hz": top, "room_floor_dbfs": room.get(mic),
             "floor_delta_db": None if room.get(mic) is None or room.get(a.ref) is None else round(room[mic] - room[a.ref], 1),
             "snr_db": snr, "snr_delta_db": None if snr is None or ref_snr is None else round(snr - ref_snr, 1)}
        p["description"] = "the reference" if mic == a.ref else describe(p)
        out["mics"][mic] = p
    (d/"profiles.json").write_text(json.dumps(out, indent=1) + "\n")
    for mic, p in sorted(out["mics"].items(), key=lambda kv: kv[1]["closeness_db"] or 0):
        print(f"{mic:22} {p['closeness_db']:5} dB  low {p['delta_db']['low']:>5} pres {p['delta_db']['presence']:>5} air {p['delta_db']['air']!s:>5}  "
              f"floor {p['room_floor_dbfs']!s:>6} snr {p['snr_db']!s:>5}  {p['description']}")


if __name__ == "__main__":
    main()
