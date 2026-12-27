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
 'radar/harta_ro.js':{judete:{features:[]},loc:[[28.008,45.4353,'Galați',305805,'m'],[27.9595,45.2652,'Brăila',212986,'m'],[27.7849,45.6474,'Pechea',11435,'c'],[27.727,45.502,'Piscu',4955,'c'],[22.876,47.7928,'Satu Mare',102411,'m'],[27.6014,47.1585,'Iași',357192,'m'],[21.2087,45.7489,'Timișoara',333613,'m'],[28.6348,44.1598,'Constanța',319168,'m']]},
 'radar/avertizari.js':{w:[],updated:times[2]},
 'instabilitate/index.js':{issue:times[0],calibrat:{furtuna:true,grindina:false,vijelie:false}}
};
function binary(fields){
 const entries=Object.entries(fields),h=Buffer.from(JSON.stringify({w:3,h:3,c0:0,r0:0,f:entries.map(([k,[scale]])=>[k,scale])}));
 const b=Buffer.alloc(8+h.length+18*entries.length);b.write('RGD1');b.writeUInt32LE(h.length,4);h.copy(b,8);
 let off=8+h.length;for(const [, [, values]] of entries)for(const v of values){b.writeInt16LE(v,off);off+=2}
 return zlib.gzipSync(b);
}
const radar = frames.map((f,i)=>binary({dbz:[2,[20,21,22,23,80+i*4,-32767,-32768,27,28]],cls:[1,[0,1,2,3,3,3,0,3,3]]}));
function forecastGrid(f,updated=false){
 const fields=Object.fromEntries(f.leads.map((lead,i)=>['f'+lead,[100,[0,9,10,20,updated?120:10+i*20,-32767,50,100,200]]]));
 for(const lead of [60,180,360,480])fields['a'+lead]=[10,[0,1,2,3,10,15,20,30,40]];
 for(let lead=30;lead<=480;lead+=30)fields['q'+lead]=[100,[0,1,2,3,10,15,20,30,40]];
 return binary(fields);
}
const mg = forecastGrid(forecast);
const newForecast={...forecast,issue:times[2],key:frames[2].key};
const newMg=forecastGrid(newForecast,true);
const png=Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGP4//9/AwAJfAN+TrsbXQAAAABJRU5ErkJggg==','base64');
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 const server=http.createServer((q,r)=>{r.writeHead(200,{'Content-Type':'text/html; charset=utf-8'});r.end(source)});
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 const browser=await chromium.launch({executablePath:process.env.CHROME||undefined,args:['--no-sandbox']});
 try{
 for(const [name,opts] of [['desktop',{viewport:{width:1440,height:900}}],['mobil',{viewport:{width:393,height:852},deviceScaleFactor:2,isMobile:true,hasTouch:true}]]){
  const cx=await browser.newContext({...opts,locale:'ro-RO',timezoneId:'Europe/Bucharest'});
  let cellCase='empty',errors=[],satelliteTime=times[2],newEmission=false,failMetadata=false,metaRequests=0,stationRequests=0,mapRequests=0,extraFrames=[];
  const radarFailures=new Set(),frameRequests={};
  await cx.route(root+'**',async route=>{
   const f=new URL(route.request().url()).pathname.split('/harti-observatii/')[1];
   if(f==='radar/celule.js'){
    if(cellCase==='missing')return route.fulfill({status:404});
    return route.fulfill({body:'const CELULE='+JSON.stringify({t:times[2],cells:cellCase==='active'?[cell,other]:[]})+';'});
   }
   if(f==='radar/frames.js'){
    metaRequests++;if(failMetadata)return route.fulfill({status:503});
    return route.fulfill({body:'const DATA='+JSON.stringify({...fixtureGeometry,frames:[...extraFrames,...frames].sort((a,b)=>a.t.localeCompare(b.t))})+';'});
   }
   if(f==='data/stations.js')stationRequests++;
   if(f==='radar/harta_ro.js')mapRequests++;
   if(f==='radar/mg_index.js')return route.fulfill({body:'const DATA='+JSON.stringify(newEmission?newForecast:forecast)+';'});
   if(f in metadata)return route.fulfill({body:'const DATA='+JSON.stringify(metadata[f])+';'});
   if(f==='radar/mg_ultima.dat')return route.fulfill({body:newEmission?newMg:mg,contentType:'application/octet-stream'});
   if(extraFrames.some(x=>f===`radar/${x.key}_C.dat`))return route.fulfill({body:radar[0],contentType:'application/octet-stream'});
   const i=frames.findIndex(x=>f===`radar/${x.key}_C.dat`);
   if(i>=0){frameRequests[i]=(frameRequests[i]||0)+1;await sleep(180);if(radarFailures.has(i))return route.fulfill({status:404});return route.fulfill({body:radar[i],contentType:'application/octet-stream'})}
   return route.fulfill({status:404});
  });
  await cx.route('https://view.eumetsat.int/**',route=>{
   if(route.request().url().includes('GetCapabilities'))return route.fulfill({body:'<WMS_Capabilities><Dimension name="time">'+satelliteTime+'</Dimension></WMS_Capabilities>',contentType:'application/xml'});
   return route.fulfill({body:png,contentType:'image/png'});
  });
  const pg=await cx.newPage();pg.on('pageerror',e=>errors.push(e.message));
  await pg.clock.setFixedTime(new Date(times[2]));
  const ready=()=>pg.waitForFunction(()=>document.getElementById('status').textContent==='Date publicate');
  const settled=()=>pg.waitForFunction(()=>!/Încarc/.test($('status').textContent));
  const select=async name=>{await pg.getByRole('button',{name,exact:true}).click();await ready()};
  const text=id=>pg.locator('#'+id).textContent();
  const findPlace=async (q,n)=>{
   await pg.click('#localities');await pg.fill('#localityQuery',q);
   await pg.locator('#localityResults button').filter({has:pg.getByText(n,{exact:true})}).first().click();
  };
  const open=async()=>{await pg.goto('http://127.0.0.1:'+server.address().port);await settled()};
  const slide=async i=>{await pg.locator('#time').evaluate((e,i)=>{e.value=i;e.dispatchEvent(new Event('input'))},i);await ready()};
  const overflow=async()=>assert.equal(await pg.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0);
  await open();
  // Zoomul inițial este național; alegerea altui strat păstrează zona și nivelul.
  await pg.click('#plus');assert.deepEqual(await pg.evaluate(()=>center),await pg.evaluate(()=>national));
  await pg.click('#country');
  for(const [q,n] of [['satu mare','Satu Mare'],['iasi','Iași'],['timisoara','Timișoara'],['constanta','Constanța']]){
   await findPlace(q,n);
   const v=await pg.evaluate(()=>({center:[...center],zoom,point:[...point],name:$('place').textContent}));
   assert.equal(v.name,n);assert.deepEqual(v.center,v.point);assert.ok(v.zoom>=4);
   for(const layer of ['Radar','Ploaie 0–8 h','Stații','Celule','Radar']){
    await select(layer);assert.deepEqual(await pg.evaluate(()=>[...center]),v.center);assert.equal(await pg.evaluate(()=>zoom),v.zoom);
   }
   assert.equal(await text('place'),n);
  }
  // Contururi: selecție separată, redare pe canvas, memorare și păstrare între produse.
  const key='meteo.map.contours.v1',blackCyan={country:'#000000',county:'#00cfe8'};
  await pg.click('#borderStyle');await pg.selectOption('#boundaryPreset','black-cyan');
  await pg.check('#rememberBoundaries');await pg.click('#applyBoundaries');
  assert.deepEqual(await pg.evaluate(()=>boundaryStyle),blackCyan);
  assert.deepEqual(await pg.evaluate(k=>JSON.parse(localStorage.getItem(k)),key),blackCyan);
  for(const layer of ['Radar','Ploaie 0–8 h','Stații','Celule','Radar']){
   await select(layer);assert.deepEqual(await pg.evaluate(()=>boundaryStyle),blackCyan);
  }
  await pg.selectOption('#overlay','ir');await pg.waitForFunction(()=>!!sat);
  const strokes=await pg.evaluate(()=>{const a=[],fn=CanvasRenderingContext2D.prototype.stroke;try{CanvasRenderingContext2D.prototype.stroke=function(...args){a.push(this.strokeStyle);return fn.apply(this,args)};draw();return a}finally{CanvasRenderingContext2D.prototype.stroke=fn}});
  assert.ok(strokes.includes('#000000'));assert.ok(strokes.includes('#00cfe8'));
  await pg.selectOption('#overlay','');await pg.click('#borderStyle');
  await pg.fill('#countryColor','#123456');await pg.fill('#countyColor','#a1b2c3');
  await pg.click('#applyBoundaries');await open();
  assert.deepEqual(await pg.evaluate(()=>boundaryStyle),{country:'#123456',county:'#a1b2c3'});
  await pg.click('#borderStyle');assert.equal(await pg.locator('#rememberBoundaries').isChecked(),true);
  assert.equal(await pg.inputValue('#boundaryPreset'),'custom');
  await pg.click('#resetBoundaries');await pg.uncheck('#rememberBoundaries');
  await pg.click('#applyBoundaries');assert.equal(await pg.evaluate(k=>localStorage.getItem(k),key),null);
  await open();assert.deepEqual(await pg.evaluate(()=>boundaryStyle),{country:'#425f71',county:'#8b9ba4'});
  await pg.click('#country');await findPlace('galati','Galați');await pg.click('#country');
  await select('Celule');
  for(const id of ['value','mobileVal','details'])assert.match(await text(id),/Nicio celulă detectată/);
  assert.equal(await pg.locator('#cell').isDisabled(),true);await overflow();
  cellCase='missing';await open();await pg.getByRole('button',{name:'Celule',exact:true}).click();
  assert.match(await text('value'),/Date lipsă/);assert.match(await text('details'),/Date lipsă/);assert.equal(await text('status'),'Date lipsă');
  cellCase='active';await open();await select('Celule');
  assert.match(await text('value'),/47,5 dBZ/);assert.match(await text('details'),/8,2 mm/);
  assert.match(await text('details'),/Direcție spre\s*stă pe loc/);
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
  assert.equal(rain.zero,null);assert.deepEqual(rain.below,[133,204,250]);assert.deepEqual(rain.threshold,[133,204,250]);assert.deepEqual(rain.alpha,[0,102,102]);
  assert.match(await text('legend'),/0,055/);assert.match(await text('value'),/0,1 mm\/h/);
  await slide(3);assert.match(await text('value'),/0,7 mm\/h/);assert.match(await text('position'),/\+360 min/);
  // Animația prognozei: așteaptă o schimbare efectivă a termenului și rasterului, apoi verifică pauza.
  await pg.click('#play');await pg.waitForFunction(()=>+$('time').value!==3&&$('status').textContent==='Date publicate');await pg.click('#play');
  const pausedForecast=await pg.inputValue('#time');await pg.waitForTimeout(1000);assert.equal(await pg.inputValue('#time'),pausedForecast);
  await select('Cumul');await slide(0);assert.match(await text('legend'),/0,055/);
  await slide(1);assert.match(await text('legend'),/2,5/);assert.doesNotMatch(await text('legend'),/0,055/);
  await select('Radar');assert.match(await text('value'),/44 dBZ/);
  // B1: stări distincte la citirea punctului, transparență pentru toate cele trei.
  const pixels=await pg.evaluate(()=>{const v=[];for(let i=0;i<9;i++){
   choose([S.center[1]+(i%3-S.gj)/S.kx,S.center[0]-(Math.floor(i/3)-S.gi)/S.ky],'TEST');
   v.push([$('value').textContent,$('mobileVal').textContent]);
  }choose(home,'Galați');return {v,alpha:[...img.getContext('2d').getImageData(0,0,3,3).data].filter((v,i)=>i%4===3)}});
  assert.deepEqual(pixels.v.map(x=>x[0]),['fără ecou','ecou nemeteorologic, exclus','ecou nemeteorologic, exclus','11,5 dBZ','44 dBZ','fără ecou','lipsă','13,5 dBZ','14 dBZ']);
  assert.ok(pixels.v.every(([a,b])=>a===b));assert.deepEqual(pixels.alpha,[0,0,0,221,221,0,0,221,221]);
  assert.equal(await pg.evaluate(()=>new Set(Array.from({length:161},(_,i)=>JSON.stringify(colorRGB(i/2-10,0)))).size),161);
  assert.equal(await pg.locator('#plus svg').count(),1);assert.equal(await pg.locator('#expand svg').count(),1);
  // N3: state at overview and zoom; real browser touch scroll is tested below.
  assert.equal(await pg.locator('#map').evaluate(e=>getComputedStyle(e).touchAction),'pan-y');
  await pg.click('#plus');assert.equal(await pg.evaluate(()=>zoom),1.6);
  assert.equal(await pg.locator('#map').evaluate(e=>getComputedStyle(e).touchAction),'none');
  await pg.click('#minus');assert.equal(await pg.evaluate(()=>zoom),1);
  assert.equal(await pg.locator('#map').evaluate(e=>getComputedStyle(e).touchAction),'pan-y');
  if(opts.hasTouch){
   await pg.evaluate(()=>scrollTo(0,0));const before=await pg.evaluate(()=>scrollY);
   const b=await pg.locator('#map').boundingBox(),x=Math.round(b.x+b.width/2),y=Math.round(Math.min(b.y+b.height-30,opts.viewport.height-40));
   assert.ok(y-130>b.y);
   const dev=await cx.newCDPSession(pg);
   await dev.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x,y,id:1}]});
   for(let i=1;i<=12;i++){await dev.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{x,y:y-i*11,id:1}]});await sleep(20)}
   await dev.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});
   await pg.waitForFunction(y=>scrollY>y,before);await dev.detach();await pg.evaluate(()=>scrollTo(0,0));
  }
  // R12: pan repeatedly beyond the bounds; chosen point must remain unchanged.
  const pan=await pg.evaluate(()=>{const pt=[...point];zoom=6;center=[25,45.5];draw();for(let i=0;i<60;i++)zoomAt(1,[300,200],[0,0]);return {center:[...center],pt,same:String(pt)===String(point)}});
  assert.ok(pan.center[0]<=29.687&&pan.center[1]>=43.6207);assert.equal(pan.same,true);await pg.click('#country');
  // Navigare: ancorare zoom, deplasare și revenire la România, fără schimbarea pixelului ales.
  const overview=await pg.evaluate(()=>visiblePlaceLabels.map(l=>l.name??l.n??l.label));assert.ok(!overview.includes('Piscu'));
  await findPlace('galati','Galați');assert.equal(await pg.evaluate(()=>zoom),4);
  const nav=await pg.evaluate(()=>{
   const x=$('map').clientWidth*.55,y=$('map').clientHeight*.54,a=reverse(x,y),selectedPoint=[...point];
   zoomAt(1.6,[x,y]);const b=reverse(x,y),before=[...center];zoomAt(1,[x,y],[x+40,y+25]);
   return {anchor:Math.hypot(a[0]-b[0],a[1]-b[1]),moved:center[0]<before[0]&&center[1]>before[1],samePoint:JSON.stringify(point)===JSON.stringify(selectedPoint),smooth:$('map').getContext('2d').imageSmoothingEnabled};
  });
  assert.ok(nav.anchor<1e-8);assert.ok(nav.moved);assert.ok(nav.samePoint);assert.equal(nav.smooth,false);
  await findPlace('galati','Galați');await pg.click('#plus');await pg.click('#plus');
  const localNames=await pg.evaluate(()=>visiblePlaceLabels);
  assert.ok(localNames.some(l=>l.pop<30000));assert.ok(localNames.some(l=>l.name==='Galați'));
  for(let i=0;i<localNames.length;i++)for(let j=i+1;j<localNames.length;j++){
   const a=localNames[i],b=localNames[j];assert.ok(!(a.left<b.right&&a.right>b.left&&a.top<b.bottom&&a.bottom>b.top));
  }
  await pg.click('#country');assert.equal(await pg.evaluate(()=>zoom),1);assert.deepEqual(await pg.evaluate(()=>center),await pg.evaluate(()=>national));
  assert.match(await text('value'),/44 dBZ/);
  await pg.click('#expand');await pg.waitForFunction(()=>document.fullscreenElement?.id==='geo'&&$('expand').getAttribute('aria-label')==='Ieși din ecran complet');await pg.click('#expand');await pg.waitForFunction(()=>!document.fullscreenElement&&$('expand').getAttribute('aria-label')==='Ecran complet');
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
  // B3: a doua și a treia parcurgere fără niciun nou transfer.
  const downloaded={...frameRequests};
  for(let loop=0;loop<2;loop++)for(let i=0;i<3;i++)await slide(i);
  assert.deepEqual(frameRequests,downloaded);
  assert.deepEqual(await pg.evaluate(()=>({n:radarFrames.size,b:radarCacheBytes,sum:[...radarFrames.values()].reduce((s,a)=>s+a.byteLength,0)})),{n:3,b:radar.reduce((s,b)=>s+b.length,0),sum:radar.reduce((s,b)=>s+b.length,0)});
  await select('Stații');assert.equal(await pg.locator('#scrub').isHidden(),true);assert.equal(await pg.locator('#satState').getAttribute('data-sync'),'no');
  await pg.selectOption('#overlay','');assert.equal(await pg.locator('#satState').isHidden(),true);await overflow();assert.deepEqual(errors,[]);
  // B4: aceeași oră nu este suficientă dacă radarul lipsește ori se încarcă.
  radarFailures.add(2);await open();await pg.getByRole('button',{name:'Radar',exact:true}).click();await settled();
  await pg.selectOption('#overlay','ir');await pg.waitForFunction(()=>!!sat);
  assert.equal(await pg.locator('#satState').getAttribute('data-sync'),'no');assert.match(await text('satState'),/radar neîncărcat/);assert.match(await text('status'),/Grilă lipsă/);
  radarFailures.delete(2);await pg.evaluate(()=>{show()});
  assert.equal(await pg.locator('#satState').getAttribute('data-sync'),'no');
  await ready();assert.equal(await pg.locator('#satState').getAttribute('data-sync'),'yes');
  // B3: limită de octeți și de intrări, inclusiv cadru mai mare decât bugetul.
  const limits=await pg.evaluate(()=>{
   for(let i=0;i<70;i++)rememberRadar('test:'+i,new ArrayBuffer(1024*1024));
   const bytes={n:radarFrames.size,b:radarCacheBytes,old:radarFrames.has('test:0'),last:radarFrames.has('test:69')};
   for(const k of radarFrames.keys())forgetRadar(k);
   for(let i=0;i<70;i++)rememberRadar('small:'+i,new ArrayBuffer(4));
   rememberRadar('oversize',new ArrayBuffer(RADAR_CACHE_BYTES+1));
   return {bytes,count:radarFrames.size,old:radarFrames.has('small:0'),last:radarFrames.has('small:69'),oversize:radarFrames.has('oversize')};
  });
  assert.deepEqual(limits,{bytes:{n:48,b:48*1024*1024,old:false,last:true},count:64,old:false,last:true,oversize:false});
  // B2: deschidere după primul termen, apoi expirare cât pagina este deschisă.
  cellCase='empty';await pg.clock.setFixedTime(new Date('2026-12-27T06:46Z'));await open();
  assert.equal(await pg.evaluate(()=>steps[+$('time').value]),20);
  await pg.clock.setFixedTime(new Date('2026-12-27T15:40Z'));await pg.evaluate(()=>refreshAge());
  assert.equal(await text('status'),'Prognoză expirată');assert.match(await text('freshness'),/toate termenele sunt în trecut/);assert.equal(await pg.locator('#freshness').isVisible(),true);await overflow();
  await pg.getByRole('button',{name:'Radar',exact:true}).click();await settled();
  assert.equal(await text('status'),'Date vechi');assert.match(await text('freshness'),/DATE VECHI/);
  await pg.getByRole('button',{name:'Celule',exact:true}).click();await settled();
  assert.match(await text('value'),/Nicio celulă detectată · date vechi/);assert.equal(await text('status'),'Date vechi');
  await pg.getByRole('button',{name:'Stații',exact:true}).click();await settled();assert.equal(await text('status'),'Date vechi');
  // N1: a genuinely old historical frame is neutral while the latest source is fresh.
  await pg.clock.setFixedTime(new Date('2026-12-27T06:46Z'));await open();
  extraFrames=[{t:'2026-12-27T05:30Z',key:'202612270530'}]; // synthetic earlier time with fixture payload
  await pg.evaluate(()=>refreshData());
  await select('Radar');await slide(0);
  assert.match(await text('when'),/Istoric/);assert.equal(await pg.locator('#freshness').isHidden(),true);
  const geom=()=>pg.locator('#map').boundingBox();
  const stable=await geom();
  await pg.clock.setFixedTime(new Date('2026-12-27T07:17Z'));await pg.evaluate(()=>refreshAge());
  assert.match(await text('freshness'),/DATE VECHI · ultimul cadru radar/);
  assert.match(await text('freshness'),/06:45 UTC/);
  assert.deepEqual(await geom(),stable);
  await pg.clock.setFixedTime(new Date('2026-12-27T06:46Z'));await pg.evaluate(()=>refreshAge());
  assert.deepEqual(await geom(),stable);assert.match(await text('when'),/Istoric/);
  // Same stability in fullscreen.
  await pg.click('#expand');await pg.waitForFunction(()=>document.fullscreenElement?.id==='geo');
  const full=await geom();
  await pg.clock.setFixedTime(new Date('2026-12-27T07:17Z'));await pg.evaluate(()=>refreshAge());
  assert.equal(await pg.locator('#fullscreenFreshness').isVisible(),true);assert.deepEqual(await geom(),full);
  await pg.clock.setFixedTime(new Date('2026-12-27T06:46Z'));await pg.evaluate(()=>refreshAge());assert.deepEqual(await geom(),full);
  await pg.click('#expand');await pg.waitForFunction(()=>!document.fullscreenElement);
  extraFrames=[];await pg.evaluate(()=>refreshData());await select('Ploaie 0–8 h');
  const stableForecast=await geom();
  await pg.clock.setFixedTime(new Date('2026-12-27T15:40Z'));await pg.evaluate(()=>refreshAge());
  assert.equal(await pg.locator('#freshness').isVisible(),true);assert.deepEqual(await geom(),stableForecast);
  await pg.clock.setFixedTime(new Date('2026-12-27T06:46Z'));await pg.evaluate(()=>refreshAge());
  // N2: preserve absolute valid time, not the initial future step, for all forecast layers.
  for(const [layer,lead] of [['Ploaie 0–8 h',360],['Calitate',180],['Cumul',180]]){
   newEmission=false;await pg.evaluate(()=>refreshData());await select(layer);
   const i=await pg.evaluate(lead=>steps.indexOf(lead),lead);await slide(i);
   newEmission=true;await pg.evaluate(()=>refreshData());await ready();
   assert.equal(await pg.evaluate(()=>steps[+$('time').value]),lead,layer);
  }
  newEmission=false;await pg.evaluate(()=>refreshData());await select('Radar');
  await slide(1);await pg.click('#play');await pg.waitForFunction(()=>playing&&loadedRadarKey!==null);
  const oldPlayId=await pg.evaluate(()=>playId);
  await pg.clock.setFixedTime(new Date('2026-12-27T06:51Z'));
  extraFrames=[{t:'2026-12-27T06:50Z',key:'202612270650'}];
  await pg.evaluate(()=>refreshData());await pg.waitForFunction(()=>playing&&!!img);
  assert.equal(await pg.evaluate(()=>playId),oldPlayId);assert.equal(await pg.locator('#play').getAttribute('aria-label'),'Pauză');
  const activeKey=await pg.evaluate(()=>steps[+$('time').value]?.t);
  await pg.waitForFunction(t=>playing&&steps[+$('time').value]?.t!==t&&!!img,activeKey);
  await pg.click('#play');extraFrames=[];await pg.evaluate(()=>refreshData());
  // R10: no repeated geometry; station requests once per 10 minutes.
  await pg.clock.setFixedTime(new Date('2026-12-27T06:46Z'));await open();
  const mapN=mapRequests,stationN=stationRequests;
  for(let i=1;i<10;i++){await pg.clock.setFixedTime(new Date(Date.parse('2026-12-27T06:46Z')+i*60000));await pg.evaluate(()=>refreshData())}
  assert.equal(mapRequests,mapN);assert.equal(stationRequests,stationN);
  await pg.clock.setFixedTime(new Date('2026-12-27T06:56Z'));await pg.evaluate(()=>refreshData());
  assert.equal(mapRequests,mapN);assert.equal(stationRequests,stationN+1);
  // R11: forced station refresh even less than 10 minutes since previous request.
  await pg.click('#reload');await pg.waitForFunction(()=>!refreshing);assert.equal(stationRequests,stationN+2);assert.equal(mapRequests,mapN);
  // B2: timer accelerat, nu apel direct; emisie nouă și revenire după 503.
  await pg.addInitScript(()=>{const interval=window.setInterval;window.setInterval=(f,ms,...a)=>interval(f,ms===60000?100:ms,...a)});
  newEmission=false;await pg.clock.setFixedTime(new Date('2026-12-27T06:46Z'));await open();
  const before=metaRequests;newEmission=true;
  await pg.waitForFunction(()=>M?.key==='202612270645'&&!!img&&$('status').textContent==='Date publicate'&&steps[+$('time').value]===10);
  assert.match(await text('value'),/1,2 mm\/h/);assert.ok(metaRequests>before);
  failMetadata=true;await pg.waitForFunction(()=>$('freshness').textContent.includes('Actualizare nereușită'));
  assert.match(await text('value'),/1,2 mm\/h/);
  failMetadata=false;await pg.waitForFunction(()=>$('freshness').hidden);
  assert.deepEqual(errors,[]);await overflow();
  console.log(name+': OK — zoom național, căutare, contururi/persistență, B1–B4, fullscreenchange, cache plafonat, N1/N2/N3/R2/R10/R11/R12/R13 și reîmprospătare; suite inițiale: celule 0/lipsă/active, praguri, dBZ, simboluri, sincronizare, animații radar și prognoză, fără depășire orizontală sau erori JS');
  await cx.close();
 }
 }finally{await browser.close();server.close()}
})().catch(e=>{console.error(e);process.exit(1)});

