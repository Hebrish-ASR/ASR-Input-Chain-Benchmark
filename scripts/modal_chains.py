"""Input-chain benchmark on Modal: render every processing chain over the same raw takes, decode, save hypotheses.

    MODAL_PROFILE=danielrosehill with-secrets modal run scripts/modal_chains.py [--session 2026-12-08] [--mics at2020,internal] [--limit 3] [--no-decode]

Reads the raw takes from the raw store (danielrosehill/ASR-Input-Chain-Benchmark, desktop/<session>/ and the phone
parquet), one container per microphone. Each take is folded to mono (channel mean), brought to 48 kHz (PipeWire runs
ASR Mic at 48 kHz, so 16 kHz devices are upsampled there too), run through each chain, then resampled to 16 kHz mono
16-bit for the models. Chains reimplement ASR Mic Tuner's effects with the same algorithms and default settings
(asrmictuner/engine.py, v3.7), not PipeWire itself:
  biquads: RBJ cookbook, as PipeWire's builtin bq_* filters; "steep" high-pass = two cascaded 2nd-order sections
  limiter: peak, 5 ms look-ahead, ceiling -3 dBFS, release 100 ms (swh fast_lookahead_limiter defaults)
  auto gain: EBU R128 integrated loudness to -20 LUFS, bounded +/-12 dB. ASR Mic measures over the last 30 s; a
             take is ~4 s, so here it is one static gain per take (the steady state of a long dictation)
  compressor: threshold -20 dB, 3:1, attack 10 ms, release 150 ms, no makeup (swh sc4 defaults in the Tuner)
  RNNoise: pyrnnoise (xiph rnnoise, 48 kHz, 10 ms frames), no VAD gate
  DeepFilterNet: DeepFilterNet3, attenuation limit 30 dB (the Tuner's default cap)
  WPE: nara_wpe offline single-channel WPE (taps 10, delay 3, 3 iterations) at 16 kHz; the plan's "assumed online
       variant" is not built into ASR Mic yet, so this tests whether it is worth building
Output: results/<session>/chains/hyps.jsonl (+ render log). Score with scripts/score_chains.py.
"""
import io, json, math, pathlib, time
import modal

ROOT = pathlib.Path(__file__).resolve().parent.parent
GPU_USD_PER_HOUR = 1.95
PINS = ["torch==2.11.0", "numba==0.65.0", "numba-cuda[cu12]==0.30.0"]
render_image = (modal.Image.debian_slim(python_version="3.10")
                .apt_install("libsndfile1", "git")
                .pip_install("torch==2.0.1", "torchaudio==2.0.2", index_url="https://download.pytorch.org/whl/cpu")
                .pip_install("numpy<2", "scipy", "soundfile", "pyarrow", "huggingface_hub>=0.26", "numba", "pyloudnorm",
                             "nara_wpe", "pyrnnoise", "deepfilternet==0.5.6"))
gpu_image = (
    modal.Image.from_registry("nvidia/cuda:12.8.1-devel-ubuntu22.04", add_python="3.11")
    .env({"CUDA_HOME": "/usr/local/cuda"})
    .apt_install("ffmpeg", "libsndfile1", "git", "build-essential")
    .pip_install("Cython", "packaging")
    .pip_install(*PINS, index_url="https://download.pytorch.org/whl/cu128", extra_index_url="https://pypi.org/simple")
    .pip_install("nemo_toolkit[asr,cu12]==2.7.3", *PINS, "soundfile", "huggingface_hub")
)
app = modal.App("mic-profiler-chains")
vol = modal.Volume.from_name("mic-profiler", create_if_missing=True)

CHAINS = {
    "c00-raw": "raw (mono fold only)",
    "c01-hp": "high-pass 80 Hz, 24 dB/oct",
    "c02-hp-lim": "high-pass + limiter -3 dB",
    "c03-hp-agc-lim": "high-pass + auto gain -20 LUFS + limiter (ASR Mic 'Dictation clean')",
    "c04-hp-agc-comp-lim": "c03 + compressor 3:1 before the limiter",
    "c05-hp-shelf-lim": "high-pass + low-shelf -4 dB at 200 Hz (proximity) + limiter",
    "c06-hp-presence-lim": "high-pass + presence +3 dB at 3 kHz + limiter",
    "c07-wpe-hp-lim": "WPE dereverberation + high-pass + limiter",
    "c08-hp-rnnoise-lim": "high-pass + RNNoise + limiter",
    "c09-hp-dfn-lim": "high-pass + DeepFilterNet (30 dB cap) + limiter",
    "c10-narrowband-8k": "raw through 8 kHz (telephone band) and back",
}


