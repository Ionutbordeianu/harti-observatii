const {chromium}=require('playwright'),fs=require('fs'),assert=require('node:assert/strict');
const fixture=fs.readFileSync('fixture.js','utf8');
const read=f=>fs.readFileSync(f,'utf8').replace('setInterval(()=>{if(RAW&&D&&Math.floor(Date.now()/3600000)*3600!==D.now)load()},5*60000);','').replace('preset();load();',fixture+'\n preset();setPond(true);var F=setupFixture(0,0);RAW={...F,loadN:LOADN};recompute();setRange(2,true);');
(async()=>{
 const browser=await chromium.launch({headless:true,args:['--no-sandbox']});
 try{
 for(const [w,h,mobile] of [[1366,900,false],[390,844,true],[320,720,true]]){
 const context=await browser.newContext({viewport:{width:w,height:h},isMobile:mobile,hasTouch:mobile,deviceScaleFactor:mobile?2:1});
 let errors=[],network=0;
 const page=await context.newPage();page.on('pageerror',e=>errors.push(e.message));
 let html=read('meteograma.original.html');
 await page.route('**/*',r=>r.request().url()==='https://local.test/'?r.fulfill({status:200,contentType:'text/html',body:html}):r.request().url()==='https://local.test/favicon.ico'?r.fulfill({status:204,body:''}):(network++,r.abort()));
 await page.clock.setFixedTime(new Date('2026-12-17T12:00:00Z'));
 await page.goto('https://local.test/');
 const dims=()=>page.locator('#cv').evaluate(e=>({w:e.clientWidth,h:e.clientHeight,style:getComputedStyle(e).height}));
 const rose=()=>page.evaluate(()=>{
  const canvases=['rzW','rzG'].map(id=>{
   const e=document.getElementById(id);
   return {id,width:e.clientWidth,height:e.clientHeight,image:e.toDataURL(),data:RZS[id]};
  });
  return {period:RZH,model:RZM,canvases,options:[...document.querySelector('#rzm').options].map(o=>o.value)};
 });
 const verifyRose=async()=>{
  const snap=[await rose()];
  assert.equal(snap[0].period,72);
  for(const item of snap[0].canvases)assert.ok(item.data.n>0&&item.width>0&&item.height>0);
  await page.locator('#rzp button[data-h="24"]').click();
  snap.push(await rose());assert.equal(snap[1].period,24);
  assert.ok(snap[1].canvases[0].data.n<snap[0].canvases[0].data.n);
  await page.locator('#rzm').selectOption('aladin');
  snap.push(await rose());assert.equal(snap[2].model,'aladin');
  assert.ok(snap[2].canvases[0].data.n<snap[1].canvases[0].data.n);
  for(const [id,prefix] of [['rzW','Vânt din'],['rzG','Rafale din']]){
   const canvas=page.locator('#'+id);await canvas.scrollIntoViewIfNeeded();
   const box=await canvas.boundingBox(),x=box.x+box.width/2,y=box.y+box.height/2;
   if(mobile)await page.touchscreen.tap(x,y);else await page.mouse.move(x,y);
   assert.ok((await page.locator('#rzT').innerText()).startsWith(prefix));
  }
  await page.locator('#rzp button[data-h="72"]').click();
  await page.locator('#rzm').selectOption('toate');
  await page.evaluate(()=>window.scrollTo(0,0));
  return snap;
 };
 const orig=await dims(),origRose=await verifyRose();
 html=read('meteograma.html');await page.reload();
 assert.deepEqual(await dims(),orig);
 const newRose=await verifyRose();
 assert.deepEqual(newRose,origRose);
 const pick=async n=>{
 const coords=await page.evaluate(n=>({x:cv.getBoundingClientRect().left+G.X(D.now+n*3600),y:cv.getBoundingClientRect().top+100}),n);
 if(mobile)await page.touchscreen.tap(coords.x,coords.y);else await page.mouse.move(coords.x,coords.y);
 assert.equal(await page.evaluate(()=>HOV),await page.evaluate(n=>D.now+n*3600,n));
 };
 await pick(5);
 const panel=page.locator('#contrib');
 let txt=await panel.innerText();
 for(const label of ['Temperatură:', 'Precipitații · cumul 3 h:', 'Precipitații · coeficienți la ora aleasă:', 'Vânt mediu:', 'Rafale:', 'Direcția vântului:'])assert.ok(txt.includes(label),txt);
 const row=label=>txt.split('\n').find(line=>line.startsWith(label+':'));
 assert.ok(row('Precipitații · cumul 3 h').includes('ICON'));
 assert.ok(!row('Precipitații · coeficienți la ora aleasă').includes('ICON'));
 assert.ok(txt.includes('ALARO-4')&&!/IMGW|UKMO|GFS/.test(txt));
 assert.ok(await panel.evaluate(e=>e.scrollWidth<=e.clientWidth), 'Panel overflow');
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'Page overflow');
 await page.screenshot({path:'preview-'+w+'.png',fullPage:true});
 await pick(-5);assert.equal(await panel.isVisible(),false);
 await pick(5);
 const toggle=async name=>{await page.locator('#leg button').filter({hasText:name}).click();await page.evaluate(()=>window.scrollTo(0,0));await pick(5);};
 assert.ok((await page.locator('#chips').innerText()).includes('ALARO IMGW'));
 await toggle('ALARO IMGW');
 assert.ok(!(await page.locator('#chips').innerText()).includes('ALARO IMGW'));
 assert.equal(await panel.innerText(),txt);
 await toggle('ALARO-4');
 txt=await panel.innerText();assert.ok(!txt.includes('ALARO-4'));assert.ok(txt.includes('ALADIN'));
 assert.deepEqual(await dims(),orig);assert.deepEqual(errors,[]);assert.equal(network,0);
 console.log(JSON.stringify({viewport:w+'x'+h,canvas:orig,mouseOrTouch:mobile?'touch':'mouse',noOverflow:true,roseControlsAndPixelsUnchanged:true,jsErrors:errors.length,externalRequests:network,passed:true}));
 await context.close();
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
