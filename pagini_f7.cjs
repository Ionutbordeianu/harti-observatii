// Doar citește: ce fișiere ALARO cer meteogramele și ce serie rezultă, față de zona publicată
const { chromium } = require('playwright-core'), S = 'https://ionutbordeianu.github.io/';
(async () => {
  const b = await chromium.launch({ executablePath: process.env.CHROME, args: ['--no-sandbox'] });
  for (const p of ['meteograma.html', 'meteograme.html', 'aplicatie/']) {
    const pg = await b.newPage(); const c = [], er = []; pg.on('response', r => { if (r.url().includes('/harti-meteo/')) c.push(r.status() + ' ' + r.url().split('/harti-meteo/')[1]); }); pg.on('pageerror', e => er.push(e.message)); pg.on('console', m => { if (['error', 'warning'].includes(m.type())) er.push(m.text().slice(0, 160)); });
    await pg.goto(S + 'harti-observatii/' + p + '?nc=' + Date.now(), { waitUntil: 'load' }); await pg.waitForTimeout(25000);
    const t = await pg.evaluate('document.body.innerText'); console.log('F7|', p, 'cereri ALARO', JSON.stringify(c), 'erori', JSON.stringify(er.slice(0, 4))); console.log('F7|    text:', JSON.stringify(t.split('\n').filter(l => /alaro|publicată din nou|indisponibil|nu poate|lips/i.test(l)).slice(0, 8)).slice(0, 700)); 
    const o = await pg.evaluate(`(async()=>{const f=typeof siteDet==='function'?siteDet:null;if(!f)return 'fără siteDet';const x=await f('harti-meteo');const h=x.h||x;return {n:h.time.length,total:+h.precipitation.reduce((a,b)=>a+(b||0),0).toFixed(2),max:Math.max(...h.precipitation.map(z=>z||0)),run:x.run,min:Math.min(...h.precipitation.map(z=>z||0)),loc:typeof LOC!=='undefined'?LOC:null}})()`).catch(e => e.message.slice(0, 200)); console.log('F7|    seria ALARO:', JSON.stringify(o)); await pg.close();
  }
  await b.close();
})().catch(e => { console.log('F7| EROARE', e.message); process.exit(1); });
