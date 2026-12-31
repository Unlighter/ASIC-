/*
 * Copyright (c) 2026 Aditya Bhoj
 * SPDX-License-Identifier: Apache-2.0
 *
 * Signum - Orthographic die viewer and deterministic README camera path.
 */
"use strict";
const $ = id => document.getElementById(id);
const canvas = $("chip"), ctx = canvas.getContext("2d");
const {width: W, height: H, layers} = geometry;
const compact = new URLSearchParams(location.search).has("embed");
if (compact) document.body.classList.add("mini");
const clamp = (n, lo, hi) => Math.max(lo, Math.min(hi, n));
const rad = n => n * Math.PI / 180;
const initial = () => ({tilt: compact ? 36 : 23, az:compact ? -12 : -4, gap:0,
                       zoom:1, x:W/2, y:H/2});
let cam = initial(), frame = 0, moving = false, started = 0;
let ready = false, detailed = false, requested = false, unavailable = false;
let width, height, matrix, scale;
const visible = new Set(layers);
const last = layers.length-1;
const painters = layers.map((l, i) => {
  l.index = i;
  l.img = new Image();
  l.img.src = l.key+".png";
  return l.img.decode();
});

function invalidate() {
  if (!frame) frame = requestAnimationFrame(() => { frame=0; render(); });
}

function layerButtons() {
  for (const l of layers) {
    l.input.checked = visible.has(l);
    l.only.setAttribute("aria-pressed", visible.size===1 && visible.has(l));
  }
  invalidate();
}

function all() {
  layers.forEach(l => visible.add(l));
  layerButtons();
}
for (const l of [...layers].reverse()) {
  const row = document.createElement("div");
  row.className = "row";
  row.title = "GDS "+l.layer+" · "+l.count.toLocaleString("en-US")+" rectangles";
  row.innerHTML = '<label><input type="checkbox" checked><i></i></label><button>Only</button>';
  row.querySelector("i").style.background = l.color;
  row.querySelector("label").append(l.name);
  l.input = row.querySelector("input");
  l.input.onchange = () => {
    stop();
    if (l.input.checked) visible.add(l); else visible.delete(l);
    layerButtons();
  };
  l.only = row.querySelector("button");
  l.only.setAttribute("aria-label","Only "+l.name);
  l.only.onclick = () => {
    stop();
    visible.clear();
    visible.add(l);
    $("symbol").checked = $("inscription").checked = false;
    layerButtons();
  };
  $("layers").append(row);
}

// Load the nanometre coordinates on demand, two streams at a time.
// Sparse block bounds let the camera skip millions of off-screen shapes.
async function detail() {
  if (requested || compact) return;
  requested=true;
  if (!window.DecompressionStream) { unavailable=true; invalidate(); return; }
  const queue = [...layers];
  async function worker() {
    while (queue.length) {
      const l = queue.shift();
      const r = await fetch(l.key+".bin");
      if (!r.ok) throw Error(l.key);
      const stream=r.body.pipeThrough(new DecompressionStream("deflate"));
      const a = new Int32Array(await new Response(stream).arrayBuffer());
      if (a.length!==4*l.count) throw Error("Incomplete layer "+l.key);
      let x=0, y=0;
      const blocks=[];
      for (let i=0; i<a.length; i+=2048) {
        let left=Infinity,right=-Infinity,low=Infinity,high=-Infinity;
        const end=Math.min(i+2048,a.length);
        for(let j=i;j<end;j+=4) {
          x+=a[j]; y+=a[j+1]; a[j]=x; a[j+1]=y;
          left=Math.min(left,x);right=Math.max(right,x+a[j+2]);
          low=Math.min(low,y);high=Math.max(high,y+a[j+3]);
        }
        blocks.push({left,right,low,high,i,end});
      }
      l.rects=a;
      l.blocks=blocks;
    }
  }
  try { await Promise.all([worker(),worker()]); detailed=true; }
  catch (e) { unavailable=true; }
  invalidate();
}

