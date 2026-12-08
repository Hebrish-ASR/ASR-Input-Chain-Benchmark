const DS = "https://huggingface.co/datasets/danielrosehill/Microphone-Profiler-Takes/resolve/main/";
const SESSION = "2026-12-08", M0 = "Hebrish/Sabich-Rolling", M1 = "nvidia/parakeet-tdt-0.6b-v2";
let P, S, H = {}, mode = "sent";
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
const rrp = (r) => r ? `${r.currency === "USD" ? "$" : r.currency + " "}${r.amount}${r.confidence === "high" ? "" : " (" + r.confidence + ")"}` : "";
const name = (k) => (P.mics[k] && P.mics[k].mic) || k;
const conn = (k) => (P.mics[k] && P.mics[k].connection) || "";
const audio = (mic, sid) => `<audio controls preload="none" src="${DS}listen/${mic}/${sid}.flac"></audio>`;

async function load() {
  [P, S] = await Promise.all([fetch(DS + `profile/${SESSION}.json`).then((r) => r.json()), fetch(DS + `results/${SESSION}/scores.json`).then((r) => r.json())]);
  const txt = await fetch(DS + `results/${SESSION}/hyps.jsonl`).then((r) => r.text());
  for (const l of txt.split("\n")) { if (!l) continue; const h = JSON.parse(l); (H[h.mic + "__" + h.sentence_id] ||= {})[h.model] = h.hyp; }
  const cats = [...new Set(Object.values(P.mics).map((m) => m.category))].sort(), uses = [...new Set(Object.values(P.mics).map((m) => m.intended_use))].sort();
  cats.forEach((c) => $("fcat").add(new Option(c, c))); uses.forEach((u) => $("fuse").add(new Option(u, u)));
  ["fcat", "fuse", "fext"].forEach((i) => $(i).onchange = table);
  table(); eqPick(); picker();
  $("bySent").onclick = () => { mode = "sent"; $("bySent").className = "on"; $("byMic").className = ""; picker(); };
  $("byMic").onclick = () => { mode = "mic"; $("byMic").className = "on"; $("bySent").className = ""; picker(); };
}

let sortKey = "dev", sortDir = 1;
function rows() {
  return Object.entries(S.mics).filter(([k, e]) => (e.in_benchmark || $("fext").checked) && (!$("fcat").value || e.category === $("fcat").value) && (!$("fuse").value || e.intended_use === $("fuse").value));
}
function table() {
  const cols = [["mic", "Microphone"], ["cat", "Type"], ["conn", "Connection"], ["use", "Made for"], ["rrp", "RRP"], ["wer", "Sabich WER %"], ["dev", "Sabich deviation %"], ["bwer", "Base v2 WER %"], ["bdev", "Base deviation %"], ["speech", "Speech dBFS"], ["snr", "SNR dB"], ["bw", "99.5% energy below Hz"]];
  const val = (k, e) => ({ mic: e.mic_model || k, cat: e.category, conn: e.connection, use: e.intended_use, rrp: e.rrp ? e.rrp.amount : -1, wer: e.wer[M0].wer, dev: e.wer[M0].deviation, bwer: e.wer[M1].wer, bdev: e.wer[M1].deviation, speech: e.speech_dbfs, snr: e.snr_db, bw: e.bandwidth_hz });
  const rs = rows().sort((a, b) => { const x = val(...a)[sortKey], y = val(...b)[sortKey]; return (x > y ? 1 : x < y ? -1 : 0) * sortDir; });
  const maxW = Math.max(...rs.map(([, e]) => e.wer[M1].wer), 1);
  $("mt").innerHTML = "<tr>" + cols.map(([k, t]) => `<th data-k="${k}">${t}${sortKey === k ? (sortDir > 0 ? " ▲" : " ▼") : ""}</th>`).join("") + "</tr>" +
    rs.map(([k, e]) => `<tr class="${e.in_benchmark ? "" : "extra"}"><td>${esc(e.mic_model || k)}${e.in_benchmark ? "" : " (extra)"}</td><td>${esc(e.category)}</td><td>${esc(e.connection)}</td><td>${esc(e.intended_use)}</td><td>${esc(rrp(e.rrp))}</td>` +
      `<td class="n">${e.wer[M0].wer} <span class="hyp">(${e.wer[M0].ci95.join("-")})</span></td><td class="n">${e.wer[M0].deviation}</td>` +
      `<td class="n"><span class="bar" style="width:${(e.wer[M1].wer / maxW) * 50}px"></span> ${e.wer[M1].wer}</td><td class="n">${e.wer[M1].deviation}</td>` +
      `<td class="n">${e.speech_dbfs}</td><td class="n">${e.snr_db}</td><td class="n">${e.bandwidth_hz}</td></tr>`).join("");
  $("mt").querySelectorAll("th").forEach((th) => th.onclick = () => { const k = th.dataset.k; sortDir = sortKey === k ? -sortDir : 1; sortKey = k; table(); });
}

