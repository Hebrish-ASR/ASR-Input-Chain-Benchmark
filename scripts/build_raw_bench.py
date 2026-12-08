# /// script
# dependencies = ["huggingface_hub>=0.26", "pyarrow", "soundfile", "numpy"]
# ///
"""Build a decode bench from the raw takes: every mic of a desktop session plus the phone takes.

    uv run scripts/build_raw_bench.py --session 2026-12-08 --name raw-2026-12-08 [--rate 16000]

Writes bench/<name>/audio/<mic>__<sid>.wav (mono fold = channel mean, as ASR Mic does, resampled
by ffmpeg to --rate, 16-bit PCM) and bench/<name>/data/bench.jsonl (id, mic, sid, kind, text,
split "test") in the format of the asr-benchmarking plugin's modal_nemo.py. Room tone is skipped.
Phone takes come from the dataset's data/validation-*.parquet (mic "phone"). bench/ is not in Git.
"""
import argparse, io, json, subprocess
from pathlib import Path
import numpy as np, pyarrow.parquet as pq, soundfile as sf
from huggingface_hub import HfApi, hf_hub_download

ROOT = Path(__file__).resolve().parent.parent

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", default="2026-12-08"); ap.add_argument("--name", required=True)
    ap.add_argument("--rate", type=int, default=16000); ap.add_argument("--subset", default="core24")
    ap.add_argument("--repo", default="danielrosehill/ASR-Input-Chain-Benchmark"); ap.add_argument("--no-phone", action="store_true")
    a = ap.parse_args()
    src = json.loads((ROOT/"sentences/v1.json").read_text()); by = {s["id"]: s for s in src["sentences"]}
    ids = set(src["subsets"][a.subset]["ids"])
    out = ROOT/"bench"/a.name; (out/"audio").mkdir(parents=True, exist_ok=True); (out/"data").mkdir(exist_ok=True)
    rows = []
    def add(mic, sid, wav_in=None, pcm=None, sr=None):
        cid = f"{mic}__{sid}"; dst = out/"audio"/f"{cid}.wav"
        if pcm is not None:
            tmp = out/"audio"/f"{cid}.src.wav"; sf.write(tmp, pcm, sr, subtype="FLOAT"); wav_in = tmp
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(wav_in), "-ac", "1", "-ar", str(a.rate),
                        "-c:a", "pcm_s16le", str(dst)], check=True)
        if pcm is not None: wav_in.unlink()
        rows.append({"id": cid, "mic": mic, "sid": sid, "kind": by[sid]["kind"], "text": by[sid]["text"], "split": "test"})
    sess = ROOT/"recordings"/a.session; man = json.loads((sess/"manifest.json").read_text())
    for sid, t in sorted(man["takes"].items()):
        if sid not in ids: continue
        for mic, r in sorted(t["mics"].items()):
            add(mic, sid, wav_in=sess/r["file"])
    if not a.no_phone:
        api = HfApi()
        for f in api.list_repo_files(a.repo, repo_type="dataset"):
            if not (f.startswith("data/validation-") and f.endswith(".parquet")): continue
            for rec in pq.read_table(hf_hub_download(a.repo, f, repo_type="dataset")).to_pylist():
                if rec.get("script_id") not in ids: continue
                audio = rec.get("audio"); b = audio["bytes"] if isinstance(audio, dict) else audio
                pcm, sr = sf.read(io.BytesIO(b), dtype="float32")
                add("phone", rec["script_id"], pcm=pcm, sr=sr)
    with open(out/"data/bench.jsonl", "w") as f:
        for r in rows: f.write(json.dumps(r, ensure_ascii=False) + "\n")
    mics = sorted({r["mic"] for r in rows})
    print(json.dumps({"bench": str(out), "clips": len(rows), "mics": {m: sum(r["mic"] == m for r in rows) for m in mics}}))

if __name__ == "__main__":
    main()
