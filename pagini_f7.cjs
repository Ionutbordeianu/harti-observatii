// Doar citește: paginile publicate, în Chrome, pe desktop și telefon, cu ALARO în formatul 7
const { chromium } = require('playwright-core'), S = 'https://ionutbordeianu.github.io/';
(async () => {
  const b = await chromium.launch({ executablePath: process.env.CHROME, args: ['--no-sandbox', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] }); let rau = 0;
  for (const [ecran, vp, mobil] of [['desktop', { width: 1366, height: 850 }, false], ['telefon', { width: 390, height: 844 }, true]]) {
    const c = await b.newContext({ viewport: vp, isMobile: mobil, hasTouch: mobil });
    const pg = await c.newPage(); let er = [], g404 = []; pg.on('pageerror', e => er.push(e.message.slice(0, 120))); pg.on('response', r => { if (r.status() >= 400 && r.url().startsWith(S)) g404.push(r.status() + ' ' + r.url().slice(S.length)); });
    await pg.goto(S + 'harti-meteo/?nc=' + Date.now(), { waitUntil: 'load' }); await pg.waitForTimeout(6000);
    const x = await pg.evaluate(`(async()=>{const o={run:RUN,format:META.format,rev:META.rev,cum:CUMR,pint:PINT.slice(0,2)};const md=f=>{let s=0;for(const v of f)s+=v;return +(s/f.length).toFixed(3)};const i=HOURS.indexOf(24);
      for(const N of [1,6,12,24,'tot'])for(const k of ['pr','sn','fz']){const a=await accumulate(i,k,N===1?PINT[i][1]-PINT[i][0]:N);o[k+N]=a.err||md(a.f)}
      await openMeteogram(28.03,45.44);o.mg=mgData?{ore:mgData.pr.length,total:+mgData.pr.reduce((a,b)=>a+b,0).toFixed(2),min:Math.min(...mgData.pr)}:document.getElementById('mgsub').textContent;let s=0;for(const h of HOURS){const d=await rawHour(h);if(d.rev!==META.rev)s++}o.rev_diferit=s;return o})()`).catch(e => ({ eroare: e.message.slice(0, 200) }));
    const ok = x.format === 7 && !x.cum && x.mg && x.mg.ore && x.rev_diferit === 0 && !er.length && !g404.length; rau += !ok; console.log('F7|', ok ? '✅' : '❌', 'harti-meteo,', ecran, JSON.stringify(x), 'erori', JSON.stringify(er), JSON.stringify(g404));
    const R = await pg.evaluate('(window.ALARO_RUNS||[]).map(r=>r.run)'); for (const r of R.slice(1, 3)) { er = []; await pg.goto(S + 'harti-meteo/?run=' + r, { waitUntil: 'load' }); await pg.waitForTimeout(3000); const y = await pg.evaluate(`(async()=>{await openMeteogram(28.03,45.44);return {run:RUN,format:META.format,cum:CUMR,mg:mgData?+mgData.pr.reduce((a,b)=>a+b,0).toFixed(2):document.getElementById('mgsub').textContent}})()`).catch(e => ({ eroare: e.message.slice(0, 200) })); const k = y.run === r && typeof y.mg === 'number' && !er.length; rau += !k; console.log('F7|', k ? '✅' : '❌', 'istoric,', ecran, JSON.stringify(y), JSON.stringify(er)); }
    for (const p of ['meteograma.html', 'meteograme.html', 'aplicatie/', 'drumuri.html', 'radar.html', 'evaluare.html']) { er = []; g404 = []; await pg.goto(S + 'harti-observatii/' + p + '?nc=' + Date.now(), { waitUntil: 'load' }); await pg.waitForTimeout(9000); const t = await pg.evaluate('document.body.innerText'); const al = /ALARO/.test(t), pub = /publicată din nou între timp/.test(t); const k = !er.length && !pub; rau += !k; console.log('F7|', k ? '✅' : '❌', p, ecran, 'pomenește ALARO', al, 'erori', JSON.stringify(er), JSON.stringify(g404.slice(0, 4))); }
    await c.close();
  }
  await b.close(); console.log('F7| REZULTAT PAGINI:', rau ? 'PICĂ ' + rau : 'TOTUL TRECE'); process.exit(rau ? 1 : 0);
})().catch(e => { console.log('F7| EROARE', e.message); process.exit(1); });
