# /// script
# dependencies = ["huggingface_hub>=0.26"]
# ///
"""Publish recorder sessions to the benchmark dataset on Hugging Face, as they grow.

    with-secrets uv run scripts/sync_hf.py [--session 2026-12-08] [--repo danielrosehill/ASR-Input-Chain-Benchmark]

Uploads recordings/<session>/ to desktop/<session>/ in the dataset: the raw WAV takes as recorded
(native channels, 48 kHz, 32-bit PCM) and a public copy of manifest.json with device identifiers
removed (PipeWire node names and mic keys carry serial numbers and the computer model). Only new or
changed files are sent (huggingface_hub upload_folder compares hashes), so rerun it after every mic.
Phone takes reach the same dataset through the Hebrish capture app (data/validation-*.parquet).
Needs HF_TOKEN with write access to the repo.
"""
import argparse, json, os, shutil, tempfile
from pathlib import Path
from huggingface_hub import HfApi

ROOT = Path(__file__).resolve().parent.parent
PRIVATE = {"node", "mic_key", "asr_mic_fed_by", "port"}


def scrub(x):
    if isinstance(x, dict):
        return {k: scrub(v) for k, v in x.items() if k not in PRIVATE}
    if isinstance(x, list):
        return [scrub(v) for v in x]
    return x


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", default=None, help="session folder under --recordings (default: every session)")
    ap.add_argument("--recordings", default=str(ROOT / "recordings"))
    ap.add_argument("--repo", default="danielrosehill/ASR-Input-Chain-Benchmark")
    a = ap.parse_args()
    base = Path(a.recordings).expanduser()
    sessions = [base / a.session] if a.session else sorted(p for p in base.iterdir() if p.is_dir() and not p.name.startswith("_"))
    api = HfApi(token=os.environ["HF_TOKEN"])
    for s in sessions:
        man = json.loads((s / "manifest.json").read_text())
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp) / s.name
            shutil.copytree(s, stage, ignore=shutil.ignore_patterns("*.part", "manifest.json"))
            (stage / "manifest.json").write_text(json.dumps(scrub(man), indent=1, ensure_ascii=False) + "\n")
            n = sum(1 for _ in stage.rglob("*.wav"))
            info = api.upload_folder(repo_id=a.repo, repo_type="dataset", folder_path=str(stage),
                                     path_in_repo=f"desktop/{s.name}",
                                     commit_message=f"Desktop session {s.name}: {n} raw takes, {len(man['mics'])} mics")
            print(json.dumps({"session": s.name, "takes": n, "mics": list(man["mics"]), "commit": getattr(info, "oid", None)}))


if __name__ == "__main__":
    main()
