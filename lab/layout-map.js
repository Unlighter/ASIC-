/*
 * Copyright (c) 2026 Aditya Bhoj
 * SPDX-License-Identifier: Apache-2.0
 *
 * Signum - Layout decoding, projection and region navigation.
 */

// Rectangle coordinates are stored as signed, delta-coded nanometres.
const archive=/*LAYOUT*/null;
async function decode(){
  const compressed=Uint8Array.from(atob(archive.boxes),c=>c.charCodeAt(0));
  const stream=new Blob([compressed]).stream().pipeThrough(new DecompressionStream("deflate"));
  const raw=new Int32Array(await new Response(stream).arrayBuffer());
  let offset=0;
  const geometry=archive.count.map(length=>{
    const a=raw.subarray(offset,offset+4*length);
    offset+=4*length;
    for(let i=0;i<a.length;i+=4){
      if(i){a[i]+=a[i-4];a[i+1]+=a[i-3]}
      a[i+2]+=a[i];a[i+3]+=a[i+1];
    }
    return a
  });
  if(raw.length!==offset)throw Error("Truncated die geometry");
  return geometry;
}
async function init(){
  const geometry=await decode();
  const map=document.getElementById("map"),m=map.getContext("2d");
  const w=1724.16,h=710.64;
  map.width=3000;map.height=Math.round(map.width*h/w);
  const sx=map.width/(1000*w),sy=map.height/(1000*h);
  const backdrop=document.createElement("canvas");
  backdrop.width=map.width;backdrop.height=map.height;
  const b=backdrop.getContext("2d",{alpha:false});
  b.fillStyle="#0a131d";b.fillRect(0,0,map.width,map.height);
  for(let i=0;i<7;i++){
    const p=geometry[i];
    b.fillStyle="#"+archive.colors[i];
    for(let k=0;k<p.length;k+=4){
      b.fillRect(p[k]*sx,map.height-p[k+3]*sy,Math.max(.8,(p[k+2]-p[k])*sx),Math.max(.8,(p[k+3]-p[k+1])*sy))
    }
  }
  function windowAt(name,cx,cy,width=36,height=24){
    const x=Math.max(0,Math.min(w-width,cx-width/2)),y=Math.max(0,Math.min(h-height,cy-height/2));
    const x0=Math.round(x*1000),y0=Math.round(y*1000),x1=x0+width*1000,y1=y0+height*1000;
    const layers=geometry.map(p=>{
      const local=[];
      for(let k=0;k<p.length&&p[k]<x1;k+=4){
        if(p[k+2]<=x0||p[k+3]<=y0||p[k+1]>=y1)continue;
        local.push(Math.max(0,p[k]-x0),Math.max(0,p[k+1]-y0),Math.min(width*1000,p[k+2]-x0),Math.min(height*1000,p[k+3]-y0))
      }
      return local
    });
    return {name,x:+x.toFixed(2),y:+y.toFixed(2),w:width,h:height,layers}
  }
  function locator(r){
    m.drawImage(backdrop,0,0);m.strokeStyle="#f4feff";m.lineWidth=6;
    m.strokeRect(r.x*1000*sx,(h-r.y-r.h)*1000*sy,r.w*1000*sx,r.h*1000*sy)
  }
  const data={digest:archive.sha,regions:[
    windowAt("Clock input",187,698,32,23),windowAt("Rails",864,351),
    windowAt("Signal paths",540,426),windowAt("Corner",1640,630)]};
  document.getElementById("total").textContent=archive.count.reduce((x,y)=>x+y).toLocaleString("en-US")+" rectangles · select anywhere on the map";
  map.onclick=e=>{
    const x=e.offsetX/map.clientWidth*w,y=(1-e.offsetY/map.clientHeight)*h;
    select(windowAt("Custom",x,y));
  };
  document.getElementById("save").onclick=()=>{
    const link=document.createElement("a");
    link.href=canvas.toDataURL();link.download="signum-"+region.x+"-"+region.y+".png";link.click()
  };
  /*PROJECTION*/
}
init().catch(e=>{document.getElementById("total").textContent=e.message});