// Screen coordinates are derived from the same orthographic transform for
// drawing, pointer anchoring, visibility queries and SRAM label placement.
function project(z) {
  const angle=rad(cam.az), t=rad(cam.tilt);
  const a=Math.cos(angle)*scale, c=-Math.sin(angle)*scale;
  const b=-c*Math.cos(t), d=a*Math.cos(t);
  const tx=width/2, ty=height/2-(compact?14:0)-z*scale*Math.sin(t);
  return new DOMMatrix([a,b,c,d,tx-a*cam.x-c*cam.y,ty-b*cam.x-d*cam.y]);
}
function transform(m) { ctx.setTransform(m); }
function projectPoint(m,x,y) { return m.transformPoint({x,y}); }
function windowBounds(m) {
  const inverse=m.inverse();
  const points=[[0,0],[width,0],[0,height],[width,height]].map(p=>projectPoint(inverse,...p));
  const xs=points.map(p=>p.x*1000), ys=points.map(p=>(H-p.y)*1000);
  return [Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)];
}

function vectors(l, m) {
  const [x,y,u,v]=windowBounds(m);
  const a=l.rects, outlines=l.key==="cells";
  ctx.fillStyle=l.color;
  ctx.strokeStyle=l.color;
  ctx.lineWidth=.85/scale;
  for(const b of l.blocks) {
    if(b.right<x || b.left>u || b.high<y || b.low>v)continue;
    for(let i=b.i;i<b.end;i+=4) {
      if(a[i]>u || a[i]+a[i+2]<x || a[i+1]>v || a[i+1]+a[i+3]<y)continue;
      const left=a[i]/1000, top=H-(a[i+1]+a[i+3])/1000;
      const w=a[i+2]/1000,h=a[i+3]/1000;
      if(outlines) ctx.strokeRect(left,top,w,h);
      else {
        ctx.fillRect(left,top,w,h);
        if(cam.zoom>70) {
          ctx.save();
          ctx.globalAlpha=Math.min(1,ctx.globalAlpha+.3);
          ctx.strokeRect(left,top,w,h);
          ctx.restore();
        }
      }
    }
  }
}

function background() {
  ctx.resetTransform(); ctx.clearRect(0,0,width,height);
  if(compact) return;
  const g=ctx.createRadialGradient(width*.52,height*.47,4,width*.5,height*.5,.58*width);
  g.addColorStop(0,"#142b40"); g.addColorStop(1,"#050c16");
  ctx.fillStyle=g;ctx.fillRect(0,0,width,height);
  const grid=Math.max(19,width/42);
  ctx.fillStyle="#accfee24";
  for(let x=width/2%grid;x<width;x+=grid)
    for(let y=height/2%grid;y<height;y+=grid)ctx.fillRect(x,y,1.25,1.25);
}

function substrate(z) {
  const m=project(z);
  transform(m);
  ctx.save();
  ctx.shadowColor="#000b";ctx.shadowBlur=26;ctx.shadowOffsetY=14;
  ctx.fillStyle="#070e1a";ctx.fillRect(0,0,W,H);ctx.restore();
  const corners=[[0,0],[W,0],[W,H],[0,H],[0,0]];
  const floor=project(z-21);
  ctx.resetTransform();
  for(let i=0;i<4;i++) {
    const a=projectPoint(m,...corners[i]), b=projectPoint(m,...corners[i+1]);
    const c=projectPoint(floor,...corners[i+1]),d=projectPoint(floor,...corners[i]);
    ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y);
    ctx.lineTo(c.x,c.y);ctx.lineTo(d.x,d.y);ctx.closePath();
    ctx.fillStyle=i%2 ? "#4d657a" : "#263b51";ctx.fill();
  }
  transform(m);
  ctx.fillStyle="#0b1723";ctx.fillRect(0,0,W,H);
  ctx.lineWidth=1.5/scale;ctx.strokeStyle="#6f8ca4";ctx.strokeRect(0,0,W,H);
}

