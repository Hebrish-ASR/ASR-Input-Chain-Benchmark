"""Microphone profile run on Modal: build the typed takes dataset, measure every take, decode with ASR.

    MODAL_PROFILE=danielrosehill with-secrets modal run scripts/modal_profile.py [--session 2026-12-08] [--no-decode] [--no-push]

Nothing heavy runs on the laptop. The CPU stage downloads the raw takes from the raw store
(danielrosehill/ASR-Input-Chain-Benchmark: desktop/<session>/ WAVs + manifest, phone takes as
data/validation-*.parquet), and for every take:
  - writes a listening copy: FLAC, original channels and rate, 24-bit (raw captures are 32-bit
    containers of 16/24-bit devices, so nothing audible is lost);
  - measures it (see METRICS below) and the per-mic long-term average spectrum ("EQ curve");
  - writes a 16 kHz mono copy for ASR (channel mean, as ASR Mic folds; scipy polyphase resample).
It pushes the takes dataset (one row per take, typed from data/mics.json) and listen/ files to
--out-repo. The GPU stage (L40S) decodes the 16 kHz copies with Hebrish/Sabich-Rolling and
nvidia/parakeet-tdt-0.6b-v2 (pins from the asr-benchmarking plugin's modal_nemo.py; do not unpin).
Local output: results/<session>/{metrics.json, hyps.jsonl}; score with scripts/score_profile.py.
"""
import io, json, math, pathlib, time
import modal

ROOT = pathlib.Path(__file__).resolve().parent.parent
GPU_USD_PER_HOUR = 1.95
PINS = ["torch==2.11.0", "numba==0.65.0", "numba-cuda[cu12]==0.30.0"]
cpu_image = (modal.Image.debian_slim(python_version="3.11")
             .pip_install("numpy", "scipy", "soundfile", "pyarrow", "huggingface_hub>=0.26"))
gpu_image = (
    modal.Image.from_registry("nvidia/cuda:12.8.1-devel-ubuntu22.04", add_python="3.11")
    .env({"CUDA_HOME": "/usr/local/cuda"})
    .apt_install("ffmpeg", "libsndfile1", "git", "build-essential")
    .pip_install("Cython", "packaging")
    .pip_install(*PINS, index_url="https://download.pytorch.org/whl/cu128", extra_index_url="https://pypi.org/simple")
    .pip_install("nemo_toolkit[asr,cu12]==2.7.3", *PINS, "soundfile", "huggingface_hub")
)
app = modal.App("mic-profiler")
vol = modal.Volume.from_name("mic-profiler", create_if_missing=True)

# 1/3-octave band centres for the EQ curve (Hz)
BANDS = [50, 63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600, 2000, 2500,
         3150, 4000, 5000, 6300, 8000, 10000, 12500, 16000, 20000]
METRICS = {
    "peak_dbfs": "highest sample on any channel, dBFS",
    "clipped_pct": "share of samples at or above 0.999 full scale, %",
    "speech_dbfs": "RMS of the loudest 10% of 20 ms frames (the 90th percentile), dBFS, mono fold",
    "floor_dbfs": "RMS of the quietest 10% of 20 ms frames in this take (pauses), dBFS; -120 = digital silence",
    "room_floor_dbfs": "per mic: RMS of its 5 s room tone, dBFS (none for the phone)",
    "snr_db": "per take: speech_dbfs minus the mic's room_floor_dbfs (floor_dbfs where there is no room tone)",
    "bandwidth_hz": "frequency below which 99.5% of the speech energy lies (speech frames only)",
    "eq_db": "per mic: long-term average spectrum of all its speech, 1/3-octave bands, 0 dB at 1 kHz",
}


def _db(v, floor=-120.0):
    return round(max(floor, 20 * math.log10(v)) if v > 0 else floor, 1)


@app.function(image=cpu_image, cpu=8, memory=16384, timeout=3600, volumes={"/vol": vol},
              secrets=[modal.Secret.from_local_environ(["HF_TOKEN"])])
