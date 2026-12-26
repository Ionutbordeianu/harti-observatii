// Doar citește: nowcast-pro.html din ramura interfeței, pe calculator și telefon, cu datele publicate
const { chromium } = require('playwright-core'), http = require('http'), fs = require('fs');
const log = (...a) => console.log('VN|', ...a), O = 'https://ionutbordeianu.github.io/harti-observatii/';
(async () => {
  http.createServer((q, r) => { try { r.setHeader('content-type', 'text/html; charset=utf-8'); r.end(fs.readFileSync('_ui/' + decodeURIComponent(q.url.split('?')[0].slice(1)))); } catch { r.statusCode = 404; r.end(); } }).listen(8099);
  const b = await chromium.launch({ executablePath: process.env.CHROME, args: ['--no-sandbox'] });
  for (const [nume, o] of [['calc', { viewport: { width: 1440, height: 900 } }], ['tel', { viewport: { width: 393, height: 852 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true }]]) {
    const cx = await b.newContext({ ...o, locale: 'ro-RO', timezoneId: 'Europe/Bucharest' }), pg = await cx.newPage();
    pg.on('pageerror', e => log(nume, 'EROARE', e.message)); pg.on('console', m => m.type() === 'error' && log(nume, 'consolă', m.text().slice(0, 200))); pg.on('requestfailed', r => log(nume, 'cerere căzută', r.url().slice(0, 140), r.failure()?.errorText));
    const poza = async (n, full) => { const x = (await pg.screenshot({ type: 'jpeg', quality: nume === 'calc' ? 72 : 62, fullPage: !!full })).toString('base64'); for (let i = 0; i < x.length; i += 8000) console.log('IMG|' + nume + '_' + n + '|' + x.slice(i, i + 8000)); };
    const stare = n => pg.evaluate(() => ({ st: document.getElementById('status').textContent, val: document.getElementById('value').textContent, loc: document.getElementById('place').textContent, or: document.getElementById('origin').textContent, poz: document.getElementById('position').textContent, sat: document.getElementById('satInfo').textContent, lat: document.documentElement.scrollWidth - innerWidth, inalt: document.documentElement.scrollHeight })).then(x => log(nume, n, JSON.stringify(x)));
    const gata = async () => { await pg.waitForFunction(() => !/Încarc/.test(document.getElementById('status').textContent), null, { timeout: 60000 }).catch(() => log(nume, 'încărcare peste 60 s')); await pg.waitForTimeout(700); };
    const mod = async t => { await pg.click(`#modes button:text-is("${t}")`); await gata(); };
    const t0 = Date.now(); await pg.goto('http://localhost:8099/nowcast-pro.html'); await gata(); log(nume, 'prima hartă după', Date.now() - t0, 'ms');
    await stare('ploaie'); await poza('1_ploaie');
    if (nume === 'tel') await poza('intreaga', true);
    await pg.evaluate(() => { const t = document.getElementById('time'); t.value = steps.indexOf(360); t.dispatchEvent(new Event('input')); }); await gata(); await stare('+360'); await poza('2_ploaie6h');
    await mod('Radar'); await stare('radar'); await poza('3_radar');
    await pg.selectOption('#overlay', 'ir'); await pg.waitForFunction(() => !/încarc/.test(document.getElementById('satInfo').textContent), null, { timeout: 45000 }).catch(() => 0); await pg.selectOption('#layout', 'split'); await pg.waitForTimeout(800); await stare('satelit'); await poza('4_compara');
    await pg.selectOption('#overlay', ''); await mod('Stații'); await stare('stații'); await poza('5_statii');
    await mod('Celule'); await stare('celule'); await poza('6_celule');
    await mod('Calitate'); await stare('calitate');
    if (nume === 'calc') {   // valorile, citite independent
      const js = async p => { const t = await (await fetch(O + p + '?v=' + Date.now())).text(); return JSON.parse(t.slice(t.indexOf('=') + 1).trim().replace(/;$/, '')); };
      const s = await js('data/stations.js'), h = Object.keys(s.h).sort().at(-1); log('chei ora', JSON.stringify(Object.keys(s.h[h]))); let dif = 0, n = 0, ex = [];
      const pag = await pg.evaluate(() => { const r = []; for (let i = 0; i < O.st.length; i++) { station(i); r.push([O.st[i][0], hr, ...[...document.querySelectorAll('#data .row b')].map(x => x.textContent.trim())]); } return r; });
      s.st.forEach((q, i) => ['t', 'pr', 'w', 'g', 'wd'].forEach((k, j) => { const v = s.h[h][k]?.[i], a = pag[i][2 + j]; n++; const ok = v == null ? a === 'lipsă' : parseFloat(a.replace('.', '').replace(',', '.')) === v; if (!ok) { dif++; ex.length < 5 && ex.push([q[1], k, v, a]); } })); log('stații: valori comparate', n, 'diferite', dif, JSON.stringify(ex), 'ora', h, pag[0][1]);
      const i = s.st.findIndex(x => x[0].endsWith('15310')); log('Galați sursă', JSON.stringify(['t', 'pr', 'w', 'g', 'wd'].map(k => [k, s.h[h][k]?.[i]])), 'pagină', JSON.stringify(pag[i]));
      log('geometrie:', JSON.stringify(await pg.evaluate(() => { const a = gridData, k = i => i; const out = []; for (const [la, lo] of [[45.4353, 28.008], [44.43, 26.1], [47.16, 27.59], [45.75, 21.23]]) { const j = Math.round(S.gj + (lo - S.center[1]) * S.kx) - a.c0, r = Math.round(S.gi - (la - S.center[0]) * S.ky) - a.r0; out.push([la, lo, r, j]); } return { out, bounds: S.bounds, gi: S.gi, gj: S.gj, w: a.w, h: a.h }; })));
    }
    await cx.close();
  }
  await b.close(); process.exit(0);
})().catch(e => { console.log('VN| CĂDERE', e.stack); process.exit(1); });