function paint(l,z) {
  const m=project(z);
  transform(m);
  const exploded=cam.gap/100;
  const single=visible.size===1;
  const useDetail=detailed && cam.zoom>=12;
  if(exploded && !single) {
    ctx.globalAlpha=.13*exploded;ctx.fillStyle=l.color;ctx.fillRect(0,0,W,H);
    ctx.globalAlpha=.63*exploded;ctx.strokeStyle=l.color;ctx.lineWidth=1/scale;
    ctx.strokeRect(0,0,W,H);
  }
  const opacity=useDetail ? (l.index>3 ? .42 : .72) : l.alpha;
  ctx.globalAlpha=single ? 1 : opacity*(1-.17*exploded);
  // In the presentation view the emblem replaces the artwork even when
  // the camera uncovers the Metal2 plane. Never alter the source rectangles.
  const mask=l.key==="metal2" && $("symbol").checked;
  if (mask) {
    const [[x,y],[u,v]]=geometry.center;
    ctx.save();ctx.beginPath();ctx.rect(0,0,W,H);
    ctx.rect(x,H-v,u-x,v-y);ctx.clip("evenodd");
  }
  if(useDetail) vectors(l,m);
  else ctx.drawImage(l.img,0,0,W,H);
  if(mask)ctx.restore();
  ctx.globalAlpha=1;
}

function shine() {
  if (!$("lighting").checked || cam.zoom>4 || !visible.size) return;
  const x=W*(.38+Math.sin(rad(cam.az))*.4);
  const g=ctx.createLinearGradient(x-1000,0,x+1000,H);
  for(const [n,c] of [[0,"#00122d67"],[.25,"#83d3ff0a"],[.43,"#ccf3ff31"],
                      [.57,"#6996ba09"],[.81,"#0a0a2529"],[1,"#8dccf223"]])g.addColorStop(n,c);
  ctx.fillStyle=g;ctx.fillRect(0,0,W,H);
}

// Three open rings follow the supplied event symbol. These paths and the
// bottom inscription belong to the display only, never to a process layer.
function emblem() {
  const [[x,y],[u,v]]=geometry.center;
  ctx.save();
  ctx.translate((x+u)/2,H-(v+y)/2);
  const w=u-x,h=v-y;
  ctx.fillStyle="#071320";ctx.fillRect(-w/2,-h/2,w,h);
  ctx.strokeStyle="#987a3d";ctx.lineWidth=1.6;
  ctx.strokeRect(-w/2+4,-h/2+4,w-8,h-8);
  ctx.strokeStyle="#765930";ctx.lineWidth=1;
  for(const dir of [-1,1])for(let i=-4;i<=4;i++){
    ctx.beginPath();ctx.moveTo(i*15,dir*(h/2-5));ctx.lineTo(i*15,dir*(105+Math.abs(i)*3));ctx.stroke();
  }
  ctx.beginPath();
  for(const [r,a,b] of [[71,-56,290],[55,166,509],[39,47,384]]) {
    ctx.moveTo(r*Math.cos(rad(a)),r*Math.sin(rad(a)));
    ctx.arc(0,0,r,rad(a),rad(b));
  }
  ctx.lineWidth=10.3;ctx.strokeStyle="#ffd255";
  if ($("lighting").checked) {ctx.shadowColor="#ffbc20";ctx.shadowBlur=Math.min(32,12*scale);}
  ctx.stroke();
  ctx.restore();
}

function inscription() {
  ctx.save();ctx.translate(W/2,H-26);
  ctx.fillStyle="#071320";ctx.fillRect(-539,-22,1078,44);
  ctx.strokeStyle="#a7843f";ctx.lineWidth=1.4;ctx.strokeRect(-539,-22,1078,44);
  ctx.fillStyle="#ffdc79";ctx.textBaseline="middle";ctx.textAlign="center";
  ctx.font="bold 34px monospace";
  if ($("lighting").checked) {ctx.shadowColor="#ffbe33";ctx.shadowBlur=Math.min(24,5*scale);}
  ctx.fillText("SIGNUM : JS 2027  /  PROTOCOL EMULATION ASIC",0,1,1044);
  ctx.restore();
}

