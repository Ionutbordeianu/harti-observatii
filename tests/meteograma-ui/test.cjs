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
 const common='({T:res.T,CT:res.CT.a,CW:res.CW.a,CG:res.CG.a,CD:res.CD,BL:res.BL,BH:res.BH,O:res.O,blocks:res.blocks.map(({a,b,P,ty,prob,n})=>({a,b,P,ty,prob,n}))})';
 assert.deepEqual(get(old,common),get(neu,common));cases++;values+=265*6+get(neu,'res.blocks.length')*4;
 const checks=get(neu,`(()=>{
 const out=[], atModel=(e,k,t)=>at(res.on.find(r=>r.m.id===e.m.id).h,k,t);
 for(const [o,k] of [[res.CT,"temperature_2m"],[res.CW,"wind_speed_10m"],[res.CG,"wind_gusts_10m"]])
  for(const [t,us] of Object.entries(o.byHour)){
   out.push([us.reduce((a,e)=>a+e.w,0),1],
    [us.reduce((a,e)=>a+e.w*atModel(e,k,+t),0),o.a[res.T.indexOf(+t)]]);
  }
 for(const b of res.blocks)if(b.weights.length){
   out.push([b.weights.reduce((a,e)=>a+e.w,0),1]);
   let total=0;
   for(const e of b.weights){
    const hours=[];let model=0;
    for(let t=b.a+3600;t<=b.b;t+=3600){const v=atModel(e,"precipitation",t);if(v!=null){hours.push(t);model+=v;}}
    if(JSON.stringify(hours)!==JSON.stringify(e.hours))throw Error("Rain hours differ");
    total+=model*e.w;
   }
   out.push([total,b.P]);
 }
 for(const [t,us] of Object.entries(res.dirHours)){
  let u=0,v=0;for(const e of us){u+=atModel(e,"wind_u",+t)*e.w;v+=atModel(e,"wind_v",+t)*e.w;}
  out.push([Math.atan2(-u,-v)*180/Math.PI,res.CD[res.T.indexOf(+t)]],[us.reduce((a,e)=>a+e.w,0),1]);
 }
 return out;
 })()`);
 for(const [a,b] of checks)near(a,b);
 assert.ok(run(neu,`res.on.every(r=>!r.stale&&!r.m.id.startsWith("imgw")&&!OFF.has(r.m.id))`));
 assert.ok(run(neu,`Object.keys(res.CT.byHour).every(t=>+t>=res.now)`));
 if(offset!==2&&!off&&variant===0){
   const b=get(neu,`res.blocks.find(b=>b.a<res.now+5*3600&&b.b>=res.now+5*3600)`);
   const h=run(neu,'res.now+5*3600');
   assert.ok(b.weights.some(e=>e.m.id==="icon_seamless"&&!e.hours.includes(h)));
   assert.ok(b.weights.filter(e=>e.hours.includes(h)).reduce((a,e)=>a+e.w,0)<1);
   const hours=get(neu,'res.blocks.map(b=>(b.b-b.a)/3600)');
   assert.ok(hours.includes(3)&&hours.includes(6));
 }
 if(offset===2)assert.ok(run(neu,'res.blocks.every(b=>b.P===null&&b.weights.length===0)'));
 }
}
console.log({cases,numericValuesCompared:values,coefficientChecks:coeffChecks,failures:0});
