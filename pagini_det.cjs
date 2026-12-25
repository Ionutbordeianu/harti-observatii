// Doar citește: ALARO în fila „Modele deterministe” din meteograme.html
const { chromium } = require('playwright-core'), S = 'https://ionutbordeianu.github.io/';
(async () => {
  const b = await chromium.launch({ executablePath: process.env.CHROME, args: ['--no-sandbox'] }); const pg = await b.newPage(); const c = {}; pg.on('response', r => { const h = new URL(r.url()); if (r.status() >= 400 || h.pathname.includes('/harti-meteo/')) console.log('MAX| ' + r.status(), r.url().slice(0, 170)); const k = h.host + ' ' + r.status(); c[k] = (c[k] || 0) + 1; }); pg.on('requestfailed', r => console.log('MAX| eșuat', r.url().slice(0, 120), r.failure().errorText));
  await pg.goto(S + 'harti-observatii/meteograme.html', { waitUntil: 'load' }); await pg.waitForTimeout(5000); await pg.click('#tabs button[data-t=det]');
  for (let i = 1; i <= 12; i++) { await pg.waitForTimeout(10000); const t = await pg.evaluate('document.querySelector("#info").innerText'); if (!/Se încarcă/.test(t) || i % 4 === 0) console.log('MAX| după', i * 10, 's:', t.slice(0, 700)); if (!/Se încarcă/.test(t)) break; }
  console.log('MAX| răspunsuri', JSON.stringify(c)); console.log('MAX| seria ALARO din pagină:', JSON.stringify(await pg.evaluate(`(async()=>{const x=await siteDet('harti-meteo');const h=x.j.hourly;return {ore:h.time.length,total:+h.precipitation.reduce((a,b)=>a+(b||0),0).toFixed(2),max:Math.max(...h.precipitation.map(z=>z||0))}})()`))); await b.close();
})().catch(e => { console.log('MAX| EROARE', e.message); process.exit(1); });
