// Teste reproducibile fără Chromium: execută funcțiile reale, cu DOM/fetch minimale.
// Nu probează geometria CSS, evenimentele reale de atingere sau desenul canvas.
const assert=require('node:assert/strict'), fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync(require('node:path').join(__dirname,'..','nowcast-pro.html'),'utf8');
function slice(start,end){const a=source.indexOf(start),b=source.indexOf(end,a);assert.ok(a>=0&&b>a);return source.slice(a,b)}
const code=[
  slice('function date(t){','function row('),
  slice('function futureIndex(list){','function select('),
  slice('const AGE=','function refreshAge('),
  slice('async function refreshData(forceStations=false){','// Grilă geografică WMS'),
  slice('const countryBounds=','let gridPoint='),
  slice('const OMpr=','const palettes='),
  slice('const nationalOutline=','let visiblePlaceLabels=')
].join('\n');
const elements=new Map(),$=id=>{if(!elements.has(id))elements.set(id,{value:0,max:0,hidden:false,textContent:'',dataset:{},open:false});return elements.get(id)};
class Path2D{constructor(){this.commands=[]}moveTo(...p){this.commands.push(['M',...p])}lineTo(...p){this.commands.push(['L',...p])}closePath(){this.commands.push(['Z'])}}
const c=vm.createContext({console,$,txt:(id,s)=>{$(id).textContent=s},assert,Path2D});
vm.runInContext(`
const nowBase=Date.parse('2026-12-27T06:46Z');let clock=nowBase;Date.now=()=>clock;
const good=x=>Number.isFinite(x)&&x>-32767;
const frame=(t,key)=>({t:'2026-12-27T'+t+'Z',key});
const initial=[frame('05:30','old'),frame('06:40','mid'),frame('06:45','tip')];
let S={frames:initial},M={issue:'2026-12-27T06:00Z',key:'a',leads:[20,270,300,480]},O={st:[]},C={cells:[]},R={},A={},I={},mode=0,steps=S.frames,reference=initial[0].t,comparisonTime=null,playing=false,selected=0,mg=null,mgKey=null,point=null,national=null,satRefreshing=false;
const incoming={},calls={};let pauseCount=0,showCount=0;
const read=p=>{calls[p]=(calls[p]||0)+1;return Promise.resolve(incoming[p])};
const show=()=>{showCount++;reference=mode===0?steps[+$('time').value]?.t:M.issue;comparisonTime=mode===0?null:new Date(+date(M.issue)+steps[+$('time').value]*60000).toISOString();};
const pause=()=>{playing=false;pauseCount++};
const populatePanels=()=>{},refreshAge=()=>{},renderLocalities=()=>{},satellite=()=>{};
$('overlay').value='';
`,c);
vm.runInContext(code,c);
vm.runInContext(`
initialized=true;statusBase='Date publicate';
for(const [i,p] of FEEDS.entries())incoming[p]=[S,M,O,C,R,A,I][i];
`,c);
(async()=>{
await vm.runInContext(`(async()=>{
 setTimeline(0,0);show();freshness();assert.match(referenceLabel(),/Istoric/);assert.equal($('freshness').hidden,true);
 clock=Date.parse('2026-12-27T07:17Z');freshness();assert.match($('freshness').textContent,/06:45 UTC/);assert.match($('freshness').textContent,/ultimul cadru radar/);
 clock=nowBase;mode=1;setTimeline(1,2);show();playing=true;
 incoming[FEEDS[1]]={issue:'2026-12-27T06:30Z',key:'b',leads:[20,270,300,480]};await refreshData();
 assert.equal(steps[+$('time').value],270);assert.equal(playing,true);assert.equal(pauseCount,0);
 assert.equal(closestTime([10,30],20,x=>x),1);
 mode=0;setTimeline(0,2);show();playing=true;
 const latest=frame('06:50','new');
 incoming[FEEDS[0]]={frames:[...initial,latest]};await refreshData();
 assert.equal(steps[+$('time').value].key,'tip');assert.equal(playing,true);assert.equal(pauseCount,0);
 incoming[FEEDS[0]]={frames:[initial[0],initial[1],latest]};await refreshData();
 assert.equal(steps[+$('time').value].key,'new');assert.equal(playing,true);
 playing=false;const latest2=frame('06:55','next');incoming[FEEDS[0]]={frames:[...incoming[FEEDS[0]].frames,latest2]};await refreshData();
 assert.equal(steps[+$('time').value].key,'next');
 const n=calls[FEEDS[2]];assert.equal(n,1);assert.equal(calls[FEEDS[4]],undefined);
 for(let i=1;i<10;i++){clock=nowBase+i*60000;await refreshData()}
 assert.equal(calls[FEEDS[2]],n);
 clock=nowBase+600000;incoming[FEEDS[2]]=null;await refreshData();assert.equal(calls[FEEDS[2]],n+1);assert.ok(failedFeeds.has(FEEDS[2]));assert.ok(O);
 clock+=60000;await refreshData();assert.ok(failedFeeds.has(FEEDS[2]));assert.equal(calls[FEEDS[2]],n+1);
 clock=nowBase+1200000;incoming[FEEDS[2]]={st:[]};await refreshData();assert.equal(calls[FEEDS[2]],n+2);assert.equal(failedFeeds.has(FEEDS[2]),false);
 // Retry a failed initial geometry; don't reload after recovery.
 R=null;incoming[FEEDS[4]]=null;await refreshData();assert.equal(calls[FEEDS[4]],1);
 incoming[FEEDS[4]]={judete:{}};await refreshData();assert.equal(calls[FEEDS[4]],2);await refreshData();assert.equal(calls[FEEDS[4]],2);
 // R11: explicit request bypasses 10-min interval; automatic request still throttled.
 const manual=calls[FEEDS[2]];await refreshData(true);assert.equal(calls[FEEDS[2]],manual+1);
 await refreshData();assert.equal(calls[FEEDS[2]],manual+1);
 const auto=refreshData();await refreshData(true);await auto;
 for(let i=0;i<20&&refreshing;i++)await Promise.resolve();
 assert.equal(calls[FEEDS[2]],manual+2);assert.equal(calls[FEEDS[4]],2);
 // N3, N4, R12: geometry only; no claims about native mobile events from VM.
 assert.equal(mapTouchMode(1),'pan-y');assert.equal(mapTouchMode(1.6),'none');
 assert.equal(JSON.stringify(constrainCenter([120,1])),JSON.stringify([29.687,43.6207]));
 assert.equal(JSON.stringify(constrainCenter([25,45])),JSON.stringify([25,45]));
 const r={type:'Polygon',coordinates:[[[24,45],[25,45],[25,46],[24,45]]]};
 R={judete:{features:[{geometry:r}]}};
 const p=boundaries(),b=p.border.commands;assert.equal(b.length,nationalOutline[0].length+1);
 assert.ok(p.counties.commands.some(c=>c[1]===24&&c[2]===45));assert.ok(!b.some(c=>c[1]===24&&c[2]===45));
 assert.equal(boundaries(),p);R=null;assert.deepEqual(boundaries().border.commands,b);
 assert.equal(boundaries().counties.commands.length,0);
 // R13: zero/missing/sub-transparent threshold and discrete thresholds; exact alpha.
 assert.equal(rainRGBA(0,OMpr),null);assert.equal(rainRGBA(.01,OMpr),null);assert.equal(rainRGBA(.054,OMpr),null);
 assert.equal(JSON.stringify(rainRGBA(.055,OMpr)),JSON.stringify([133,204,250,102]));
 assert.equal(JSON.stringify(rainRGBA(.2,OMpr)),JSON.stringify([113,184,250,154]));
 assert.equal(rainRGBA(-32768,OMps),null);
 assert.equal(rainScale(1,360),OMpr);assert.equal(rainScale(2,60),OMpr);assert.equal(rainScale(2,180),OMps);
 assert.equal(JSON.stringify(rainRGBA(1000,OMps)),JSON.stringify([255,0,0,255]));
})()`,c);
console.log('OK: N1 (istoric/prospețime), N2 (oră valabilă, continuitate, cadru eliminat, live), R10/R11 (frecvență, manual, coadă), N3/N4/R12 (stare hartă, contur, centru), R13 (praguri și alpha)');
})().catch(e=>{console.error(e);process.exit(1)});
