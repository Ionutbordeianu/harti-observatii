const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const fixture=fs.readFileSync('fixture.js','utf8');
const read=f=>fs.readFileSync(f,'utf8').match(/<script>([\s\S]*?)<\/script>/)[1].replace('preset();load();','');
const scripts=['meteograma.original.html','meteograma.html'].map(read);
const stub={addEventListener(){},querySelector(){return this},querySelectorAll(){return []}};
const start=Date.UTC(2026,11,17,12);
function context(script,shift){
 class FixedDate extends Date{constructor(...a){super(...(a.length?a:[start+shift*3600000]))}static now(){return start+shift*3600000}}
 const c=vm.createContext({document:stub,window:stub,Date:FixedDate,URLSearchParams,location:{search:''},setInterval(){},console});
 vm.runInContext(script+'\n'+fixture,c);return c
}
let cases=0,values=0,coeffChecks=0;
function near(a,b){assert.ok(Math.abs(a-b)<1e-10, a+' != '+b);coeffChecks++}
const run=(c,code)=>vm.runInContext(code,c);
const get=(c,key)=>JSON.parse(JSON.stringify(run(c,key)));
for(let shift=0;shift<3;shift++){
 const [old,neu]=scripts.map(s=>context(s,shift));
 for(let offset=0;offset<3;offset++)for(let variant=0;variant<2;variant++)for(let weighted of [false,true])for(let off of [false,true]){
 for(const c of [old,neu])run(c,`setPond(${weighted});OFF=new Set(${off?'[DET[1].id]':'[]'});var F=setupFixture(${offset},${variant});var res=build(F.det,F.ens,F.obs)`);
 const common='({T:res.T,CT:res.CT.a,CW:res.CW.a,CG:res.CG.a,CD:res.CD,BL:res.BL,BH:res.BH,O:res.O,blocks:res.blocks.map(({a,b,P,ty,calibrated,prob,n})=>({a,b,P,ty,calibrated,prob,n}))})';
 assert.deepEqual(get(old,common),get(neu,common));cases++;values+=265*6+get(neu,'res.blocks.length')*4;
 const checks=get(neu,`(()=>{const out=[];for(const [o,k] of [[res.CT,"temperature_2m"],[res.CW,"wind_speed_10m"],[res.CG,"wind_gusts_10m"]])o.used.forEach((us,i)=>{if(us.length)out.push([us.reduce((a,e)=>a+e.w,0),1],[us.reduce((a,e)=>a+e.w*at(res.on.find(r=>r.m.id===e.m.id).h,k,res.T[i]),0),o.a[i]])});res.blocks.forEach(b=>{if(b.used.length){let p=0;for(const [t,us] of Object.entries(b.hourly))for(const e of us)p+=e.w*at(res.on.find(r=>r.m.id===e.m.id).h,"precipitation",+t);out.push([p,b.P],[b.used.reduce((a,e)=>a+e.w,0),1])}});res.CDused.forEach((us,i)=>{if(us.length){let u=0,v=0;for(const e of us){let r=res.on.find(r=>r.m.id===e.m.id);u+=at(r.h,"wind_u",res.T[i])*e.w;v+=at(r.h,"wind_v",res.T[i])*e.w}out.push([Math.atan2(-u,-v)*180/Math.PI,res.CD[i]],[us.reduce((a,e)=>a+e.w,0),1])}});return out})()`);
 for(const [a,b] of checks)near(a,b);
 if(offset===0)assert.equal(run(neu,'res.blocks.some(b=>b.calibrated)'),false);
 if(offset===1&&weighted&&variant===0)assert.equal(run(neu,'res.blocks.some(b=>b.calibrated)'),true);
 assert.equal(run(neu,'res.CT.used[24+13].some(e=>e.m.img)'),false);
 assert.equal(run(neu,'res.CDused.some(us=>us.some(e=>e.m.img))'),false);
 assert.ok(run(neu,'res.CT.used.slice(0,24).every(us=>us.length===0)'));
 if(off)assert.ok(run(neu,'res.CT.used.every(us=>us.every(e=>e.m.id!==DET[1].id))'));
 }
}
console.log({cases,numericValuesCompared:values,coefficientChecks:coeffChecks,failures:0});
