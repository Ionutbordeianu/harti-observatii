function setupFixture(offset=0,variant=0){
 const now=Math.floor(Date.now()/3600000)*3600;
 const time=Array.from({length:265},(_,i)=>now+(i-24)*3600);
 const create=(m,j,short=false)=>({m,h:index({time,
 temperature_2m:time.map((t,i)=>t<now||short&&t>now+12*3600||variant===1&&(i+j)%7===0?null:3+j+i/20),
 wind_speed_10m:time.map((t,i)=>t<now||short&&t>now+12*3600||variant===1&&(i+j)%5===0?null:12+j+i/30),
 wind_gusts_10m:time.map((t,i)=>t<now||short&&t>now+12*3600||j===1||variant===1&&(i+j)%4===0?null:20+j+i/30),
 wind_u:time.map((t,i)=>short||t<now?null:j+2),
 wind_v:time.map((t,i)=>short||t<now?null:j-1),
 precipitation:time.map((t,i)=>t<=now||j===2&&t===now+5*3600||short&&t>now+12*3600||variant===1&&(i+j)%8===0?null:(i+j)%4===0?0:0.1*(j+1)),
 snowfall:time.map(t=>t<=now?null:0)
 })});
 const det=DET.map((m,j)=>offset===2&&j>0?{m,err:"indisponibil"}:create(m,j,offset===1&&j===4));
 if(offset!==2){det[5].stale=true;det[6]={m:DET[6],err:"indisponibil"};}
 // IMGW uses its own dataset, never the deterministic blend.
 const imgw={grib:IMGW_GRIB.map((m,j)=>({...create(m,j+20,true),run:now})),grid:[]};
 const ens=ENS.slice(0,2).map((m,j)=>({m:{...m,id:m.id+j},h:index({time,temperature_2m:time.map((t,i)=>i/20+j),temperature_2m_member01:time.map((t,i)=>i/20+j+2),precipitation:time.map((t,i)=>i%3/10),precipitation_member01:time.map((t,i)=>i%2/10)})}));
 const obs={name:"Galați",km:2,S:Object.fromEntries(time.filter(t=>t<=now).map(t=>[t,{t:2,w:4,g:8,wd:90,pr:0}]))};
 return {det,ens,obs,now,imgw}
}
function setPond(weighted=true){
 POND=weighted?{updated:new Date(Date.now()-1000).toISOString(),var:Object.fromEntries(["T","P","W","G"].map((k,i)=>[k,Object.fromEntries(DET.map((m,j)=>[m.ev,1+(i+j)%4]))]))}:{};
}