def prepare(raw_repo: str, out_repo: str, session: str, sentences: dict, catalogue: dict, push: bool) -> dict:
    import os, numpy as np, soundfile as sf, pyarrow as pa, pyarrow.parquet as pq
    from scipy.signal import resample_poly, welch
    from huggingface_hub import HfApi, snapshot_download
    tok = os.environ["HF_TOKEN"]
    src = pathlib.Path(snapshot_download(raw_repo, repo_type="dataset", token=tok, local_dir="/tmp/raw",
                                         allow_patterns=[f"desktop/{session}/**", "data/validation-*.parquet"]))
    man = json.loads((src/f"desktop/{session}/manifest.json").read_text())
    work = pathlib.Path(f"/vol/{session}"); (work/"asr16k").mkdir(parents=True, exist_ok=True)
    stage = pathlib.Path("/tmp/out"); (stage/"listen").mkdir(parents=True, exist_ok=True); (stage/"data").mkdir(exist_ok=True)

    takes = []  # (mic, sid, float32 array [n, ch], rate, extra)
    for sid, t in man["takes"].items():
        if sid != "room" and sid not in sentences:
            continue  # takes of sentences outside the set (e.g. the first internal pass read a few from core15)
        for mic, r in t["mics"].items():
            x, sr = sf.read(src/f"desktop/{session}"/r["file"], dtype="float32", always_2d=True)
            takes.append((mic, sid, x, sr, {"recorded": r.get("recorded"), "gain_db": r.get("gain_db")}))
    for f in sorted((src/"data").glob("validation-*.parquet")):
        for rec in pq.read_table(f).to_pylist():
            if rec.get("set_version") != "cb1.1" or rec["script_id"] not in sentences:
                continue
            x, sr = sf.read(io.BytesIO(rec["audio"]["bytes"]), dtype="float32", always_2d=True)
            takes.append(("phone", rec["script_id"], x, sr, {"recorded": rec.get("created_at"), "gain_db": None}))

    def frames_rms(m, sr):
        f = int(sr * 0.02); n = len(m) // f
        return np.sqrt((m[: n * f].reshape(n, f) ** 2).mean(1)) if n else np.zeros(1)

    edges = [(c / 2 ** (1 / 6), c * 2 ** (1 / 6)) for c in BANDS]
    per_mic_psd, rows, room = {}, [], {}
    for mic, sid, x, sr, extra in takes:
        mono = x.mean(1)
        fr = frames_rms(mono, sr)
        if sid == "room":
            room[mic] = _db(float(np.sqrt((mono ** 2).mean())))
        listen = stage/"listen"/mic/f"{sid}.flac"; listen.parent.mkdir(parents=True, exist_ok=True)
        sf.write(listen, x, sr, format="FLAC", subtype="PCM_24")
        rec = {"mic": mic, "sentence_id": sid, "rate": sr, "channels": x.shape[1], "seconds": round(len(x) / sr, 2),
               "peak_dbfs": _db(float(np.abs(x).max())), "clipped_pct": round(float((np.abs(x) >= 0.999).mean() * 100), 3),
               "speech_dbfs": _db(float(np.percentile(fr, 90))), "floor_dbfs": _db(float(np.percentile(fr, 10))), **extra}
        if sid != "room":
            thr = np.percentile(fr, 60)  # speech frames: the louder 40%
            f = int(sr * 0.02); keep = np.repeat(fr >= thr, f)[: len(mono)]
            sp = mono[: len(keep)][keep]
            if len(sp) > 4096:
                fq, p = welch(sp, sr, nperseg=4096)
                c = np.cumsum(p); rec["bandwidth_hz"] = int(fq[np.searchsorted(c, 0.995 * c[-1])])
                acc = per_mic_psd.setdefault(mic, {"fq": fq, "p": np.zeros_like(p), "n": 0})
                if len(acc["p"]) == len(p): acc["p"] += p; acc["n"] += 1
            y = resample_poly(mono, 16000, sr) if sr != 16000 else mono
            sf.write(work/"asr16k"/f"{mic}__{sid}.wav", np.clip(y, -1, 1), 16000, subtype="PCM_16")
        rows.append(rec)
    vol.commit()

    eq = {}
    for mic, a in per_mic_psd.items():
        p = a["p"] / max(a["n"], 1); fq = a["fq"]
        b = [float(p[(fq >= lo) & (fq < hi)].mean()) if ((fq >= lo) & (fq < hi)).any() else 0.0 for lo, hi in edges]
        ref = b[BANDS.index(1000)] or 1e-12
        eq[mic] = [round(10 * math.log10(v / ref), 1) if v > 0 else None for v in b]
    for r in rows:
        fl = room.get(r["mic"])
        r["room_floor_dbfs"] = fl
        r["snr_db"] = round(r["speech_dbfs"] - (fl if fl is not None else r["floor_dbfs"]), 1) if r["sentence_id"] != "room" else None

    if push:
        schema_feats = {"audio": {"_type": "Audio"}}
        cols = {k: [] for k in ["id", "mic", "mic_model", "category", "connection", "intended_use", "pickup", "sentence_id",
                                "kind", "text", "seconds", "rate", "channels", "peak_dbfs", "clipped_pct", "speech_dbfs",
                                "floor_dbfs", "room_floor_dbfs", "snr_db", "bandwidth_hz", "in_benchmark", "recorded"]}
        audio = []
        for r in sorted(rows, key=lambda r: (r["mic"], r["sentence_id"])):
            c = catalogue.get(r["mic"], {}); s = sentences.get(r["sentence_id"], {})
            vals = {"id": f"{r['mic']}__{r['sentence_id']}", "mic": r["mic"], "mic_model": c.get("mic"), "category": c.get("category"),
                    "connection": c.get("connection"), "intended_use": c.get("intended_use"), "pickup": c.get("pickup"),
                    "sentence_id": r["sentence_id"], "kind": s.get("kind", "room tone" if r["sentence_id"] == "room" else None),
                    "text": s.get("text", ""), "in_benchmark": bool(c.get("in_benchmark", True)), **{k: r.get(k) for k in
                    ["seconds", "rate", "channels", "peak_dbfs", "clipped_pct", "speech_dbfs", "floor_dbfs", "room_floor_dbfs",
                     "snr_db", "bandwidth_hz", "recorded"]}}
            for k in cols: cols[k].append(vals[k])
            p = stage/"listen"/r["mic"]/f"{r['sentence_id']}.flac"
            audio.append({"bytes": p.read_bytes(), "path": f"{r['mic']}__{r['sentence_id']}.flac"})
        tbl = pa.table({"audio": audio, **cols})
        meta = {"info": {"features": {"audio": {"_type": "Audio"}}}}
        tbl = tbl.replace_schema_metadata({b"huggingface": json.dumps(meta).encode()})
        # shards of ~100 rows keep each parquet file small enough for the viewer
        for i in range(0, tbl.num_rows, 100):
            pq.write_table(tbl.slice(i, 100), stage/"data"/f"takes-{session}-{i // 100:03d}.parquet")
        (stage/"profile").mkdir(exist_ok=True)
        (stage/"profile"/f"{session}.json").write_text(json.dumps({"session": session, "bands_hz": BANDS, "metrics": METRICS,
            "eq_db": eq, "room_floor_dbfs": room, "takes": rows, "mics": catalogue}, ensure_ascii=False))
        api = HfApi(token=tok)
        api.create_repo(out_repo, repo_type="dataset", exist_ok=True, private=False)
        api.upload_folder(repo_id=out_repo, repo_type="dataset", folder_path=str(stage),
                          delete_patterns=[f"data/takes-{session}-*.parquet", "listen/**"],
                          commit_message=f"Session {session}: {len(rows)} takes, {len(eq)} mics (listening copies, metrics, EQ curves)")
    return {"rows": rows, "eq_db": eq, "room_floor_dbfs": room, "bands_hz": BANDS, "metrics": METRICS,
            "asr_ids": sorted(f"{r['mic']}__{r['sentence_id']}" for r in rows if r["sentence_id"] != "room")}


