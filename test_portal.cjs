/* node test_portal.cjs — verificări locale, fără acces la rețea */
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const read=f=>fs.readFileSync(__dirname+'/'+f,'utf8');
const page=read('portal.html');
for(const f of ['portal.html','nowcast_galati.html','drumuri.html','drumuri_ro.html','aplicatie/index.html']){
 for(const m of read(f).matchAll(/<script[^>]*>([\s\S]*?)<\/script>/gi))new vm.Script(m[1],{filename:f});
}
new vm.Script(read('aplicatie/sw.js'));
const cut=(a,b)=>{const i=page.indexOf(a),j=page.indexOf(b,i);assert(i>=0&&j>i);return page.slice(i,j)};
const ui={},ctx={window:{},LOCAL:false,W:'',fmt:new Intl.DateTimeFormat('ro'),fmtH:new Intl.DateTimeFormat('ro'),
 document:{getElementById:id=>ui[id]??={}},loadJS:async url=>{
 if(url.includes('avertizari')){ctx.window.AVERT=ctx.alerts;return}
 if(!/frames|drumuri/.test(url))throw Error('offline');
}};
vm.runInNewContext(cut('const dc=','\nrezumate();')+cut('async function avStat()', '// ---------- „Ultima actualizare”'),ctx);
const time=m=>new Date(Date.now()-m*60000).toISOString();
(async()=>{
 for(const [age,valid] of [[2,true],[121,false],[-10,false],[null,false]]){
  ctx.alerts={updated:age===null?'?':time(age),w:[]};
  await ctx.avStat();
  assert.match(ui['st-av'].innerHTML,valid?/Nicio avertizare/:/neconfirmată/);
 }
 ctx.alerts={updated:time(1),w:[{de:time(20),pana:time(-20),lvl:3,cod:'portocaliu',tip:'vânt'}]};
 ctx.esc=String;
 await ctx.avStat();
 assert.match(ui['st-av'].innerHTML,/portocaliu/);
 ctx.alerts=null;await ctx.avStat();assert.match(ui['st-av'].innerHTML,/neconfirmată/);
 for(const age of [180,1]){
  const t=time(age);
  ctx.window.RADAR_STATE={frames:[{t,lines:['Ecouri','Furtuni: furtună 0%']}]};
  ctx.window.DRUM={frame:t,updated:time(0),galati:{rows:[{t,rec:0,st_max:0,stp_max:0,ts_min:0,ts_med:0}]},stari:['uscat']};
  ctx.window.DRUMT={frame:t,updated:time(0),rezumat:[{n:2,rec:[2,0]}],recom:['','test']};
  await ctx.rezumate();
  for(const id of ['st-furt','st-drum','st-drumro']){
   const html=ui[id].innerHTML;
   assert.match(html,age===180?/neactualizate/:/0%|uscat|celule/,id+' '+html);
  }
 }
 console.log('OK: portal, aplicație, drumuri, alerte și date expirate');
})().catch(err=>{console.error(err);process.exitCode=1});