@app.function(image=render_image, cpu=4, memory=8192, timeout=3600, volumes={"/vol": vol},
              secrets=[modal.Secret.from_local_environ(["HF_TOKEN"])])
def render(mic: str, raw_repo: str, session: str, sids: list, limit: int = 0) -> dict:
    import os, numpy as np, soundfile as sf, pyarrow.parquet as pq, pyloudnorm, numba
    from scipy.signal import lfilter, resample_poly
    from huggingface_hub import snapshot_download
    tok = os.environ["HF_TOKEN"]
    pats = ["data/validation-*.parquet"] if mic == "phone" else [f"desktop/{session}/manifest.json", f"desktop/{session}/{mic}/*"]
    src = pathlib.Path(snapshot_download(raw_repo, repo_type="dataset", token=tok, local_dir="/tmp/raw", allow_patterns=pats))
    takes = []
    if mic == "phone":
        for f in sorted((src/"data").glob("validation-*.parquet")):
            for rec in pq.read_table(f).to_pylist():
                if rec.get("set_version") == "cb1.1" and rec["script_id"] in sids:
                    x, sr = sf.read(io.BytesIO(rec["audio"]["bytes"]), dtype="float32", always_2d=True); takes.append((rec["script_id"], x, sr))
    else:
        man = json.loads((src/f"desktop/{session}/manifest.json").read_text())
        for sid, t in man["takes"].items():
            if sid in sids and mic in t["mics"]:
                x, sr = sf.read(src/f"desktop/{session}"/t["mics"][mic]["file"], dtype="float32", always_2d=True); takes.append((sid, x, sr))
    takes.sort(key=lambda t: t[0])
    if limit: takes = takes[:limit]

    FS = 48000
    def rbj(kind, f0, q=0.7071, gain_db=0.0, fs=FS):
        A = 10 ** (gain_db / 40); w = 2 * math.pi * f0 / fs; c, s = math.cos(w), math.sin(w); al = s / (2 * q)
        if kind == "hp":   b = [(1 + c) / 2, -(1 + c), (1 + c) / 2]; a = [1 + al, -2 * c, 1 - al]
        elif kind == "peak": b = [1 + al * A, -2 * c, 1 - al * A]; a = [1 + al / A, -2 * c, 1 - al / A]
        elif kind == "lowshelf":
            sq = 2 * math.sqrt(A) * al
            b = [A * ((A + 1) - (A - 1) * c + sq), 2 * A * ((A - 1) - (A + 1) * c), A * ((A + 1) - (A - 1) * c - sq)]
            a = [(A + 1) + (A - 1) * c + sq, -2 * ((A - 1) + (A + 1) * c), (A + 1) + (A - 1) * c - sq]
        return np.array(b) / a[0], np.array(a) / a[0]
    def hp(x):
        b, a = rbj("hp", 80); return lfilter(b, a, lfilter(b, a, x))
    @numba.njit(cache=False)
    def _smooth_gain(g, rel):
        out = np.empty_like(g); y = 1.0
        for i in range(len(g)):
            y = g[i] if g[i] < y else y + (1.0 - rel) * (g[i] - y)  # instant attack (look-ahead handles it), exp release
            out[i] = y
        return out
    def limiter(x, ceil_db=-3.0, look_ms=5.0, rel_s=0.1):
        from scipy.ndimage import minimum_filter1d
        c = 10 ** (ceil_db / 20); n = int(FS * look_ms / 1000)
        g = np.minimum(1.0, c / np.maximum(np.abs(x), 1e-9))
        g = minimum_filter1d(g, size=2 * n + 1)  # offline look-ahead: the window sees the next n samples
        g = _smooth_gain(g.astype(np.float64), math.exp(-1.0 / (rel_s * FS)))
        return np.clip(x * g, -1, 1)
    @numba.njit(cache=False)
    def _comp(x, thr_db, ratio, att, rel):
        out = np.empty_like(x); env = 0.0
        for i in range(len(x)):
            v = abs(x[i]); env = att * env + (1 - att) * v if v > env else rel * env + (1 - rel) * v
            lv = 20 * math.log10(max(env, 1e-9)); over = lv - thr_db
            gdb = -over * (1 - 1 / ratio) if over > 0 else 0.0
            out[i] = x[i] * 10 ** (gdb / 20)
        return out
    def compressor(x): return _comp(x.astype(np.float64), -20.0, 3.0, math.exp(-1 / (0.010 * FS)), math.exp(-1 / (0.150 * FS)))
    meter = pyloudnorm.Meter(FS)
    def agc(x, target=-20.0, bound=12.0):
        try: L = meter.integrated_loudness(x)
        except Exception: return x
        if not np.isfinite(L): return x
        return x * 10 ** (max(-bound, min(bound, target - L)) / 20)
    def eq(x, kind, f, g, q=0.7071):
        b, a = rbj(kind, f, q, g); return lfilter(b, a, x)
    _rn = {}
    def rnnoise(x):
        from pyrnnoise import RNNoise
        d = RNNoise(sample_rate=FS)
        pcm = (np.clip(x, -1, 1) * 32767).astype(np.int16)
        frames = [f for _, f in d.denoise_chunk(pcm[np.newaxis, :])]
        y = np.concatenate([np.asarray(f).reshape(-1) for f in frames]).astype(np.float32)
        y = y / 32768.0 if np.abs(y).max() > 2 else y
        return np.pad(y, (0, max(0, len(x) - len(y))))[: len(x)]
    _df = {}
    def dfn(x):
        import torch
        from df.enhance import enhance, init_df
        if not _df: _df["m"], _df["s"], _ = init_df(); torch.set_num_threads(4)
        y = enhance(_df["m"], _df["s"], torch.from_numpy(x.astype(np.float32))[None], atten_lim_db=30)
        return y[0].numpy()
    def wpe16(x16):
        from nara_wpe.wpe import wpe
        from nara_wpe.utils import stft, istft
        Y = stft(x16[None], size=512, shift=128).transpose(2, 0, 1)
        Z = wpe(Y, taps=10, delay=3, iterations=3, statistics_mode="full").transpose(1, 2, 0)
        z = istft(Z, size=512, shift=128)[0]
        return np.pad(z, (0, max(0, len(x16) - len(z))))[: len(x16)]

    to16 = lambda y: resample_poly(y, 1, 3)
    out_dir = pathlib.Path(f"/vol/{session}/chains"); log = {"mic": mic, "takes": len(takes), "errors": [], "seconds": {}}
    for sid, x, sr in takes:
        m = x.mean(1).astype(np.float64)
        m48 = resample_poly(m, FS, sr) if sr != FS else m
        renders = {}
        for name, fn in {
            "c00-raw": lambda: m48, "c01-hp": lambda: hp(m48), "c02-hp-lim": lambda: limiter(hp(m48)),
            "c03-hp-agc-lim": lambda: limiter(agc(hp(m48))), "c04-hp-agc-comp-lim": lambda: limiter(compressor(agc(hp(m48)))),
            "c05-hp-shelf-lim": lambda: limiter(eq(hp(m48), "lowshelf", 200, -4.0)),
            "c06-hp-presence-lim": lambda: limiter(eq(hp(m48), "peak", 3000, 3.0, 1.0)),
            "c08-hp-rnnoise-lim": lambda: limiter(rnnoise(hp(m48))), "c09-hp-dfn-lim": lambda: limiter(dfn(hp(m48))),
        }.items():
            t0 = time.time()
            try:
                renders[name] = to16(fn())
            except Exception as e:
                log["errors"].append(f"{name} {sid}: {type(e).__name__}: {e}"[:300])
            log["seconds"][name] = round(log["seconds"].get(name, 0) + time.time() - t0, 2)
        t0 = time.time()
        try:
            from scipy.signal import resample_poly as rp
            w = wpe16(to16(m48)); renders["c07-wpe-hp-lim"] = to16(limiter(hp(rp(w, 3, 1))))
        except Exception as e:
            log["errors"].append(f"c07-wpe-hp-lim {sid}: {type(e).__name__}: {e}"[:300])
        log["seconds"]["c07-wpe-hp-lim"] = round(log["seconds"].get("c07-wpe-hp-lim", 0) + time.time() - t0, 2)
        renders["c10-narrowband-8k"] = resample_poly(resample_poly(m48, 1, 6), 2, 1)
        for name, y in renders.items():
            p = out_dir/name/f"{mic}__{sid}.wav"; p.parent.mkdir(parents=True, exist_ok=True)
            sf.write(p, np.clip(y, -1, 1).astype(np.float32), 16000, subtype="PCM_16")
    vol.commit()
    return log


