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
 await page.goto('https://local.test/');
 const dims=()=>page.locator('#cv').evaluate(e=>({w:e.clientWidth,h:e.clientHeight,style:getComputedStyle(e).height}));
 const orig=await dims();
 html=read('meteograma.html');await page.reload();
 assert.deepEqual(await dims(),orig);
 const pick=async n=>{
 const coords=await page.evaluate(n=>({x:cv.getBoundingClientRect().left+G.X(D.now+n*3600),y:cv.getBoundingClientRect().top+100}),n);
 if(mobile)await page.touchscreen.tap(coords.x,coords.y);else await page.mouse.move(coords.x,coords.y);
 assert.equal(await page.evaluate(()=>HOV),await page.evaluate(n=>D.now+n*3600,n));
 };
 await pick(5);
 const panel=page.locator('#contrib');
 let txt=await panel.innerText();
 for(const label of ['Temperatură (9)','Precipitații · coeficienți orari (9)','Vânt mediu (9)','Rafale (8)','Direcție · ponderi vectoriale (7)'])assert.ok(txt.includes(label),txt);
 assert.ok(txt.includes('ALARO IMGW')&&txt.includes('AROME IMGW')&&!txt.includes('ICON IMGW'));
 assert.ok(await panel.evaluate(e=>e.scrollWidth<=e.clientWidth), 'Panel overflow');
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'Page overflow');
 await page.screenshot({path:'preview-'+w+'.png',fullPage:true});
 // use direct browser mouse/touch events to exercise future and history
 await pick(16);txt=await panel.innerText();assert.ok(!txt.includes('ALARO IMGW')&&!txt.includes('AROME IMGW'));
 await pick(-5);assert.ok((await panel.innerText()).includes('Observații ANM'));
 await pick(5);await page.locator('#leg button').filter({hasText:'AROME IMGW'}).click();
 // Mouse moves to legend and resets HOV; touch can keep cursor. Select again.
 await page.evaluate(()=>window.scrollTo(0,0));await pick(5);
 txt=await panel.innerText();assert.ok(!txt.includes('AROME IMGW'));assert.ok(txt.includes('Temperatură (8)'));
 assert.deepEqual(await dims(),orig);assert.deepEqual(errors,[]);assert.equal(network,0);
 console.log(JSON.stringify({viewport:w+'x'+h,canvas:orig,mouseOrTouch:mobile?'touch':'mouse',noOverflow:true,jsErrors:errors.length,externalRequests:network,passed:true}));
 await context.close();
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
