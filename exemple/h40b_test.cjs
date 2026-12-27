// node exemple/h40b_test.cjs — compară decodorul cu valorile citite independent (tifffile) din același fișier
const fs = require('fs'), path = require('path'), assert = require('assert'), H = require('./h40b_decodor.js'), P = require('./palete_precipitatii.json').intensitate_mm_h_si_cumul_1h.praguri, E = require('./h40b_test_asteptat.json');
(async () => {
  const b = fs.readFileSync(path.join(__dirname, E.fisier)), ab = b.buffer.slice(b.byteOffset, b.byteOffset + b.length), G = await H.decodeaza(ab);
  assert.equal(require('crypto').createHash('sha256').update(b).digest('hex'), E.sha256); assert.deepEqual([G.w, G.h], [E.w, E.h]);
  for (const q of E.puncte) { const r = H.punct(G, q.lat, q.lon); assert.deepEqual([r.i, r.j, r.intensitate, r.calitate, H.treapta(r.intensitate, P)], [q.i, q.j, q.intensitate, q.calitate, q.treapta]); }
  const n = {}; for (const v of G.intensitate) { const t = H.treapta(v, P); n[t] = (n[t] || 0) + 1; } assert.deepEqual(n, E.pixeli_pe_treapta);
  assert.equal(H.punct(G, 50, 25), null); assert.equal(H.treapta(NaN, P), -2); assert.equal(H.treapta(0, P), -1); assert.equal(H.treapta(0.2, P), 2);
  await assert.rejects(H.decodeaza(ab.slice(0, 900))); await assert.rejects(H.decodeaza(new TextEncoder().encode('<ows:ExceptionReport>').buffer));
  console.log('toate trec:', E.puncte.length, 'puncte,', G.w * G.h, 'pixeli', n);
})().catch(e => { console.error(e); process.exit(1); });