@app.function(image=gpu_image, gpu="L40S", timeout=3600, volumes={"/vol": vol},
              secrets=[modal.Secret.from_local_environ(["HF_TOKEN"])])
def decode(session: str, models: dict) -> dict:
    import os
    from huggingface_hub import HfApi, hf_hub_download
    from nemo.collections.asr.models import ASRModel
    vol.reload()
    tok = os.environ["HF_TOKEN"]
    base = pathlib.Path(f"/vol/{session}/chains")
    paths = sorted(str(p) for p in base.glob("*/*.wav"))
    out = {}
    for mid, spec in models.items():
        sha = HfApi().model_info(spec["repo"], token=tok).sha
        t0 = time.time()
        m = (ASRModel.restore_from(hf_hub_download(spec["repo"], spec["nemo_file"], revision=sha, token=tok))
             if spec["nemo_file"] else ASRModel.from_pretrained(spec["repo"]))
        m.eval(); t1 = time.time()
        hyps = [h.text if hasattr(h, "text") else str(h) for h in m.transcribe(paths, batch_size=32)]
        out[mid] = {"hyps": {str(pathlib.Path(p).relative_to(base)): h for p, h in zip(paths, hyps)},
                    "load_s": round(t1 - t0, 1), "infer_s": round(time.time() - t1, 1), "revision": sha}
        del m
    (base/"decode.json").write_text(json.dumps(out)); vol.commit()
    return out