function labels(m) {
  if (!$("labels").checked || compact || cam.zoom>3 || visible.size<3) return;
  ctx.resetTransform();
  const size=clamp(width/84,10,17);
  if (cam.gap>45 && width<760) return;
  ctx.font="bold "+size+"px monospace";ctx.textAlign="center";ctx.textBaseline="middle";
  for(const [[x,y],[u,v]] of geometry.sram){
    const p=projectPoint(m,(x+u)/2,H-(y+v)/2);
    const text=width<660 ? "SRAM" : "SRAM  256 × 32";
    const w=ctx.measureText(text).width+size*1.5;
    ctx.fillStyle="#041222ed";ctx.strokeStyle="#a6dae788";ctx.lineWidth=1;
    ctx.beginPath();ctx.roundRect(p.x-w/2,p.y-size,w,size*2,4);ctx.fill();ctx.stroke();
    ctx.fillStyle="#effbff";ctx.fillText(text,p.x,p.y+.5);
  }
}

function render() {
  if(!ready)return;
  width=canvas.width;height=canvas.height;
  const t=rad(cam.tilt),a=rad(cam.az);
  const bw=W*Math.abs(Math.cos(a))+H*Math.abs(Math.sin(a));
  const spread=cam.gap*5.4;
  const bh=(W*Math.abs(Math.sin(a))+H*Math.abs(Math.cos(a)))*Math.cos(t)+(spread+28)*Math.sin(t);
  const inset=compact?42:Math.min(104,height*.24);
  scale=Math.min(width*(compact ? .94 : .92)/bw, (height-inset)/bh)*cam.zoom;
  matrix=project(0);
  background();
  substrate(-spread/2-6);
  for(const l of layers)if(visible.has(l))paint(l,spread*(l.index/last-.5));
  const surface=project(spread/2);
  transform(surface);shine();
  if ($("symbol").checked) emblem();
  if ($("inscription").checked) inscription();
  labels(cam.gap>18 ? project(-spread/2) : surface);
  ctx.resetTransform();
  if(cam.zoom>=12)detail();
  const mode=cam.zoom<12 ? "Overview" : detailed ? "Geometry" : unavailable ? "Overview" : "Loading geometry…";
  $("level").textContent=mode+"  ·  "+cam.zoom.toFixed(cam.zoom<10?1:0)+"×  ·  "+visible.size+"/13";
  $("amount").value=cam.gap ? Math.round(cam.gap)+"%" : "Stacked";
  $("spread").value=cam.gap;
  $("explode").textContent=cam.gap>0?"Stack":"Explode";
  canvas.dataset.ready="true";
}

