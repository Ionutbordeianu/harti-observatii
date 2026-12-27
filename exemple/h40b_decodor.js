// Decodor de referință pentru grila H40B primită prin WCS (GeoTIFF). Doar citește valorile și le așază pe treptele paletei comune;
// nu corectează, nu interpolează și nu adună nimic. Merge în browser și în Node ≥ 18. Orice format neașteptat = eroare, nu hartă.
(function (g) {
  const LIPSA = -99;
  const dezarhiveaza = async b => new Uint8Array(await new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream('deflate'))).arrayBuffer());
  async function decodeaza(buf) {
    const v = new DataView(buf), le = v.getUint16(0) === 0x4949; if (!le && v.getUint16(0) !== 0x4d4d || v.getUint16(2, le) !== 42) throw Error('nu este TIFF');
    const D = { 1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 12: 8 }, T = {}; let p = v.getUint32(4, le);
    for (let n = v.getUint16(p, le), i = 0, q = p + 2; i < n; i++, q += 12) {
      const t = v.getUint16(q + 2, le), c = v.getUint32(q + 4, le), s = D[t]; if (!s) continue; const o = s * c <= 4 ? q + 8 : v.getUint32(q + 8, le), a = [];
      for (let k = 0; k < c; k++) { const x = o + k * s; a.push(t === 3 ? v.getUint16(x, le) : t === 4 ? v.getUint32(x, le) : t === 12 ? v.getFloat64(x, le) : t === 5 ? v.getUint32(x, le) / v.getUint32(x + 4, le) : v.getUint8(x)); }
      T[v.getUint16(q, le)] = t === 2 ? String.fromCharCode(...a).replace(/\0+$/, '') : a;
    }
    const una = (k, d) => T[k] ? T[k][0] : d, w = una(256), h = una(257), nb = una(277, 1), plan = una(284, 1), comp = una(259, 1), M = T[34264];
    if (nb !== 2 || T[258].some(x => x !== 64) || (T[339] || []).some(x => x !== 3) || una(317, 1) !== 1 || ![1, 8, 32946].includes(comp)) throw Error('structură TIFF neașteptată');
    if (Number(T[42113]) !== LIPSA) throw Error('altă valoare pentru lipsă'); if (!M || M[1] || M[4] || Math.abs(M[0] + M[5]) > 1e-9) throw Error('georeferențiere neașteptată');
    const dale = !!T[322], tw = dale ? una(322) : w, th = dale ? una(323) : una(278, h), O = T[dale ? 324 : 273], N = T[dale ? 325 : 279], nx = Math.ceil(w / tw), ny = Math.ceil(h / th), B = [new Float32Array(w * h).fill(NaN), new Float32Array(w * h).fill(NaN)];
    if (O.length !== nx * ny * (plan === 2 ? 2 : 1)) throw Error('număr de blocuri neașteptat');
    for (let i = 0; i < O.length; i++) {
      const raw = new Uint8Array(buf, O[i], N[i]), u = comp === 1 ? raw : await dezarhiveaza(raw), d = new DataView(u.buffer, u.byteOffset, u.byteLength), k = i % (nx * ny), x0 = (k % nx) * tw, y0 = Math.floor(k / nx) * th, benzi = plan === 2 ? [Math.floor(i / (nx * ny))] : [0, 1], pas = benzi.length;
      for (let y = 0; y < th && y0 + y < h; y++) for (let x = 0; x < tw && x0 + x < w; x++) benzi.forEach((b, j) => { const z = d.getFloat64(((y * tw + x) * pas + j) * 8, le); B[b][(y0 + y) * w + x0 + x] = z === LIPSA ? NaN : z; });
    }
    for (const r of B[0]) if (r < 0 || r > 500) throw Error('intensitate imposibilă');
    return { w, h, pas: M[0], vest: M[3], nord: M[7], intensitate: B[0], calitate: B[1] };   // vest/nord = MARGINEA pixelului (0,0), rândul 0 = nord
  }
  // pixelul care conține punctul (nu cel cu colțul cel mai apropiat); null în afara decupajului
  function punct(G, lat, lon) { const i = Math.floor((lon - G.vest) / G.pas), j = Math.floor((G.nord - lat) / G.pas); if (i < 0 || j < 0 || i >= G.w || j >= G.h) return null; const k = j * G.w + i; return { i, j, intensitate: Number.isNaN(G.intensitate[k]) ? null : Math.round(G.intensitate[k] * 10) / 10, calitate: G.calitate[k] }; }
  // treapta paletei comune: −2 = lipsă, −1 = sub primul prag (pentru H40B: „nu estimează ploaie”), altfel indicele culorii
  function treapta(v, praguri) { if (v == null || Number.isNaN(v)) return -2; v = Math.round(v * 10) / 10; let i = -1; while (i + 1 < praguri.length && praguri[i + 1] <= v) i++; return i; }
  g.H40B = { decodeaza, punct, treapta }; if (typeof module !== 'undefined') module.exports = g.H40B;
})(typeof globalThis !== 'undefined' ? globalThis : this);
