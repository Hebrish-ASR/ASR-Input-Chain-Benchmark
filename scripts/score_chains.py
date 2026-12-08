# /// script
# dependencies = ["jiwer"]
# ///
"""Score the input-chain run: WER per chain and model over the benchmark mics, paired against raw.

    uv run scripts/score_chains.py [--session 2026-12-08]

Reads results/<session>/chains/hyps.jsonl (modal_chains.py) and data/mics.json; writes chains/scores.json and
chains/scores.md. For each chain and model: pooled WER over every benchmark mic and sentence, the change against
c00-raw with a paired bootstrap 95% interval (the same mic+sentence pairs resampled together), how many mics it
helped or hurt, empty outputs; then per mic category, and each mic's best chain. Same normaliser as score_profile.py.
"""
import argparse, json, random
from pathlib import Path
import jiwer
from score_profile import norm

ROOT = Path(__file__).resolve().parent.parent


def errs(r, h):
    o = jiwer.process_words(r, h); return o.substitutions + o.deletions + o.insertions


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--session", default="2026-12-08"); a = ap.parse_args()
    d = ROOT/"results"/a.session/"chains"
    cat = json.loads((ROOT/"data/mics.json").read_text())["mics"]
    chains = json.loads((d/"chains.json").read_text())
    H = [json.loads(l) for l in open(d/"hyps.jsonl")]
    # per (model, chain, mic, sid): (edits, ref words)
    E = {}
    for h in H:
        if not cat.get(h["mic"], {}).get("in_benchmark", True): continue
        r, y = norm(h["ref"]), norm(h["hyp"])
        E[(h["model"], h["chain"], h["mic"], h["sentence_id"])] = (errs(r, y), len(r.split()), not y)
    models = sorted({k[0] for k in E}); keys = sorted({(k[2], k[3]) for k in E})
    rnd = random.Random(7)
    out = {"session": a.session, "chains": chains, "models": models, "by_chain": {}, "by_category": {}, "best_chain_per_mic": {}}
    def wer(model, chain, ks):
        e = sum(E[(model, chain, *k)][0] for k in ks if (model, chain, *k) in E); n = sum(E[(model, chain, *k)][1] for k in ks if (model, chain, *k) in E)
        return 100 * e / max(n, 1)
    for model in models:
        base = wer(model, "c00-raw", keys)
        for chain in chains:
            ks = [k for k in keys if (model, chain, *k) in E and (model, "c00-raw", *k) in E]
            w = wer(model, chain, ks)
            diffs = []
            for _ in range(1000):
                s = [rnd.choice(ks) for _ in ks]
                diffs.append(wer(model, chain, s) - wer(model, "c00-raw", s))
            diffs.sort()
            mics = sorted({k[0] for k in ks}); helped = hurt = 0
            for m in mics:
                mk = [k for k in ks if k[0] == m]; dlt = wer(model, chain, mk) - wer(model, "c00-raw", mk)
                helped += dlt < -0.5; hurt += dlt > 0.5
            out["by_chain"].setdefault(model, {})[chain] = {
                "wer": round(w, 2), "delta_vs_raw": round(w - base, 2), "ci95": [round(diffs[25], 2), round(diffs[975], 2)],
                "mics_helped": int(helped), "mics_hurt": int(hurt), "empty": sum(E[(model, chain, *k)][2] for k in ks), "n": len(ks)}
        for c in sorted({v["category"] for k, v in cat.items() if v.get("in_benchmark", True)}):
            ks = [k for k in keys if cat.get(k[0], {}).get("category") == c]
            if ks: out["by_category"].setdefault(model, {})[c] = {ch: round(wer(model, ch, ks), 2) for ch in chains}
        for m in sorted({k[0] for k in keys}):
            mk = [k for k in keys if k[0] == m]; scores = {ch: wer(model, ch, mk) for ch in chains}
            best = min(scores, key=lambda ch: (round(scores[ch], 2), ch != "c00-raw"))
            out["best_chain_per_mic"].setdefault(model, {})[m] = {"best": best, "wer": round(scores[best], 2), "raw": round(scores["c00-raw"], 2)}
    (d/"scores.json").write_text(json.dumps(out, indent=1) + "\n")
    L = []
    for model in models:
        L += [f"### {model}", "", "| Chain | WER % | vs raw (95% CI) | Mics helped / hurt | Empty |", "|---|---|---|---|---|"]
        for ch, v in out["by_chain"][model].items():
            L.append(f"| {ch}: {chains[ch]} | {v['wer']} | {v['delta_vs_raw']:+} ({v['ci95'][0]:+} to {v['ci95'][1]:+}) | {v['mics_helped']} / {v['mics_hurt']} | {v['empty']} |")
        L.append("")
    (d/"scores.md").write_text("\n".join(L) + "\n"); print("\n".join(L))


if __name__ == "__main__":
    main()
