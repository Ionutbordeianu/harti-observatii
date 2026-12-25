// Doar citește: ALARO în cele două pagini de meteograme, la deschidere și în fila „modele” (det)
const { chromium } = require('playwright-core'), S = 'https://ionutbordeianu.github.io/';
(async () => {
  const b = await chromium.launch({ executablePath: process.env.CHROME, args: ['--no-sandbox'] });
  for (const p of ['meteograma.html', 'meteograme.html']) {
    const pg = await b.newPage(); let c = []; pg.on('response', r => { if (r.url().includes('/harti-meteo/')) c.push(r.status() + ' ' + r.url().split('/harti-meteo/')[1]); else if (r.status() >= 400) console.log('MAX| răspuns', r.status(), r.url().slice(0, 200)); });
    await pg.goto(S + 'harti-observatii/' + p, { waitUntil: 'load' });
    for (const s of [9, 21]) { await pg.waitForTimeout(s * 1000); console.log('MAX|', p, 'după încă', s, 's: cereri ALARO', JSON.stringify(c), '„ALARO” în text:', /ALARO/.test(await pg.evaluate('document.body.innerText'))); }
    if (p === 'meteograme.html') { c = []; console.log('MAX| filele:', JSON.stringify(await pg.evaluate(`[...document.querySelectorAll('#tabs button')].map(b=>[b.dataset.t,b.textContent,b.getAttribute('aria-pressed')])`))); await pg.click('#tabs button[data-t=det]'); await pg.waitForTimeout(25000);
      console.log('MAX| după alegerea filei „det”:', JSON.stringify(c), JSON.stringify((await pg.evaluate('document.querySelector("#info").innerText')).slice(0, 600))); console.log('MAX| seria ALARO:', JSON.stringify(await pg.evaluate(`(()=>{const r=(DATA.det||[]).find(x=>x.m.id==='alaro');if(!r||!r.j)return r&&r.err;const h=r.j.hourly||r.j;return {ore:h.time.length,total:+h.precipitation.reduce((a,b)=>a+(b||0),0).toFixed(2)}})()`))); }
    await pg.close();
  }
  await b.close();
})().catch(e => { console.log('MAX| EROARE', e.message); process.exit(1); });