const COLORS = ["#1f4e8c", "#c0392b", "#27ae60", "#8e44ad", "#d35400", "#16a085", "#2c3e50", "#e67e22"];
function eqPick() {
  const keys = Object.keys(P.eq_db).filter((k) => S.mics[k] && S.mics[k].in_benchmark);
  const def = ["at2020", "samson-q2u", "jabra-speak510", "internal", "yealink-bh71-bt"];
  $("eqpick").innerHTML = keys.map((k) => `<label><input type="checkbox" value="${k}" ${def.includes(k) ? "checked" : ""}> ${esc(name(k))} <span class="hyp">${esc(conn(k).split(" ")[0])}</span></label>`).join(" ");
  $("eqpick").querySelectorAll("input").forEach((i) => i.onchange = eq); eq();
}
function eq() {
  const sel = [...$("eqpick").querySelectorAll("input:checked")].map((i) => i.value).slice(0, 8);
  const B = P.bands_hz, W = 900, Hh = 340, L = 50, R = 20, T = 15, Bt = 40, lo = -40, hi = 20;
  const x = (i) => L + (i / (B.length - 1)) * (W - L - R), y = (v) => T + ((hi - Math.max(lo, Math.min(hi, v))) / (hi - lo)) * (Hh - T - Bt);
  let s = "";
  for (let v = lo; v <= hi; v += 10) s += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="#eee"/><text x="${L - 6}" y="${y(v) + 4}" font-size="11" text-anchor="end">${v}</text>`;
  B.forEach((b, i) => { if (i % 3 === 0) s += `<text x="${x(i)}" y="${Hh - 22}" font-size="11" text-anchor="middle">${b >= 1000 ? b / 1000 + "k" : b}</text>`; });
  s += `<text x="${W / 2}" y="${Hh - 4}" font-size="11" text-anchor="middle">Hz (1/3 octave)</text><text x="12" y="${Hh / 2}" font-size="11" transform="rotate(-90 12 ${Hh / 2})" text-anchor="middle">dB re 1 kHz</text>`;
  sel.forEach((k, j) => {
    const pts = P.eq_db[k].map((v, i) => v == null ? null : `${x(i)},${y(v)}`).filter(Boolean).join(" ");
    s += `<polyline fill="none" stroke="${COLORS[j]}" stroke-width="2" points="${pts}"/><text x="${W - R - 4}" y="${T + 14 * (j + 1)}" font-size="12" text-anchor="end" fill="${COLORS[j]}">${esc(name(k))} (${esc(conn(k).split(" ")[0])})</text>`;
  });
  $("eq").innerHTML = s;
}

function sentences() { const ids = [...new Set(P.takes.filter((t) => t.sentence_id !== "room").map((t) => t.sentence_id))].sort(); return ids; }
function picker() {
  if (mode === "sent") {
    const ids = sentences(); $("picker").innerHTML = `<select id="ps">${ids.map((s) => `<option>${s}</option>`).join("")}</select> <span id="ptext"></span>`;
    $("ps").onchange = listenSent; listenSent();
  } else {
    const ks = Object.keys(S.mics).filter((k) => S.mics[k].in_benchmark).sort((a, b) => name(a).localeCompare(name(b)));
    $("picker").innerHTML = `<select id="pm">${ks.map((k) => `<option value="${k}">${esc(name(k))} · ${esc(conn(k))}</option>`).join("")}</select>`;
    $("pm").onchange = listenMic; listenMic();
  }
}
function hypCell(id) {
  const h = H[id] || {}; return [M0, M1].map((m) => `<div class="hyp"><b>${m === M0 ? "Sabich" : "Base v2"}:</b> ${esc(h[m] || "")}</div>`).join("");
}
function listenSent() {
  const sid = $("ps").value;
  $("listen").innerHTML = `<p><b>Script:</b> ${esc(SENT[sid] || "")}</p><table>` + Object.keys(S.mics).filter((k) => S.mics[k].in_benchmark && H[k + "__" + sid])
    .sort((a, b) => name(a).localeCompare(name(b))).map((k) => `<tr><td>${esc(name(k))}<div class="hyp">${esc(S.mics[k].category)} · ${esc(conn(k))}</div></td><td>${audio(k, sid)}</td><td>${hypCell(k + "__" + sid)}</td></tr>`).join("") + "</table>";
}
function listenMic() {
  const k = $("pm").value, e = S.mics[k];
  $("listen").innerHTML = `<p>${esc(e.category)} · ${esc(e.intended_use)} · room tone: ${audio(k, "room")}</p><table>` + sentences().filter((sid) => H[k + "__" + sid])
    .map((sid) => `<tr><td>${sid}</td><td>${esc(SENT[sid] || "")}</td><td>${audio(k, sid)}</td><td>${hypCell(k + "__" + sid)}</td></tr>`).join("") + "</table>";
}
let SENT = {};
fetch(DS + `results/${SESSION}/sentences.json`).then((r) => r.json()).then((j) => { SENT = j; load(); });