@app.function(image=gpu_image, gpu="L40S", timeout=3600, volumes={"/vol": vol},
              secrets=[modal.Secret.from_local_environ(["HF_TOKEN"])])
def decode(session: str, ids: list, models: dict) -> dict:
    import os
    from huggingface_hub import HfApi, hf_hub_download
    from nemo.collections.asr.models import ASRModel
    tok = os.environ["HF_TOKEN"]
    paths = [f"/vol/{session}/asr16k/{i}.wav" for i in ids]
    out = {}
    for mid, spec in models.items():
        sha = HfApi().model_info(spec["repo"], token=tok).sha
        t0 = time.time()
        m = (ASRModel.restore_from(hf_hub_download(spec["repo"], spec["nemo_file"], revision=sha, token=tok))
             if spec["nemo_file"] else ASRModel.from_pretrained(spec["repo"]))
        m.eval(); t1 = time.time()
        hyps = [h.text if hasattr(h, "text") else str(h) for h in m.transcribe(paths, batch_size=16)]
        out[mid] = {"hyps": dict(zip(ids, hyps)), "load_s": round(t1 - t0, 1), "infer_s": round(time.time() - t1, 1), "revision": sha}
        del m
    pathlib.Path(f"/vol/{session}/decode.json").write_text(json.dumps(out)); vol.commit()  # survives a local crash
    return out


