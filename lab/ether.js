"use strict";
const net=/*MODEL*/null;
function simulate({frame,mask=65520,filter=42256,position=14,damage=-1,cut=0}){
  const wires=new Uint8Array(net.size), g=Uint16Array.from(net.gates);
  const f=Uint16Array.from(net.flops), next=new Uint8Array(f.length/2);
  const put=(key,value)=>{const pins=net.inputs[key];for(let i=0;i<pins.length;i++) wires[pins[i]]=value>>>i&1};
  const get=key=>{const pins=net.outputs[key];let v=0;for(let i=pins.length-1;i>=0;i--) v=v*2+wires[pins[i]];return v};
  const reply=[2,0,0,0,0,1,2,0,0,0,0,2,136,181,...Array.from({length:46},(_,i)=>i)];
  wires[1]=1;
  put("kind",0x88b5);put("position",position);put("filter",filter);put("mask",mask);put("size",60);
  function tick(line,carrier){
    const j=(get("number")-8)&126;
    put("row",(reply[j]<<8)|reply[j+1]);put("line",line);put("carrier",carrier);
    for(let i=0;i<g.length;i+=5){
      const a=wires[g[i+2]],b=wires[g[i+3]],op=g[i+1];
      wires[g[i]]=op===0?1-a:op===1?a&b:op===2?a|b:op===3?a^b:wires[g[i+4]]?b:a;
    }
    for(let i=0;i<f.length;i+=2) next[i/2]=wires[f[i+1]];
    for(let i=0;i<f.length;i+=2) wires[f[i]]=next[i/2];
  }
  put("reset",1);tick(0,0);tick(0,0);put("reset",0);
  const rx=[];
  for(const byte of [85,85,85,85,85,85,85,213,...frame]){
    for(let k=0;k<8;k++){const b=byte>>k&1;rx.push(1-b,1-b,b,b)}
  }
  if(damage>=0) rx[damage]^=1;
  rx.length-=cut;
  const trace=[];
  for(let t=0;t<rx.length+2730;t++){
    const line=rx[t]||0,carrier=+(t<rx.length);
    tick(line,carrier);
    const pads=get("pads");
    trace.push([line,carrier,pads>>2,pads>>1&1,pads&1,get("reason"),get("crc"),get("field"),get("gap"),get("count"),get("malformed")]);
  }
  return trace;
}