function resize() {
  const dpr=Math.min(devicePixelRatio,2);
  canvas.width=Math.round(canvas.clientWidth*dpr);
  canvas.height=Math.round(canvas.clientHeight*dpr);
  invalidate();
}
new ResizeObserver(resize).observe(canvas);
function reset() {
  cam=initial();
  for(const id of ["lighting","symbol","inscription","labels"])$(id).checked=true;
  all();
}
function original() {
  reset();cam.tilt=cam.az=0;
  $("symbol").checked=$("inscription").checked=false;
}
function split() {cam={...initial(),az:-5,tilt:78,gap:91};}
const presets={
  top:()=>{cam={...initial(),tilt:0,az:0};},
  original,
  explode:()=>{if(cam.gap)cam=initial();else split();},
  logic:()=>{
    original();
    Object.assign(cam,{zoom:88,x:605.52,y:H-364.68});
    for(const l of layers)if(l.index>4)visible.delete(l);
    layerButtons();
  },
  sram:()=>{original();Object.assign(cam,{zoom:4,x:571.2,y:H-615});},
  reset,all
};
for(const [key,fn] of Object.entries(presets)){
  $(key).onclick=()=>{stop();fn();invalidate();};
}
for(const key of ["symbol","inscription","labels","lighting"])$(key).onchange=invalidate;
$("spread").oninput=()=>{
  stop();
  const v=Number($("spread").value);
  if(v && cam.tilt<25)cam.tilt=55;
  cam.gap=v;invalidate();
};
function stop() {
  moving=false;$("play").textContent="Play";$("play").setAttribute("aria-pressed","false");
}
function sample(t) {
  const s=clamp((t-.13)/.33,0,1), e=clamp((t-.57)/.35,0,1);
  const progress=(Math.cos(Math.PI*e)-Math.cos(Math.PI*s))/2;
  cam={...initial(),tilt:19+59*progress,az:-4+5*progress-3*Math.sin(t*Math.PI*2),gap:91*progress};
  render();
}
function animate(time){
  if(!moving)return;
  sample(((time-started)%10500)/10500);
  requestAnimationFrame(animate);
}
$("play").onclick=()=>{
  if(moving){stop();return;}
  moving=true;started=performance.now();
  $("play").textContent="Pause";$("play").setAttribute("aria-pressed","true");
  requestAnimationFrame(animate);
};
function offset(point) {
  const box=canvas.getBoundingClientRect();
  return projectPoint(matrix.inverse(), (point.x-box.left)*width/box.width, (point.y-box.top)*height/box.height);
}
function zoom(factor,point) {
  stop();
  const old=point && offset(point);
  cam.zoom=clamp(cam.zoom*factor,.6,compact ? 5 : 850);
  render();
  if(point) {
    const next=offset(point);cam.x+=old.x-next.x;cam.y+=old.y-next.y;
    invalidate();
  }
}
$("plus").onclick=()=>zoom(1.45);
$("minus").onclick=()=>zoom(1/1.45);
const touches=new Map();
canvas.oncontextmenu=e=>e.preventDefault();
canvas.onwheel=e=>{
  if(!ready || compact)return;
  e.preventDefault();zoom(Math.exp(clamp(-e.deltaY*.002,-.55,.55)),e);
};
canvas.onpointerdown=e=>{
  if(!ready)return;
  stop();touches.set(e.pointerId,e);canvas.setPointerCapture(e.pointerId);
};
canvas.onlostpointercapture=e=>touches.delete(e.pointerId);
canvas.onpointermove=e=>{
  const prev=touches.get(e.pointerId);
  if (!prev) return;
  touches.set(e.pointerId,e);
  const other=[...touches.values()].find(p=>p.pointerId!==e.pointerId);
  if(other){
    const dist=p=>Math.max(2,Math.hypot(p.x-other.x,p.y-other.y));
    zoom(dist(e)/dist(prev),other);
  }else if (e.shiftKey || (e.buttons&2)){
    const u=offset(prev),v=offset(e);cam.x+=u.x-v.x;cam.y+=u.y-v.y;
  }else {
    cam.az+=.32*(e.x-prev.x);cam.tilt=clamp(cam.tilt-.34*(e.y-prev.y),0,87);
  }
  invalidate();
};
canvas.onkeydown=e=>{
  if(!ready)return;
  stop();
  switch(e.key){
    case "ArrowLeft":cam.az-=5;break;
    case "ArrowRight":cam.az+=5;break;
    case "ArrowUp":cam.tilt=Math.min(87,cam.tilt+5);break;
    case "ArrowDown":cam.tilt=Math.max(0,cam.tilt-5);break;
    case "+":case "=":zoom(1.25);break;
    case "-":zoom(.8);break;
    case "0":reset();break;
    default:return;
  }
  e.preventDefault();invalidate();
};
$("png").onclick=()=>{
  const link=document.createElement("a");
  link.download="Signum-"+(cam.gap ? "exploded":"layout")+".png";
  link.href=canvas.toDataURL();link.click();
};
function followLink() {
  stop();
  reset();
  const preset=location.hash.slice(1);
  if (Object.hasOwn(presets,preset))presets[preset]();
  invalidate();
}
Promise.all(painters).then(()=>{
  ready=true;
  followLink();
  window.addEventListener("hashchange",followLink);
  resize();
}).catch(()=>{$("level").textContent="Layer data unavailable. Reload to retry.";});
