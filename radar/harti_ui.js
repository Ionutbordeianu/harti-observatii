/* Hărțile cu grilă proprie păstrează canvasul original și citirea celulelor.
   Dacă harta vectorială nu pornește, grila rămâne utilizabilă independent. */
(()=>{
 const by=id=>document.getElementById(id);
 const src=by('map'), box=by('geo'),pane=by('surface'), opacity=by('opacity');
 if(!src||!box)return;
 let ready=false,map,active=false,bounds,last,mercator,revision=0;
 const merc=lat=>Math.asinh(Math.tan(lat*Math.PI/180));
 const lat=y=>Math.atan(Math.sinh(y))*180/Math.PI;
 const image=document.createElement('canvas'), pen=image.getContext('2d');
 const screen=document.createElement('canvas'), ctx=screen.getContext('2d');
 screen.className='weatherPixels';
 screen.setAttribute('aria-hidden','true');
 box.append(screen);
 function redraw(){
  if(!active||!bounds)return;
  const [w,n,e,s]=bounds,a=map.project([w,n]),b=map.project([e,s]);
  const d=Math.min(devicePixelRatio,2);
  if(screen.width!==Math.round(box.clientWidth*d)||screen.height!==Math.round(box.clientHeight*d)){
   screen.width=Math.round(box.clientWidth*d);screen.height=Math.round(box.clientHeight*d);
  }
  ctx.clearRect(0,0,screen.width,screen.height);
  ctx.imageSmoothingEnabled=false;
  ctx.drawImage(image,d*a.x,d*a.y,d*(b.x-a.x),d*(b.y-a.y))
 }
 function fit(){
  if(!active||!bounds)return;
  let [w,n,e,s]=bounds;
  map.fitBounds([[w,s],[e,n]],{padding:10,duration:0});
 }
 function sync(){
  if(!bounds||!active)return;
  const [w,n,e,s]=bounds;
  image.width=src.width;image.height=src.height;
  if(mercator)pen.drawImage(src,0,0);
  else{
   const a=merc(n),b=merc(s);
   for(let j=0;j<src.height;j++){
    const y=Math.min(src.height-1,Math.floor((n-lat(a+(b-a)*(j+.5)/src.height))/(n-s)*src.height));
    pen.drawImage(src,0,y,src.width,1,0,j,src.width,1)
   }
  }
  if(last!==bounds.join()){last=bounds.join();fit()}
  redraw()
 }
 window.meteoFrame=(coords,projected=false)=>{
  bounds=coords;mercator=projected;
  cancelAnimationFrame(revision);revision=requestAnimationFrame(sync)
 };
 window.meteoClear=()=>{bounds=null;ctx.clearRect(0,0,screen.width,screen.height)};
 function alpha(){
  screen.style.opacity=opacity.value/100;by('alpha').textContent=opacity.value+'%';
 }
 opacity.oninput=alpha;alpha();
 by('homeMap').onclick=fit;
 function display(){
  active=ready&&by('detail').checked;
  pane.classList.toggle('detailed',active);opacity.disabled=by('homeMap').disabled=!active;
  if(active){map.resize();last=null;sync()}
 }
 by('detail').onchange=display;
 function start(){
  if(!window.maplibregl||maplibregl.supported&&!maplibregl.supported())return;
  try{
   map=new maplibregl.Map({container:'vector',style:'https://tiles.openfreemap.org/styles/liberty',
     center:[25,46],zoom:5.5,minZoom:4,maxZoom:12,dragRotate:false,pitchWithRotate:false,
     maxPitch:0,renderWorldCopies:false,attributionControl:{compact:true}});
   map.getCanvasContainer().append(screen);
   map.touchZoomRotate.disableRotation();map.keyboard.disableRotation();
   map.addControl(new maplibregl.NavigationControl({showCompass:false}),'top-left');
   map.on('load',()=>{
    ready=true;by('detail').disabled=false;by('detail').checked=true;display();
    new ResizeObserver(()=>{if(active){map.resize();fit()}}).observe(pane)
   });
   map.on('render',redraw);
   map.on('click',ev=>{
    if(!bounds||!active)return;
    const [w,n,e,s]=bounds,{lng:x,lat:y}=ev.lngLat;
    const u=(x-w)/(e-w),v=mercator?(merc(y)-merc(n))/(merc(s)-merc(n)):(y-n)/(s-n);
    if(u<0||u>=1||v<0||v>=1)return;
    const r=src.getBoundingClientRect();
    src.dispatchEvent(new MouseEvent('click',{clientX:r.left+u*r.width,clientY:r.top+v*r.height}))
   });
  }catch(err){console.warn('Harta de bază indisponibilă',err)}
 }
 function list(id){
  const select=by(id),container=by('variables');
  if(!select||!container)return;
  function refresh(){
   const buttons=Array.from(select.options,(o,i)=>{
    const b=document.createElement('button');b.type='button';b.textContent=o.text;
    b.setAttribute('aria-pressed',select.selectedIndex===i);
    b.onclick=()=>{select.selectedIndex=i;select.dispatchEvent(new Event('change'));mark()};
    return b
   });
   container.replaceChildren(...buttons);container.hidden=!buttons.length
  }
  function mark(){Array.from(container.children).forEach((el,i)=>el.setAttribute('aria-pressed',select.selectedIndex===i))}
  new MutationObserver(refresh).observe(select,{childList:true});
  select.addEventListener('change',mark);refresh()
 }
 list('layer');list('field');
 const time=by('time'),range=by('range');
 if(range){
  function update(){range.max=Math.max(0,time.length-1);range.value=Math.max(0,time.selectedIndex);range.disabled=time.length<2;range.setAttribute('aria-valuetext',time.selectedOptions[0]?.text||'')}
  new MutationObserver(update).observe(time,{childList:true});
  time.addEventListener('change',update);
  for(const id of ['next','prev'])by(id).addEventListener('click',update);
  range.oninput=()=>{time.selectedIndex=+range.value;update()};
  range.onchange=()=>time.dispatchEvent(new Event('change'));
  update()
 }
 const lib=document.createElement('script');
 lib.src='https://unpkg.com/maplibre-gl@5.24.0/dist/maplibre-gl.js';
 lib.onload=start;document.head.append(lib)
})();
