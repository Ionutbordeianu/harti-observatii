// Test de regresie izolat. Nu contactează și nu modifică producția.
// node tests/nowcast-pro-ui.cjs (Playwright + Chromium; CHROME opțional)
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const zlib = require('node:zlib');
const source = fs.readFileSync(path.join(__dirname,'..','nowcast-pro.html'));
const root = 'https://ionutbordeianu.github.io/harti-observatii/';
const base = '2026-12-27T06:', times = ['35','40','45'].map(x=>base+x+'Z');
const frames = times.map((t,i)=>({t,key:'2026122706'+['35','40','45'][i]}));
const fixtureGeometry={frames,center:[45.4353,28.008],gi:1,gj:1,kx:78.115,ky:110.57};
const cell={id:'TEST-A',lat:45.4353,lon:28.008,area:25,zmax:47.5,vil:12.3,et:6.5,mesh:8.2,poh:44,wg:65,kmh:20,dir:null,contur:[[28,45.43],[28.03,45.43],[28.03,45.45],[28,45.43]],hist:[[times[0],45.43,28,40],[times[1],45.44,28.005,44.5],[times[2],45.4353,28.008,47.5]],fc:[[15,45.45,28.03,5],[30,45.47,28.05,9]]};
const other={...cell,id:'TEST-B',zmax:32,lat:45.6,lon:28.3,hist:[],fc:[]};
const forecast = {issue:times[0],key:frames[0].key,leads:[10,20,30,360,480],w:{}};
const metadata = {
 'radar/frames.js':fixtureGeometry,'radar/mg_index.js':forecast,
 'data/stations.js':{st:[['15310','Galați',28.008,45.4353,0]],h:{'2026-12-27T06':{t:[-.5],pr:[.1],w:[10],g:[15],wd:[null]}}},
 'radar/harta_ro.js':{judete:{features:[]},loc:[]},
 'radar/avertizari.js':{w:[],updated:times[2]},
 'instabilitate/index.js':{issue:times[0],calibrat:{furtuna:true,grindina:false,vijelie:false}}
};
function binary(fields){
 const entries=Object.entries(fields),h=Buffer.from(JSON.stringify({w:3,h:3,c0:0,r0:0,f:entries.map(([k,[scale]])=>[k,scale])}));
 const b=Buffer.alloc(8+h.length+18*entries.length);b.write('RGD1');b.writeUInt32LE(h.length,4);h.copy(b,8);
 let off=8+h.length;for(const [, [, values]] of entries)for(const v of values){b.writeInt16LE(v,off);off+=2}
 return zlib.gzipSync(b);
}
const radar = frames.map((f,i)=>binary({dbz:[2,[20,21,22,23,80+i*4,-32767,26,27,28]],cls:[1,[3,3,3,3,3,3,0,3,3]]}));
const mg = binary(Object.fromEntries(forecast.leads.map((lead,i)=>['f'+lead,[100,[0,9,10,20,10+i*20,-32767,50,100,200]]])));
const png=Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGP4//9/AwAJfAN+TrsbXQAAAABJRU5ErkJggg==','base64');
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 const server=http.createServer((q,r)=>{r.writeHead(200,{'Content-Type':'text/html; charset=utf-8'});r.end(source)});
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 const browser=await chromium.launch({executablePath:process.env.CHROME||undefined,args:['--no-sandbox']});
 try{
 for(const [name,opts] of [['desktop',{viewport:{width:1440,height:900}}],['mobil',{viewport:{width:393,height:852},deviceScaleFactor:2,isMobile:true,hasTouch:true}]]){
  const cx=await browser.newContext({...opts,locale:'ro-RO',timezoneId:'Europe/Bucharest'});
  let cellCase='empty',errors=[],satelliteTime=times[2];
  await cx.route(root+'**',async route=>{
   const f=new URL(route.request().url()).pathname.split('/harti-observatii/')[1];
   if(f==='radar/celule.js'){
    if(cellCase==='missing')return route.fulfill({status:404});
    return route.fulfill({body:'const CELULE='+JSON.stringify({t:times[2],cells:cellCase==='active'?[cell,other]:[]})+';'});
   }
   if(f in metadata)return route.fulfill({body:'const DATA='+JSON.stringify(metadata[f])+';'});
   if(f==='radar/mg_ultima.dat')return route.fulfill({body:mg,contentType:'application/octet-stream'});
   const i=frames.findIndex(x=>f===`radar/${x.key}_C.dat`);
   if(i>=0){await sleep(100);return route.fulfill({body:radar[i],contentType:'application/octet-stream'})}
   return route.fulfill({status:404});
  });
  await cx.route('https://view.eumetsat.int/**',route=>{
   if(route.request().url().includes('GetCapabilities'))return route.fulfill({body:'<WMS_Capabilities><Dimension name="time">'+satelliteTime+'</Dimension></WMS_Capabilities>',contentType:'application/xml'});
   return route.fulfill({body:png,contentType:'image/png'});
  });
  const pg=await cx.newPage();pg.on('pageerror',e=>errors.push(e.message));
  const ready=()=>pg.waitForFunction(()=>document.getElementById('status').textContent==='Date publicate');
  const select=async name=>{await pg.getByRole('button',{name,exact:true}).click();await ready()};
  const text=id=>pg.locator('#'+id).textContent();
  const open=async()=>{await pg.goto('http://127.0.0.1:'+server.address().port);await ready()};
  const slide=async i=>{await pg.locator('#time').evaluate((e,i)=>{e.value=i;e.dispatchEvent(new Event('input'))},i);await ready()};
  const overflow=async()=>assert.equal(await pg.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0);
  await open();await select('Celule');
  for(const id of ['value','mobileVal','details'])assert.match(await text(id),/Nicio celulă detectată/);
  assert.equal(await pg.locator('#cell').isDisabled(),true);await overflow();
  cellCase='missing';await open();await pg.getByRole('button',{name:'Celule',exact:true}).click();
  assert.match(await text('value'),/Date lipsă/);assert.match(await text('details'),/Date lipsă/);assert.equal(await text('status'),'Date lipsă');
  cellCase='active';await open();await select('Celule');
  assert.match(await text('value'),/47,5 dBZ/);assert.match(await text('details'),/8,2 mm/);
  assert.match(await text('details'),/Direcție spre\s*lipsă/);
  assert.equal(await pg.locator('#chart button').count(),3);
  assert.match(await text('chartTitle'),/reflectivitate observată/);
  assert.match(await text('details'),/Rază de incertitudine \+30 min\s*9 km/);
  await pg.selectOption('#cell','1');await ready();assert.match(await text('value'),/32 dBZ/);assert.equal(await pg.locator('#chartbox').isHidden(),true);
  await pg.selectOption('#cell','0');await ready();await overflow();
  if(process.env.NOWCAST_SCREENSHOTS){
   await pg.evaluate(()=>{const el=document.createElement('div');el.textContent='TEST SINTETIC — celulă fictivă, nu observație meteo';el.style.cssText='position:fixed;left:0;right:0;bottom:0;padding:8px;background:#a85510;color:white;text-align:center;z-index:9999';document.body.append(el)});
   await pg.screenshot({path:path.join(process.env.NOWCAST_SCREENSHOTS,'NOWCAST_Celula_activa_TEST_'+name+'.jpg'),type:'jpeg',quality:90,fullPage:true});
   await pg.getByText('TEST SINTETIC — celulă fictivă, nu observație meteo').evaluate(e=>e.remove());
  }
  await select('Stații');assert.match(await text('value'),/-0,5 °C/);
  const c=await pg.evaluate(()=>[-1,-.5,0,.5,1].map(x=>JSON.stringify(colorRGB(x,4))));
  assert.equal(new Set(c).size,5);assert.match(await text('legend'),/−10/);
  await select('Ploaie 0–8 h');
  const rain=await pg.evaluate(()=>({zero:colorRGB(0,1),below:colorRGB(.09,1),threshold:colorRGB(.1,1),alpha:[...img.getContext('2d').getImageData(0,0,3,1).data].filter((v,i)=>i%4===3)}));
  assert.equal(rain.zero,null);assert.equal(rain.below,null);assert.ok(rain.threshold);assert.deepEqual(rain.alpha,[0,0,221]);
  assert.match(await text('legend'),/0,1/);assert.match(await text('value'),/0,1 mm\/h/);
  await slide(3);assert.match(await text('value'),/0,7 mm\/h/);assert.match(await text('position'),/\+360 min/);
  // Animația prognozei: așteaptă o schimbare efectivă a termenului și rasterului, apoi verifică pauza.
  await pg.click('#play');await pg.waitForFunction(()=>+$('time').value!==3&&$('status').textContent==='Date publicate');await pg.click('#play');
  const pausedForecast=await pg.inputValue('#time');await pg.waitForTimeout(1000);assert.equal(await pg.inputValue('#time'),pausedForecast);
  await select('Radar');assert.match(await text('value'),/44 dBZ/);
  assert.equal(await pg.evaluate(()=>new Set(Array.from({length:161},(_,i)=>JSON.stringify(colorRGB(i/2-10,0)))).size),161);
  assert.equal(await pg.locator('#plus svg').count(),1);assert.equal(await pg.locator('#expand svg').count(),1);
  await pg.click('#plus');assert.equal(await pg.evaluate(()=>zoom),1.6);await pg.click('#minus');assert.equal(await pg.evaluate(()=>zoom),1);
  await pg.click('#expand');await pg.waitForFunction(()=>document.fullscreenElement?.id==='geo');assert.match(await pg.locator('#expand').getAttribute('aria-label'),/Ieși/);await pg.click('#expand');await pg.waitForFunction(()=>!document.fullscreenElement);
  await pg.selectOption('#overlay','ir');
  await pg.waitForFunction(()=>document.getElementById('satInfo').textContent.includes('SINCRONĂ ca oră'));
  assert.equal(await pg.locator('#satState').getAttribute('data-sync'),'yes');
  await pg.selectOption('#layout','split');
  await slide(1);assert.match(await text('satInfo'),/NESINCRONĂ.*5 min diferență/);assert.match(await text('satState'),/06:40 UTC.*06:45 UTC/);
  // Animația radarului: pornește din cadrul anterior; trece și prin ultimul, apoi prin primul, cu valoare și oră corecte.
  await pg.click('#play');await pg.waitForFunction(()=>+$('time').value===2&&$('status').textContent==='Date publicate');
  assert.match(await text('value'),/44 dBZ/);assert.equal(await pg.locator('#satState').getAttribute('data-sync'),'yes');
  await pg.waitForFunction(()=>+$('time').value===0&&$('status').textContent==='Date publicate');
  assert.match(await text('value'),/40 dBZ/);assert.match(await text('satInfo'),/NESINCRONĂ.*10 min diferență/);
  await pg.click('#play');const paused=await pg.inputValue('#time');await pg.waitForTimeout(1000);assert.equal(await pg.inputValue('#time'),paused);
  await select('Stații');assert.equal(await pg.locator('#scrub').isHidden(),true);assert.equal(await pg.locator('#satState').getAttribute('data-sync'),'no');
  await pg.selectOption('#overlay','');assert.equal(await pg.locator('#satState').isHidden(),true);await overflow();assert.deepEqual(errors,[]);
  console.log(name+': OK — celule 0/lipsă/active, praguri, dBZ, simboluri, sincronizare, animații radar și prognoză, fără depășire orizontală sau erori JS');
  await cx.close();
 }
 }finally{await browser.close();server.close()}
})().catch(e=>{console.error(e);process.exit(1)});
