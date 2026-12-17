function setupFixture(offset=0,variant=0){
 const now=Math.floor(Date.now()/3600000)*3600;
 const time=Array.from({length:265},(_,i)=>now+(i-24)*3600);
 const create=(m,j,short=false)=>({m,h:index({time,
 temperature_2m:time.map((t,i)=>t<now||short&&t>now+12*3600||variant===1&&(i+j)%7===0?null:3+j+i/20),
 wind_speed_10m:time.map((t,i)=>t<now||short&&t>now+12*3600||variant===1&&(i+j)%5===0?null:12+j+i/30),
 wind_gusts_10m:time.map((t,i)=>t<now||short&&t>now+12*3600||j===1||variant===1&&(i+j)%4===0?null:20+j+i/30),
 wind_u:time.map((t,i)=>short||t<now?null:j+2),
 wind_v:time.map((t,i)=>short||t<now?null:j-1),
 precipitation:time.map((t,i)=>t<=now||short&&t>now+12*3600||variant===1&&(i+j)%8===0?null:(i+j)%4===0?0:0.1*(j+1)),
 snowfall:time.map(t=>t<=now?null:0)
 })});
 const core=DET.slice(0,offset===2?1:7).map((m,j)=>create(m,j));
 const im=IMGW.slice(0,offset===1?3:2).map((m,j)=>create(m,j+7,true));
 const det=[...core,...im];if(offset!==1)det.push({m:IMGW[2],err:"în afara domeniului"});
 const ens=ENS.slice(0,2).map((m,j)=>({m:{...m,id:m.id+j},h:index({time,temperature_2m:time.map((t,i)=>i/20+j),temperature_2m_member01:time.map((t,i)=>i/20+j+2),precipitation:time.map((t,i)=>i%3/10),precipitation_member01:time.map((t,i)=>i%2/10)})}));
 const obs={name:"Galați",km:2,S:Object.fromEntries(time.filter(t=>t<=now).map(t=>[t,{t:2,w:4,g:8,wd:90,pr:0}]))};
 return {det,ens,obs,now}
}
function setPond(weighted=true){
 POND=weighted?{updated:new Date(Date.now()-1000).toISOString(),var:Object.fromEntries(["T","P","W","G"].map((k,i)=>[k,Object.fromEntries(DET.map((m,j)=>[m.ev,1+(i+j)%4]))])),imgw_ploaie:{ponderi:{alaro:1,arome:2,icon:3}}}:{};
}