@app.local_entrypoint()
def main(session: str = "2026-12-08", raw_repo: str = "danielrosehill/ASR-Input-Chain-Benchmark",
         out_repo: str = "danielrosehill/Microphone-Profiler-Takes", no_decode: bool = False, no_push: bool = False):
    src = json.loads((ROOT/"sentences/v1.json").read_text())
    ids = set(src["subsets"]["core24"]["ids"])
    sentences = {s["id"]: {"text": s["text"], "kind": s["kind"]} for s in src["sentences"] if s["id"] in ids}
    catalogue = json.loads((ROOT/"data/mics.json").read_text())["mics"]
    out = ROOT/"results"/session; out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    prep = prepare.remote(raw_repo, out_repo, session, sentences, catalogue, not no_push)
    (out/"metrics.json").write_text(json.dumps({k: v for k, v in prep.items() if k != "asr_ids"}, indent=1, ensure_ascii=False))
    print(f"prepare: {len(prep['rows'])} takes, {len(prep['eq_db'])} mics, {time.time() - t0:.0f}s")
    if no_decode:
        return
    models = {"Hebrish/Sabich-Rolling": {"repo": "Hebrish/Sabich-Rolling", "nemo_file": "Sabich-Rolling.nemo"},
              "nvidia/parakeet-tdt-0.6b-v2": {"repo": "nvidia/parakeet-tdt-0.6b-v2", "nemo_file": None}}
    res = decode.remote(session, prep["asr_ids"], models)
    with open(out/"hyps.jsonl", "w") as f:
        for mid, r in res.items():
            gpu_s = r["load_s"] + r["infer_s"]
            print(f"{mid}@{r['revision'][:10]}: {len(r['hyps'])} clips, load {r['load_s']}s, infer {r['infer_s']}s, ~${gpu_s / 3600 * GPU_USD_PER_HOUR:.3f}")
            for cid, h in r["hyps"].items():
                mic, sid = cid.split("__")
                if sid not in sentences:
                    continue
                f.write(json.dumps({"id": cid, "mic": mic, "sentence_id": sid, "model": mid, "revision": r["revision"],
                                    "ref": sentences[sid]["text"], "hyp": h}, ensure_ascii=False) + "\n")
    print(f"wall {time.time() - t0:.0f}s")
