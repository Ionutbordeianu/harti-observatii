// Doar citește: ce se vede pe telefon, pe paginile publicate, pentru ploaie și rafale; pozele ies în jurnal
const { chromium } = require('playwright-core'), O = 'https://ionutbordeianu.github.io/harti-observatii/';
(async () => {
  const b = await chromium.launch({ executablePath: process.env.CHROME, args: ['--no-sandbox', '--use-gl=swiftshader', '--enable-unsafe-swiftshader'] });
  const cx = await b.newContext({ viewport: { width: 393, height: 852 }, deviceScaleFactor: 1.5, isMobile: true, hasTouch: true, timezoneId: 'Europe/Bucharest', locale: 'ro-RO', userAgent: 'Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Mobile Safari/537.36' });
  const poza = async (pg, n) => { const x = (await pg.screenshot({ type: 'jpeg', quality: 45 })).toString('base64'); for (let i = 0; i < x.length; i += 8000) console.log('IMG|' + n + '|' + x.slice(i, i + 8000)); };
  let pg = await cx.newPage(); pg.on('pageerror', e => console.log('VT| eroare', e.message.slice(0, 200)));
  await pg.goto(O + 'index.html', { waitUntil: 'load' }); await pg.waitForTimeout(15000);
  console.log('VT| butoane:', JSON.stringify(await pg.evaluate(() => [...document.querySelectorAll('button')].map(x => x.innerText.trim()).filter(Boolean).slice(0, 60))));
  for (const [n, t] of [['ploaie1h', 'Precipitații 1 h'], ['rafala', 'Rafală'], ['rafalamax', 'Rafala max'], ['ploaie24', 'Precipitații 24']]) {
    const ok = await pg.evaluate(t => { const x = [...document.querySelectorAll('button,label,li,a,div')].filter(e => e.children.length < 3 && e.innerText && e.innerText.trim().startsWith(t)).sort((a, b) => a.innerText.length - b.innerText.length)[0]; if (!x) return null; (x.closest('button') || x).click(); return x.tagName + ' ' + x.innerText.trim().slice(0, 60); }, t); await pg.waitForTimeout(9000);
    console.log('VT|', n, 'apăsat:', ok, '| text:', JSON.stringify((await pg.evaluate(() => document.body.innerText)).replace(/\s+/g, ' ').slice(0, 900))); await poza(pg, n);
  }
  for (const [n, u, y] of [['portal', 'portal.html', 0], ['portal2', 'portal.html', 900], ['drumuri', 'drumuri.html', 0], ['viituri', 'inundatii.html', 0], ['radar', 'radar.html', 0]]) { pg = await cx.newPage(); await pg.goto(O + u, { waitUntil: 'load' }); await pg.waitForTimeout(14000); await pg.evaluate(y => scrollTo(0, y), y); await pg.waitForTimeout(1500); console.log('VT|', n, JSON.stringify((await pg.evaluate(() => document.body.innerText)).replace(/\s+/g, ' ').slice(0, 700))); await poza(pg, n); await pg.close(); }
  await b.close();
})().catch(e => { console.log('VT| EROARE', e.stack); process.exit(1); });
