# /// script
# dependencies = ["jiwer"]
# ///
"""Score a profile run: WER per mic and model, 95% bootstrap interval over sentences, per sentence kind.

    uv run scripts/score_profile.py [--session 2026-12-08]

Reads results/<session>/{hyps.jsonl, metrics.json} and data/mics.json; writes results/<session>/scores.json
and scores.md. Normaliser: the asr-benchmarking plugin's (lowercase, punctuation out, hyphens and slashes to
spaces, digits not rewritten), applied to reference and hypothesis alike.
"""
import argparse, json, random, re, statistics, unicodedata
from pathlib import Path
import jiwer

ROOT = Path(__file__).resolve().parent.parent

def norm(s):
    s = re.sub(r"<\|[^|>]*\|>", " ", s or ""); s = re.sub(r"\[[^\]]*\]", " ", s)
    s = unicodedata.normalize("NFKC", s).lower().replace("’", "'").replace("‘", "'").replace("`", "'")
    s = re.sub(r"[-‐-―/_]", " ", s); s = re.sub(r"(?<![a-z0-9])'|'(?![a-z0-9])", " ", s)
    s = re.sub(r"[^\w\s']", " ", s); s = re.sub(r"\s+", " ", s).strip()
    # Equivalences (2026-12-08): number words and digits count alike (the speaker's convention writes digits,
    # so a model writing "10" for spoken "ten" is right), and "hard code" = "hardcode".
    s = " ".join(NUM.get(w, w) for w in s.split())
    return s.replace("hard code", "hardcode")

NUM = {w: str(i) for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}

def wer_of(pairs):
    o = jiwer.process_words([r for r, _ in pairs], [h for _, h in pairs])
    return (o.substitutions + o.deletions + o.insertions) / max(1, sum(len(r.split()) for r, _ in pairs))

def boot(pairs, n=2000, seed=7):
    rnd = random.Random(seed); xs = sorted(wer_of([rnd.choice(pairs) for _ in pairs]) for _ in range(n))
    return round(xs[int(0.025 * n)] * 100, 1), round(xs[int(0.975 * n)] * 100, 1)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--session", default="2026-12-08"); a = ap.parse_args()
    d = ROOT/"results"/a.session
    hyps = [json.loads(l) for l in open(d/"hyps.jsonl")]
    met = json.loads((d/"metrics.json").read_text()); cat = json.loads((ROOT/"data/mics.json").read_text())["mics"]
    # consensus: per model and sentence, the most common normalised hypothesis across benchmark mics.
    # "deviation" = word edit rate of a mic's hypothesis against it: how far the mic moves the output,
    # with errors every mic shares (model errors) cancelled out.
    from collections import Counter
    bench = {k for k, v in cat.items() if v.get("in_benchmark", True)}
    cnt = {}
    for h in hyps:
        if h["mic"] in bench: cnt.setdefault((h["model"], h["sentence_id"]), Counter())[norm(h["hyp"])] += 1
    cons = {k: c.most_common(1)[0][0] for k, c in cnt.items()}
    by_mic = {}
    for r in met["rows"]:
        if r["sentence_id"] != "room": by_mic.setdefault(r["mic"], []).append(r)
    out = {"session": a.session, "models": sorted({h["model"] for h in hyps}), "mics": {}}
    for mic in sorted({h["mic"] for h in hyps}):
        c = cat.get(mic, {}); rows = by_mic.get(mic, [])
        e = {"mic_model": c.get("mic"), "category": c.get("category"), "connection": c.get("connection"),
             "intended_use": c.get("intended_use"), "in_benchmark": c.get("in_benchmark", True), "rrp": c.get("rrp"),
             "speech_dbfs": round(statistics.median(r["speech_dbfs"] for r in rows), 1) if rows else None,
             "snr_db": round(statistics.median(r["snr_db"] for r in rows if r.get("snr_db") is not None), 1) if rows else None,
             "bandwidth_hz": int(statistics.median(r["bandwidth_hz"] for r in rows if r.get("bandwidth_hz"))) if rows else None,
             "room_floor_dbfs": met["room_floor_dbfs"].get(mic), "native_rate": rows[0]["rate"] if rows else None, "wer": {}}
        for model in out["models"]:
            hs = [h for h in hyps if h["mic"] == mic and h["model"] == model]
            pairs = [(norm(h["ref"]), norm(h["hyp"])) for h in hs]
            e["wer"][model] = {"n": len(pairs), "wer": round(wer_of(pairs) * 100, 1), "ci95": boot(pairs),
                               "deviation": round(wer_of([(cons[(model, h["sentence_id"])], norm(h["hyp"])) for h in hs]) * 100, 1)}
        out["mics"][mic] = e
    # per kind, all benchmark mics pooled, per model
    sents = {s["id"]: s["kind"] for s in json.loads((ROOT/"sentences/v1.json").read_text())["sentences"]}
    out["by_kind"] = {}
    for model in out["models"]:
        for kind in sorted(set(sents.values())):
            pairs = [(norm(h["ref"]), norm(h["hyp"])) for h in hyps if h["model"] == model and sents[h["sentence_id"]] == kind
                     and out["mics"][h["mic"]]["in_benchmark"]]
            if pairs: out["by_kind"].setdefault(model, {})[kind] = round(wer_of(pairs) * 100, 1)
    (d/"scores.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    m0, m1 = "Hebrish/Sabich-Rolling", "nvidia/parakeet-tdt-0.6b-v2"
    lines = ["| Mic | Category | Connection | Sabich-Rolling WER % (95% CI) | Sabich deviation % | Base v2 WER % | Base deviation % | Speech dBFS | SNR dB | 99.5% energy below Hz |", "|---|---|---|---|---|---|---|---|---|---|"]
    for mic, e in sorted(out["mics"].items(), key=lambda kv: (not kv[1]["in_benchmark"], kv[1]["wer"][m0]["deviation"], kv[1]["wer"][m0]["wer"])):
        w0, w1 = e["wer"][m0], e["wer"][m1]
        tag = "" if e["in_benchmark"] else " (extra)"
        lines.append(f"| {e['mic_model'] or mic}{tag} | {e['category']} | {e['connection']} | {w0['wer']} ({w0['ci95'][0]}-{w0['ci95'][1]}) | {w0['deviation']} | {w1['wer']} | {w1['deviation']} | {e['speech_dbfs']} | {e['snr_db']} | {e['bandwidth_hz']} |")
    lines += ["", "WER by sentence kind, benchmark mics pooled:", "", "| Kind | " + " | ".join(out["models"]) + " |", "|---|" + "---|" * len(out["models"])]
    for kind in sorted(out["by_kind"][m0]):
        lines.append(f"| {kind} | " + " | ".join(str(out["by_kind"][m].get(kind)) for m in out["models"]) + " |")
    (d/"scores.md").write_text("\n".join(lines) + "\n"); print("\n".join(lines))

if __name__ == "__main__":
    main()
