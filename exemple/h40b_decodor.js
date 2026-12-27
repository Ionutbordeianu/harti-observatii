// Decodor de referință pentru grila H40B primită prin WCS (GeoTIFF). Doar citește valorile și le așază pe treptele paletei comune;
// nu corectează, nu interpolează și nu adună nimic. Merge în browser și în Node ≥ 18. Orice abatere de la specificație = eroare, nu hartă.
(function (g) {
  const LIPSA = -99, PAS = 0.015555555555555555, MARGINE = 70, ROMANIA = { vest: 20, est: 30, sud: 43.4, nord: 48.6 }, MAX_PIXELI = 2e6;
  const cere = (ok, ce) => { if (!ok) throw Error('H40B: ' + ce); };
  async function dezarhiveaza(b, n) {                                  // cel mult n octeți: un fișier stricat nu poate umple memoria
    const r = new Blob([b]).stream().pipeThrough(new DecompressionStream('deflate')).getReader(), o = new Uint8Array(n); let k = 0;
    for (;;) { const { done, value } = await r.read(); if (done) break; if (k + value.length > n) { await r.cancel().catch(() => 0); cere(false, 'bloc mai mare decât dala'); } o.set(value, k); k += value.length; }
    cere(k === n, 'bloc incomplet'); return o;
  }
  // zona = decupajul CERUT; serverul îl rotunjește la cel mai apropiat pixel, deci fiecare margine este la cel mult o jumătate de pixel
  async function decodeaza(buf, zona = ROMANIA) {
    const v = new DataView(buf); cere(buf.byteLength > 200, 'fișier prea scurt'); const le = v.getUint16(0) === 0x4949; cere((le || v.getUint16(0) === 0x4d4d) && v.getUint16(2, le) === 42, 'nu este TIFF');
    const D = { 1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 12: 8 }, T = {}, tip = {}, p = v.getUint32(4, le), nt = v.getUint16(p, le); cere(nt > 0 && nt < 100, 'antet');
    for (let i = 0, q = p + 2; i < nt; i++, q += 12) {
      const t = v.getUint16(q + 2, le), c = v.getUint32(q + 4, le), s = D[t], id = v.getUint16(q, le); if (!s) continue; cere(c > 0 && c < 1e5 && !(id in T), 'etichetă ' + id); const o = s * c <= 4 ? q + 8 : v.getUint32(q + 8, le), a = [];
      for (let k = 0; k < c; k++) { const x = o + k * s; a.push(t === 3 ? v.getUint16(x, le) : t === 4 ? v.getUint32(x, le) : t === 12 ? v.getFloat64(x, le) : t === 5 ? v.getUint32(x, le) / v.getUint32(x + 4, le) : v.getUint8(x)); }
      tip[id] = t; T[id] = t === 2 ? String.fromCharCode(...a).replace(/\0+$/, '') : a;
    }
    const e = (k, d) => T[k] ? T[k][0] : d, egal = (k, L) => Array.isArray(T[k]) && T[k].length === L.length && T[k].every((x, i) => x === L[i]);
    cere(v.getUint32(p + 2 + 12 * nt, le) === 0, 'mai multe imagini în fișier');
    // tipul valorilor
    const w = e(256), h = e(257), plan = e(284, 1), comp = e(259);
    cere(e(277) === 2 && egal(258, [64, 64]) && egal(339, [3, 3]), 'nu sunt două benzi float64'); cere(e(317, 1) === 1 && [1, 8, 32946].includes(comp) && [1, 2].includes(plan), 'comprimare sau așezare neașteptată');
    cere(typeof T[42113] === 'string' && Number(T[42113]) === LIPSA, 'altă valoare pentru lipsă');
    // sistemul de coordonate: numai geografic EPSG:4326, pixel = suprafață, fără proiecție și fără definiții proprii
    const K = T[34735]; cere(tip[34735] === 3 && K && K[0] === 1 && K[1] === 1 && K.length === 4 + 4 * K[3], 'GeoKeys'); const cheie = {};
    for (let i = 4; i < K.length; i += 4) { cere(!(K[i] in cheie), 'GeoKey repetat'); cheie[K[i]] = K[i + 1] === 0 && K[i + 2] === 1 ? K[i + 3] : NaN; }
    cere(cheie[1024] === 2, 'GTModelType nu este geografic'); cere(cheie[1025] === 1, 'RasterType nu este PixelIsArea'); cere(cheie[2048] === 4326, 'sistemul nu este EPSG:4326');
    for (const k of Object.keys(cheie)) cere([1024, 1025, 1026, 2048, 2049, 2054].includes(+k), 'GeoKey neașteptat ' + k); if (2054 in cheie) cere(cheie[2054] === 9102, 'unitatea nu este gradul');
    // transformarea: fără rotație, pasul grilei H40B, nordul sus, aliniată la grila serverului, numai într-un singur fel
    const M = T[34264]; cere(tip[34264] === 12 && M && M.length === 16 && !T[33550] && !T[33922], 'georeferențiere neașteptată'); cere(M.every(Number.isFinite) && [1, 2, 4, 6, 8, 9, 10, 11, 12, 13, 14].every(i => M[i] === 0) && M[15] === 1, 'transformare cu rotație sau termeni străini');
    cere(Math.abs(M[0] - PAS) < 1e-12 && Math.abs(M[5] + PAS) < 1e-12, 'alt pas'); const aliniat = x => Math.abs(x - Math.round(x)) < 1e-6; cere(aliniat((M[3] + MARGINE) / PAS) && aliniat((MARGINE - M[7]) / PAS), 'nealiniat la grila H40B');
    cere(Number.isInteger(w) && Number.isInteger(h) && w > 0 && h > 0 && w * h <= MAX_PIXELI, 'dimensiuni'); const est = M[3] + w * PAS, sud = M[7] - h * PAS;
    for (const [a, b] of [[M[3], zona.vest], [est, zona.est], [M[7], zona.nord], [sud, zona.sud]]) cere(Math.abs(a - b) <= PAS * .5001, 'alt decupaj decât cel cerut');
    // blocurile
    const dale = !!T[322], tw = dale ? e(322) : w, th = dale ? e(323) : e(278, h), O = T[dale ? 324 : 273], N = T[dale ? 325 : 279]; cere(tw > 0 && th > 0 && tw * th <= MAX_PIXELI && O && N, 'dale'); const nx = Math.ceil(w / tw), ny = Math.ceil(h / th), B = [new Float32Array(w * h), new Float32Array(w * h)]; cere(O.length === nx * ny * (plan === 2 ? 2 : 1) && N.length === O.length, 'număr de blocuri');
    for (let i = 0; i < O.length; i++) {
      cere(N[i] > 0 && O[i] + N[i] <= buf.byteLength, 'bloc în afara fișierului'); const k = i % (nx * ny), x0 = (k % nx) * tw, y0 = Math.floor(k / nx) * th, benzi = plan === 2 ? [Math.floor(i / (nx * ny))] : [0, 1], pas = benzi.length, th_ = dale ? th : Math.min(th, h - y0), n = tw * th_ * pas * 8, raw = new Uint8Array(buf, O[i], N[i]); if (comp === 1) cere(N[i] === n, 'bloc incomplet');
      const u = comp === 1 ? raw : await dezarhiveaza(raw, n), d = new DataView(u.buffer, u.byteOffset, u.byteLength);
      for (let y = 0; y < th_ && y0 + y < h; y++) for (let x = 0; x < tw && x0 + x < w; x++) for (let j = 0; j < pas; j++) { const z = d.getFloat64(((y * tw + x) * pas + j) * 8, le); cere(Number.isFinite(z), 'valoare nefinită'); B[benzi[j]][(y0 + y) * w + x0 + x] = z === LIPSA ? NaN : z; }
    }
    // valorile: intensitate multiplu de 0,1 în limite fizice; calitate 0–100; o intensitate fără calitate nu se poate afișa
    let nevazut = 0; for (let i = 0; i < w * h; i++) { const r = B[0][i], q = B[1][i]; if (Number.isNaN(r)) { nevazut++; continue; } cere(r >= 0 && r <= 500 && Math.abs(r * 10 - Math.round(r * 10)) < 1e-2, 'intensitate imposibilă'); cere(q >= 0 && q <= 100, 'calitate imposibilă sau lipsă'); }
    return { w, h, pas: PAS, vest: M[3], nord: M[7], crs: 'EPSG:4326', nevazut, intensitate: B[0], calitate: B[1] };   // vest/nord = MARGINEA pixelului (0,0), rândul 0 = nord
  }
  // pixelul care conține punctul (nu cel cu colțul cel mai apropiat); null în afara decupajului
  function punct(G, lat, lon) { const i = Math.floor((lon - G.vest) / G.pas), j = Math.floor((G.nord - lat) / G.pas); if (i < 0 || j < 0 || i >= G.w || j >= G.h) return null; const k = j * G.w + i, r = G.intensitate[k]; return { i, j, intensitate: Number.isNaN(r) ? null : Math.round(r * 10) / 10, calitate: Number.isNaN(G.calitate[k]) ? null : G.calitate[k] }; }
  // treapta paletei comune: −2 = lipsă, −1 = sub primul prag (pentru H40B: „nu estimează ploaie”), altfel indicele culorii
  function treapta(v, praguri) { if (v == null || Number.isNaN(v)) return -2; v = Math.round(v * 10) / 10; let i = -1; while (i + 1 < praguri.length && praguri[i + 1] <= v) i++; return i; }
  // textul unei cereri nereușite. „Termen inexistent” se spune NUMAI din lista de termene a serverului, niciodată din codul HTTP.
  const mesaj = (termen, termene) => !Array.isArray(termene) ? 'date indisponibile' : termene.some(t => +new Date(t) === +new Date(termen)) ? 'termen anunțat, dar indisponibil acum' : 'termen inexistent';
  g.H40B = { decodeaza, punct, treapta, mesaj, ROMANIA }; if (typeof module !== 'undefined') module.exports = g.H40B;
})(typeof globalThis !== 'undefined' ? globalThis : this);
