/* Infraroșu colorat și „sandwich" (vizibil + infraroșu colorat), calculate în browser din imaginile EUMETView.
   Temperatura: T(°C) = 30,65 − 0,435 × gri. Dreapta e stabilită prin comparație cu datele brute Meteosat-12
   (FCI nivel 1c, 10,5 µm) pe 14 imagini, 15.03–24.12.2026: medianele pe tonuri se abat cu mai puțin de 0,5 °C
   între +30 și −56 °C (verificare_satelit.py). Peste +30 °C imaginea e saturată. Imaginile din 2025 au altă scară. */
(function(G){
const A=30.65,B=-0.435,temp=g=>A+B*g;
// culori doar sub −30 °C; deasupra rămâne gri, ca la infraroșul obișnuit
const SC=[[-80,[95,0,60]],[-70,[190,0,25]],[-65,[240,45,20]],[-60,[255,125,0]],[-55,[255,205,0]],[-50,[190,225,30]],[-45,[45,185,70]],[-40,[0,190,190]],[-35,[20,110,225]],[-30,[60,70,190]]];
function cul(t){if(t>-30)return null;if(t<=SC[0][0])return SC[0][1];
 for(let i=1;i<SC.length;i++)if(t<=SC[i][0]){const a=SC[i-1],b=SC[i],f=(t-a[0])/(b[0]-a[0]);return a[1].map((v,k)=>v+(b[1][k]-v)*f)}return null}
const LUT=new Float32Array(256*4);   // r,g,b, pondere culoare (0…1; trecere lină −30…−35 °C)
for(let g=0;g<256;g++){const t=temp(g),c=cul(t)||SC[SC.length-1][1];LUT.set([c[0],c[1],c[2],Math.min(1,Math.max(0,(-30-t)/5))],g*4)}
// cât de sus e soarele (cosinusul unghiului zenital), pentru lumina din imaginea vizibilă
function cosSoare(lat,lon,ms){const d=ms/864e5-10957.5,g=(357.529+.98560028*d)*Math.PI/180,q=280.459+.98564736*d,
  L=(q+1.915*Math.sin(g)+.02*Math.sin(2*g))*Math.PI/180,e=23.439*Math.PI/180,ra=Math.atan2(Math.cos(e)*Math.sin(L),Math.cos(L)),de=Math.asin(Math.sin(e)*Math.sin(L)),
  gm=(18.697374558+24.06570982441908*d)*15*Math.PI/180,h=gm+lon*Math.PI/180-ra,f=lat*Math.PI/180;
  return Math.sin(f)*Math.sin(de)+Math.cos(f)*Math.cos(de)*Math.cos(h)}
function infrarosu(ir){for(let i=0;i<ir.length;i+=4){if(!ir[i+3])continue;const g=ir[i]*4,w=LUT[g+3],v=ir[i];
  for(let k=0;k<3;k++)ir[i+k]=v+(LUT[g+k]-v)*w}return ir}
// Vizibilul dă relieful norului (lumini și umbre), infraroșul dă culoarea; se înmulțesc. Lumina se aduce la același nivel
// după înălțimea soarelui (norii denși din probe urmează v ≈ 20 + 208·cos^0,8); când soarele e prea jos se trece lin la
// infraroșul colorat. cz = cosinusul în cele patru colțuri [NV, NE, SV, SE], interpolat pe imagine.
function sandwich(vis,ir,w,h,cz){const P=new Float32Array(1025);for(let i=0;i<1025;i++)P[i]=1/(208*Math.pow(Math.max(.08,i/1024),.8));
 for(let y=0,i=0;y<h;y++){const fy=(y+.5)/h,l=cz[0]+(cz[2]-cz[0])*fy,r=cz[1]+(cz[3]-cz[1])*fy;
  for(let x=0;x<w;x++,i+=4){if(!ir[i+3]){vis[i+3]=0;continue}
   const c=l+(r-l)*(x+.5)/w,zi=vis[i+3]?Math.min(1,Math.max(0,(c-.05)/.07)):0,g=ir[i]*4,a=LUT[g+3];
   const R=Math.max(0,(vis[i]-20)*P[Math.max(0,Math.min(1024,Math.round(c*1024)))]),v=Math.min(255,25+185*R),m=Math.min(1.3,.1+.95*R);
   for(let k=0;k<3;k++){const z=v+(Math.min(255,LUT[g+k]*m)-v)*a,n=ir[i]+(LUT[g+k]-ir[i])*a;vis[i+k]=n+(z-n)*zi}vis[i+3]=255}}
 return vis}
G.SatCulori={temp,cul,SC,infrarosu,sandwich,cosSoare};
})(typeof window!=='undefined'?window:globalThis);