@app.local_entrypoint()
def main(session: str = "2026-12-08", raw_repo: str = "danielrosehill/ASR-Input-Chain-Benchmark", mics: str = "",
         limit: int = 0, no_decode: bool = False):
    src = json.loads((ROOT/"sentences/v1.json").read_text())
    sids = src["subsets"]["core24"]["ids"]; text = {s["id"]: s["text"] for s in src["sentences"]}
    cat = json.loads((ROOT/"data/mics.json").read_text())["mics"]
    todo = [m for m in (mics.split(",") if mics else [k for k, v in cat.items() if v.get("in_benchmark", True)])]
    out = ROOT/"results"/session/"chains"; out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    logs = list(render.map(todo, kwargs={"raw_repo": raw_repo, "session": session, "sids": sids, "limit": limit}))
    (out/"render-log.json").write_text(json.dumps(logs, indent=1))
    errs = [e for l in logs for e in l["errors"]]
    print(f"render: {sum(l['takes'] for l in logs)} takes x {len(CHAINS)} chains, {len(errs)} errors, {time.time() - t0:.0f}s")
    for e in errs[:8]: print("  ", e)
    if no_decode: return
    models = {"Hebrish/Sabich-Rolling": {"repo": "Hebrish/Sabich-Rolling", "nemo_file": "Sabich-Rolling.nemo"},
              "nvidia/parakeet-tdt-0.6b-v2": {"repo": "nvidia/parakeet-tdt-0.6b-v2", "nemo_file": None}}
    res = decode.remote(session, models)
    with open(out/"hyps.jsonl", "w") as f:
        for mid, r in res.items():
            print(f"{mid}@{r['revision'][:10]}: {len(r['hyps'])} clips, load {r['load_s']}s, infer {r['infer_s']}s, ~${(r['load_s'] + r['infer_s']) / 3600 * GPU_USD_PER_HOUR:.3f}")
            for rel, h in r["hyps"].items():
                chain, fn = rel.split("/"); mic, sid = fn[:-4].split("__")
                if sid in text:
                    f.write(json.dumps({"chain": chain, "mic": mic, "sentence_id": sid, "model": mid, "revision": r["revision"],
                                        "ref": text[sid], "hyp": h}, ensure_ascii=False) + "\n")
    (out/"chains.json").write_text(json.dumps(CHAINS, indent=1))
    print(f"wall {time.time() - t0:.0f}s")
