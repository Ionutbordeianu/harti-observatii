// Roza vânturilor pe portal (21.12.2026): roza pe un interval de 1, 3 sau 6 ore, mutat cu cursorul sau animat,
// pentru fiecare model, pentru toate modelele la un loc și pentru ansamblurile ECMWF ENS (51), GEFS (31), ICON-EU EPS (40).
// Vântul mediu la 10 m și rafalele (rafalele pe direcția vântului mediu), pe clase de viteză (km/h).
// Surse: ALADIN și ALARO-4 din seriile publicate de paginile de hărți ale site-ului; restul prin Open-Meteo
// (prognoza deterministă și API-ul de ansambluri, valori orare; unde modelul are pas de 3 sau 6 ore, Open-Meteo interpolează).
(function () {
"use strict";
const TZ = "Europe/Bucharest";
const PRE = [["Galați", 45.4353, 28.008], ["Brăila", 45.2692, 27.9575], ["Tecuci", 45.8481, 27.4339], ["Tulcea", 45.1787, 28.8053],
  ["Focșani", 45.6967, 27.1867], ["Iași", 47.1585, 27.6014], ["București", 44.4268, 26.1025], ["Constanța", 44.1733, 28.6383],
  ["Cluj-Napoca", 46.7712, 23.6236], ["Timișoara", 45.7489, 21.2087]];
const DET = [
  { id: "aladin", site: "harti-aladin", n: "ALADIN" },
  { id: "alaro", site: "harti-meteo", n: "ALARO-4" },
  { id: "icon_seamless", n: "ICON" },
  { id: "ecmwf_ifs025", n: "ECMWF IFS" },
  { id: "meteofrance_arpege_europe", n: "ARPEGE" },
  { id: "ukmo_seamless", n: "UKMO" },
  { id: "gfs_seamless", n: "GFS" }];
const ENS = [
  { id: "ens:ecmwf_ifs025", m: "ecmwf_ifs025", n: "ECMWF ENS (51 de membri)", days: 15 },
  { id: "ens:gfs05", m: "gfs05", n: "GEFS (31 de membri)", days: 16 },
  { id: "ens:icon_eu_eps", m: "icon_eu_eps", n: "ICON-EU EPS (40 de membri)", days: 6 }];
const CL = [[1, 6, "#d6eaf8"], [6, 12, "#9ecae1"], [12, 20, "#4292c6"], [20, 29, "#41ab5d"], [29, 39, "#fdd835"],
  [39, 50, "#fb8c00"], [50, 62, "#e53935"], [62, 1e9, "#7b1fa2"]];
const DIRS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSV", "SV", "VSV", "V", "VNV", "NV", "NNV"];
const root = document.getElementById("rozaP");
if (!root) return;
const $ = s => root.querySelector(s);
let st = { loc: 0, src: "toate", step: 3, k: 0, play: null };
try { const s = JSON.parse(localStorage.getItem("rozaP") || "{}"); Object.assign(st, { loc: s.loc | 0, src: s.src || "toate", step: [1, 3, 6].includes(s.step) ? s.step : 3 }); } catch (e) {}
const save = () => { try { localStorage.setItem("rozaP", JSON.stringify({ loc: st.loc, src: st.src, step: st.step })); } catch (e) {} };
const fmt = (x, d) => (x == null || !isFinite(x)) ? "–" : x.toFixed(d).replace(".", ",");
const hourFmt = new Intl.DateTimeFormat("en-GB", { timeZone: TZ, hour: "2-digit", hourCycle: "h23" });
const dayFmt = new Intl.DateTimeFormat("ro-RO", { timeZone: TZ, weekday: "short", day: "2-digit", month: "2-digit" });
const hmFmt = new Intl.DateTimeFormat("ro-RO", { timeZone: TZ, hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
// numeralul românesc: 18 valori, dar 153 de valori
const deN = n => n + (n % 100 >= 20 || (n % 100 === 0 && n) ? " de" : "");
const lhour = t => +hourFmt.format(new Date(t * 1000));

// ---------- citirea datelor ----------
const afterEq = t => JSON.parse(t.slice(t.indexOf("=") + 1).trim().replace(/;\s*$/, ""));
const afterKey = t => JSON.parse(t.slice(t.indexOf("]=") + 2).trim().replace(/;\s*$/, ""));
async function txt(u) { const r = await fetch(u); if (!r.ok) throw new Error("HTTP " + r.status); return r.text(); }
async function gunzipB64(s) {
  const bin = atob(s); const u = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
  return new Uint8Array(await new Response(new Blob([u]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer());
}
function unMED(z, off, w, h, k0, stp, out) {
  const x = new Int32Array(w * h), Z = z.length / 2;
  for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) {
    const q = j * w + i, zz = z[off + q] | (z[Z + off + q] << 8), r = (zz >>> 1) ^ -(zz & 1); let p;
    if (j === 0) p = i ? x[q - 1] : 0; else if (i === 0) p = x[q - w];
    else { const a = x[q - 1], b = x[q - w], c = x[q - w - 1], mx = a > b ? a : b, mn = a < b ? a : b; p = c >= mx ? mn : (c <= mn ? mx : a + b - c); }
    x[q] = r + p; out[q] = (x[q] + k0) * stp;
  }
  return out;
}
// ALADIN / ALARO: seria orară din zonele de meteogramă (aceeași citire ca pagina Meteogramă)
async function siteDet(repo, lat, lon) {
  const base = location.origin + "/" + repo + "/data/";
  const runs = afterEq(await txt(base + "runs.js?t=" + Math.floor(Date.now() / 600000))); const run = runs[0].run;
  const meta = afterEq(await txt(base + run + "/meta.js")); const G = meta.grid, MG = meta.mg || { step: 3, tile: 16 };
  const i = Math.round((lon - G.lon0) / G.dlon), j = Math.round((lat - G.lat0) / G.dlat);
  if (i < 0 || j < 0 || i >= G.w || j >= G.h) throw new Error("în afara grilei");
  const MGW = Math.ceil(G.w / MG.step), MGH = Math.ceil(G.h / MG.step), mi = Math.min(MGW - 1, Math.round(i / MG.step)), mj = Math.min(MGH - 1, Math.round(j / MG.step));
  const tx = Math.floor(mi / MG.tile), ty = Math.floor(mj / MG.tile);
  const T = afterKey(await txt(base + run + "/mg/m_" + tx + "_" + ty + ".js"));
  const li = mi - tx * MG.tile, lj = mj - ty * MG.tile, nh = meta.hours.length, sl = T.tw * T.th, tmp = new Float32Array(sl), S = {};
  for (const name of ["u10", "v10", "gust", "ug", "vg"]) {
    const f = T.v[name]; if (!f) continue;
    const zz = await gunzipB64(f.d); const a = [];
    for (let n = 0; n < nh; n++) { unMED(zz, n * sl, T.tw, T.th, f.k0, f.st, tmp); a.push(tmp[lj * T.tw + li]); }
    S[name] = a;
  }
  const r0 = Date.UTC(+run.slice(0, 4), +run.slice(4, 6) - 1, +run.slice(6, 8), +run.slice(8, 10)) / 1000, hrs = meta.hours;
  const MS = new Set(meta.missing || []);
  const ws = S.u10.map((u, n) => Math.hypot(u, S.v10[n]) * 3.6);
  const gs = S.gust ? S.gust.map((g, n) => Math.max(g * 3.6, ws[n])) : (S.ug && !MS.has("ug") ? S.ug.map((u, n) => Math.max(Math.hypot(u, S.vg[n]) * 3.6, ws[n])) : null);
  const out = { t: [], m: [[]] }; const h0 = (meta.pint && meta.pint[0] ? meta.pint[0][0] + 1 : hrs[0]), h1 = hrs[nh - 1];
  for (let hh = h0; hh <= h1; hh++) {
    const n = hrs.findIndex(x => x >= hh); const hb = hrs[n], ha = n ? hrs[n - 1] : hb, f = hb === ha ? 1 : (hh - ha) / (hb - ha);
    const lin = a => a ? (hb === ha || !n ? a[n] : a[n - 1] + (a[n] - a[n - 1]) * f) : null;
    const u = lin(S.u10), v = lin(S.v10), w = lin(ws), g = lin(gs);
    out.t.push(r0 + hh * 3600);
    out.m[0].push(u == null || v == null ? null : [w, (Math.atan2(-u, -v) * 180 / Math.PI + 360) % 360, g]);
  }
  return out;
}
async function omJSON(u) {
  for (let k = 0; k < 4; k++) {
    let r, j; try { r = await fetch(u); j = await r.json().catch(() => ({})); } catch (e) { j = { error: true, reason: e.message }; }
    const busy = (r && (r.status === 429 || r.status >= 500)) || (j && j.reason && /concurrent|too many|limit/i.test(j.reason));
    if (!busy || k === 3) { if (!r || !r.ok || j.error) throw new Error((j && j.reason) || ("HTTP " + (r ? r.status : "?"))); return j; }
    await new Promise(z => setTimeout(z, 800 * (k + 1)));
  }
}
const LL = (lat, lon) => "latitude=" + lat.toFixed(4) + "&longitude=" + lon.toFixed(4) + "&timezone=GMT&timeformat=unixtime";
function omSeries(h) {
  // membrii: „wind_speed_10m” (controlul) și „wind_speed_10m_memberNN”
  const keys = Object.keys(h).filter(k => /^wind_speed_10m(_member\d+)?$/.test(k));
  const out = { t: h.time, m: [] };
  for (const k of keys) {
    const sfx = k.slice("wind_speed_10m".length), W = h[k], D = h["wind_direction_10m" + sfx], G = h["wind_gusts_10m" + sfx];
    if (!W || !D) continue;
    out.m.push(W.map((w, i) => w == null || D[i] == null ? null : [w, D[i], G && G[i] != null ? G[i] : null]));
  }
  return out;
}
const HV = "&hourly=wind_speed_10m,wind_direction_10m,wind_gusts_10m";
async function omDet(id, lat, lon) { return omSeries((await omJSON("https://api.open-meteo.com/v1/forecast?" + LL(lat, lon) + "&forecast_days=16" + HV + "&models=" + id)).hourly); }
async function omEns(e, lat, lon) { return omSeries((await omJSON("https://ensemble-api.open-meteo.com/v1/ensemble?" + LL(lat, lon) + "&forecast_days=" + e.days + HV + "&models=" + e.m)).hourly); }

const CACHE = {};
async function loadOne(id) {
  const [, lat, lon] = PRE[st.loc]; const key = st.loc + "|" + id;
  if (!CACHE[key]) {
    CACHE[key] = (async () => {
      const d = DET.find(m => m.id === id); if (d) return d.site ? siteDet(d.site, lat, lon) : omDet(id, lat, lon);
      const e = ENS.find(m => m.id === id); return omEns(e, lat, lon);
    })();
    CACHE[key].catch(() => { delete CACHE[key]; });
  }
  return CACHE[key];
}
// sursa aleasă → listă de serii {t, m:[membri]} (pentru „toate”: un membru pe model)
async function loadSrc() {
  if (st.src !== "toate") { const s = await loadOne(st.src); return { series: [s], fail: [] }; }
  const r = await Promise.all(DET.map(async m => { try { return { m, s: await loadOne(m.id) }; } catch (e) { return { m, err: e.message }; } }));
  return { series: r.filter(x => x.s).map(x => Object.assign(x.s, { nume: x.m.n })), fail: r.filter(x => x.err).map(x => x.m.n) };
}

// ---------- calculul rozei ----------
function rose(series, t0, t1, gust) {
  const R = { n: 0, calm: 0, s: DIRS.map(() => ({ c: CL.map(() => 0), n: 0, sum: 0, max: 0 })) };
  for (const S of series) {
    for (let i = 0; i < S.t.length; i++) {
      const t = S.t[i]; if (t < t0 || t >= t1) continue;
      for (const M of S.m) {
        const x = M[i]; if (!x) continue;
        const v = gust ? x[2] : x[0]; if (v == null) continue;
        R.n++;
        if (x[0] < 1) { R.calm++; continue; }               // calm: vântul mediu sub 1 km/h (direcție nedefinită)
        const k = Math.round(x[1] / 22.5) % 16, c = CL.findIndex(q => v >= q[0] && v < q[1]), B = R.s[k];
        B.n++; B.sum += v; B.max = Math.max(B.max, v); B.c[c < 0 ? 0 : c]++;
      }
    }
  }
  return R;
}
const RS = {};
function draw(cv, R, tipId, label) {
  const dpr = window.devicePixelRatio || 1, W = cv.clientWidth, H = cv.clientHeight;
  if (cv.width !== W * dpr || cv.height !== H * dpr) { cv.width = W * dpr; cv.height = H * dpr; }
  const g = cv.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H);
  RS[cv.id] = R; const cx = W / 2, cy = H / 2, rmax = Math.min(W, H) / 2 - 22;
  if (!R.n) { g.fillStyle = "#a9c2ea"; g.font = "12px system-ui"; g.textAlign = "center"; g.fillText("fără date pentru acest interval", cx, cy); return; }
  const pct = R.s.map(S => 100 * S.n / R.n), pm = Math.max(5, ...pct), step = pm > 40 ? 20 : pm > 20 ? 10 : pm > 10 ? 5 : 2, top = Math.ceil(pm / step) * step, Rr = p => rmax * p / top;
  g.strokeStyle = "rgba(169,194,234,.28)"; g.fillStyle = "#a9c2ea"; g.font = "10px system-ui"; g.textAlign = "left"; g.textBaseline = "middle";
  for (let p = step; p <= top + 1e-9; p += step) { g.beginPath(); g.arc(cx, cy, Rr(p), 0, 2 * Math.PI); g.stroke(); g.fillText(p + "%", cx + 3, cy - Rr(p) + 7); }
  for (let k = 0; k < 16; k++) { const a = (k * 22.5 - 90) * Math.PI / 180; g.beginPath(); g.moveTo(cx, cy); g.lineTo(cx + rmax * Math.cos(a), cy + rmax * Math.sin(a)); g.stroke(); }
  g.font = "bold 11px system-ui"; g.textAlign = "center"; g.fillStyle = "#fff";
  [0, 4, 8, 12].forEach(k => { const a = (k * 22.5 - 90) * Math.PI / 180; g.fillText(DIRS[k], cx + (rmax + 12) * Math.cos(a), cy + (rmax + 12) * Math.sin(a)); });
  R.s.forEach((S, k) => {
    let acc = 0; const a0 = ((k * 22.5 - 90) - 9) * Math.PI / 180, a1 = ((k * 22.5 - 90) + 9) * Math.PI / 180;
    S.c.forEach((n, c) => { if (!n) return; const p0 = acc, p1 = acc + 100 * n / R.n; acc = p1; g.beginPath(); g.arc(cx, cy, Rr(p1), a0, a1); g.arc(cx, cy, Rr(p0), a1, a0, true); g.closePath(); g.fillStyle = CL[c][2]; g.fill(); g.strokeStyle = "rgba(0,0,0,.35)"; g.lineWidth = .5; g.stroke(); });
  });
  if (R.calm) { g.fillStyle = "#fff"; g.beginPath(); g.arc(cx, cy, 8, 0, 2 * Math.PI); g.fill(); }
  const tip = $("#" + tipId);
  cv.onmousemove = cv.ontouchstart = e => {
    const b = cv.getBoundingClientRect(), p = e.touches ? e.touches[0] : e, x = p.clientX - b.left - cx, y = p.clientY - b.top - cy;
    if (Math.hypot(x, y) > rmax + 6) { tip.textContent = ""; return; }
    const k = Math.round(((Math.atan2(y, x) * 180 / Math.PI + 90 + 360) % 360) / 22.5) % 16, S = RS[cv.id].s[k];
    tip.textContent = label + " din " + DIRS[k] + ": " + fmt(100 * S.n / RS[cv.id].n, 0) + "% din valori" + (S.n ? ", medie " + fmt(S.sum / S.n, 0) + " km/h, maxim " + fmt(S.max, 0) + " km/h" : "");
  };
  cv.onmouseleave = () => { tip.textContent = ""; };
}

// ---------- intervalele și desenarea ----------
let DATA = null, T0 = 0, NK = 0, LOADN = 0;
function slots() {
  // începutul: ora curentă, adusă înapoi la o oră locală multiplu de pas (00, 03, 06 … la pasul de 3 ore)
  let t = Math.floor(Date.now() / 3600000) * 3600; while (lhour(t) % st.step) t -= 3600;
  let tmax = 0; for (const S of DATA.series) for (let i = S.t.length - 1; i >= 0; i--) { if (S.m.some(M => M[i])) { tmax = Math.max(tmax, S.t[i]); break; } }
  T0 = t; NK = Math.max(1, Math.floor((tmax - t) / (st.step * 3600)) + 1);
  const sl = $("#rzp-k"); sl.max = NK - 1; if (st.k > NK - 1) st.k = NK - 1; sl.value = st.k;
}
function render() {
  if (!DATA) return;
  const t0 = T0 + st.k * st.step * 3600, t1 = t0 + st.step * 3600;
  const Rw = rose(DATA.series, t0, t1, false), Rg = rose(DATA.series, t0, t1, true);
  draw($("#rzp-w"), Rw, "rzp-tip", "Vânt"); draw($("#rzp-g"), Rg, "rzp-tip", "Rafale");
  const a = new Date(t0 * 1000), b = new Date(t1 * 1000);
  $("#rzp-t").textContent = dayFmt.format(a).replace(/\.$/, "") + " " + hmFmt.format(a) + "–" + hmFmt.format(b) + " (ora României)";
  const nm = DATA.series.reduce((s, S) => s + S.m.length, 0);
  // se numără doar modelele care au valori în intervalul ales; celelalte se scriu la „fără date”
  const are = S => S.t.some((t, i) => t >= t0 && t < t1 && S.m.some(M => M[i]));
  const cu = DATA.series.filter(are).length;
  const lipsa = st.src === "toate" ? DATA.fail.concat(DATA.series.filter(S => !are(S)).map(S => S.nume)) : [];
  const src = st.src === "toate" ? cu + (cu === 1 ? " model" : " modele") : (ENS.find(e => e.id === st.src) ? deN(nm) + " membri" : "1 model");
  const ws = []; for (const S of DATA.series) for (let i = 0; i < S.t.length; i++) if (S.t[i] >= t0 && S.t[i] < t1) for (const M of S.m) if (M[i]) ws.push(M[i][0]);
  ws.sort((x, y) => x - y);
  $("#rzp-n").innerHTML = deN(Rw.n) + " valori (" + src + " × ore)" + (ws.length ? " · vântul mediu: median " + fmt(ws[ws.length >> 1], 0) + " km/h, maxim " + fmt(ws[ws.length - 1], 0) + " km/h" : "") +
    (Rw.calm ? " · calm (< 1 km/h): " + fmt(100 * Rw.calm / Rw.n, 0) + "%" : "") + (lipsa.length ? " · fără date în acest interval: " + lipsa.join(", ") : "");
}
async function reload() {
  const my = ++LOADN; $("#rzp-n").textContent = "Se încarcă prognoza…"; DATA = null;
  try {
    const d = await loadSrc(); if (my !== LOADN) return;
    if (!d.series.length) throw new Error("nicio sursă disponibilă");
    DATA = d; slots(); render();
  } catch (e) { if (my === LOADN) $("#rzp-n").textContent = "Prognoza nu a putut fi citită (" + e.message + ")."; }
}
function stop() { if (st.play) { clearInterval(st.play); st.play = null; $("#rzp-play").textContent = "▶"; } }

// ---------- comenzile ----------
const sl = $("#rzp-loc"); sl.innerHTML = PRE.map((p, i) => '<option value="' + i + '">' + p[0] + "</option>").join(""); sl.value = st.loc;
const ss = $("#rzp-src");
ss.innerHTML = '<option value="toate">Toate modelele la un loc</option><optgroup label="Modele">' +
  DET.map(m => '<option value="' + m.id + '">' + m.n + "</option>").join("") + '</optgroup><optgroup label="Ansambluri">' +
  ENS.map(e => '<option value="' + e.id + '">' + e.n + "</option>").join("") + "</optgroup>";
if (![...ss.options].some(o => o.value === st.src)) st.src = "toate"; ss.value = st.src;
const steps = root.querySelectorAll("#rzp-step button");
const markStep = () => steps.forEach(b => b.classList.toggle("on", +b.dataset.h === st.step));
markStep();
sl.onchange = () => { stop(); st.loc = +sl.value; st.k = 0; save(); reload(); };
ss.onchange = () => { stop(); st.src = ss.value; save(); reload(); };
steps.forEach(b => b.onclick = () => { const t = T0 + st.k * st.step * 3600; st.step = +b.dataset.h; save(); markStep(); if (DATA) { slots(); st.k = Math.max(0, Math.min(NK - 1, Math.floor((t - T0) / (st.step * 3600)))); $("#rzp-k").value = st.k; render(); } });
$("#rzp-k").oninput = e => { stop(); st.k = +e.target.value; render(); };
$("#rzp-prev").onclick = () => { stop(); if (st.k > 0) { st.k--; $("#rzp-k").value = st.k; render(); } };
$("#rzp-next").onclick = () => { stop(); if (st.k < NK - 1) { st.k++; $("#rzp-k").value = st.k; render(); } };
$("#rzp-play").onclick = () => {
  if (st.play) { stop(); return; }
  $("#rzp-play").textContent = "❚❚";
  st.play = setInterval(() => { st.k = (st.k + 1) % NK; $("#rzp-k").value = st.k; render(); }, 900);
};
$("#rzp-leg").innerHTML = CL.map(c => '<span style="display:inline-block;width:12px;height:12px;background:' + c[2] + ';vertical-align:-2px;border:1px solid #0004"></span> ' + (c[1] > 1e8 ? "≥ " + c[0] : c[0] + "–" + c[1])).join(" &nbsp;") + " km/h";
window.addEventListener("resize", () => render());
// pagina lăsată deschisă: prognoza se recitește la o oră
setInterval(() => { if (document.hidden || st.play) return; for (const k in CACHE) delete CACHE[k]; st.k = 0; reload(); }, 3600000);
reload();
})();
