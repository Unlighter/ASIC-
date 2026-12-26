"use strict";
{
  const el = id=>document.getElementById(id);
  let result, mhz;
  const tabs = {showTrace:"trace", showTeach:"teach", showStudio:"studio", showPins:"atlas", showRelay:"route"};
  for (const button of Object.keys(tabs)) {
    el(button).onclick=()=>{
      for (const [id,page] of Object.entries(tabs)) {
        el(page).hidden=id!==button;
        el(id).setAttribute("aria-pressed", String(id===button));
      }
      if (button!=="showStudio") el("pauseBoth").click();
    };
  }

  function cursor() {
    const t=+el("seek").value, {expected,actual,output,size}=result;
    const at=a=>a[t]===undefined?"–":hex(a[t]);
    el("readout").textContent="t="+t+" · "+(1000*t/mhz).toFixed(1)+" ns · expected "+
      at(expected)+" · in "+at(actual)+" · out "+at(output);
    el("hair").setAttribute("d","M"+(66+(t+.5)*620/size)+" 0v277");
  }

  function draw() {
    const {size,cycle,fault,actual,output}=result, dx=620/size;
    const rows=[["GATE", [1,0], "#94afc5"]];
    for (const [label,data,color] of [["IN",actual,"#82ebbd"],["OUT",output,"#ffc577"]]) {
      for(let bit=3;bit>=0;bit--) rows.push([label+bit,data,color,bit]);
    }
    let svg='<g font-family="monospace" font-size="14">';
    const x=i=>(66+i*dx).toFixed(3);
    const step=Math.max(1,Math.ceil(size/8));
    for(let i=0;i<size;i+=step) {
      svg+='<path d="M'+x(i)+' 0v277" stroke="#23323d"/><text fill="#9cb3c5" x="'+x(i)+'" y="294">'+i+'</text>';
    }
    svg+='<rect x="'+x(cycle)+'" width="'+Math.max(dx,2)+'" height="277" fill="'+
      (fault?"#ff6a58":"#829ab4")+'" opacity=".35"/>';
    rows.forEach(([label,data,color,bit],j)=>{
      const y=25+j*30, n=j?data.length:actual.length;
      let d='M66 '+y, last=-1;
      for(let i=0;i<n;i++) {
        const v=j?(data[i]>>bit)&1:1;
        if(v!==last) d+='H'+x(i)+'V'+(y-17*v);
        last=v;
      }
      d+='H'+x(n);
      if(!j) d+='V'+y+'H686';
      svg+='<text x="9" y="'+(y-4)+'" fill="'+color+'">'+label+'</text>'+
        '<path stroke="'+color+'" d="'+d+'" stroke-width="2" fill="none"/>';
    });
    el("plot").innerHTML=svg+'</g><path id="hair" stroke="white"/>';
    el("seek").max=size-1;
    el("seek").value=cycle;
    cursor();
  }

  function run(change) {
    try {
      const req=parse(el("req").value);
      const res=el("res").value.trim()?parse(el("res").value):[];
      const mask=parseInt(el("mask").value,16);
      mhz=+el("mhz").value;
      if (!Number.isInteger(mhz)||mhz<1||mhz>50) throw Error("Use 1–50 whole MHz.");
      if(change) {
        const a=expand(req);
        if(change==="flip") a[Math.min(5,a.length-1)]^=mask&-mask;
        if(change==="short") a.pop();
        if(change==="long") a.push(a[a.length-1]);
        const runs=[];
        for(let i=0;i<a.length;) {
          let end=i+1;
          while(a[end]===a[i] && end-i<4096) end++;
          runs.push(a[i]<<12|(end-i-1));
          i=end;
        }
        if (!runs.length || runs.length>64) throw Error("Edited capture must fit 1–64 runs.");
        el("seen").value=dump(runs);
      }
      result=evaluate(req,res,mask,expand(parse(el("seen").value)));
      const {fault,cycle,start,row,age}=result;
      const errors=["","","Mismatch","Early end","Late end"];
      el("status").textContent=fault?errors[fault]+" at t="+cycle+" · fault "+fault+
        (fault===4?"":" · row "+row+" + "+age):(res.length?"Reply at t="+start:"Match only");
      el("status").className=fault?"bad":"";
      el("memory").textContent=(req.length+res.length)+" / 64 rows";
      el("spi").textContent=frames(req,res,mask).join("\n");
      draw();
    } catch(e) {
      result=null;
      for(const id of ["plot","readout","memory","spi"]) el(id).replaceChildren();
      el("status").textContent=e.message;
      el("status").className="bad";
    }
    for(const id of ["saveVcd","saveFrames","seek"]) el(id).disabled=!result;
  }

  function download(name,text) {
    const a=document.createElement("a");
    a.href=URL.createObjectURL(new Blob([text],{type:"text/plain"}));
    a.download=name;
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),1000);
  }
  el("saveVcd").onclick=()=>download("window.vcd",vcd(result,mhz));
  el("saveFrames").onclick=()=>download("upload.hex",el("spi").textContent+"\n");
  el("seek").oninput=cursor;
  el("plot").onpointerdown=e=>{
    if(!result) return;
    const box=el("plot").getBoundingClientRect();
    el("seek").value=Math.floor(((e.clientX-box.left)*700/box.width-66)*result.size/620);
    cursor();
  };
  for(const id of ["req","res","mask","mhz","seen"]) el(id).oninput=()=>run();
  for(const button of el("edits").children) button.onclick=()=>run(button.id);
  presets.forEach((s,i)=>el("scene").add(new Option(s.name,i)));
  el("scene").onchange=()=>{
    const scene=presets[+el("scene").value];
    el("req").value=dump(scene.request);
    el("res").value=dump(scene.reply);
    el("mask").value=hex(scene.mask);
    el("mhz").value=scene.clock;
    el("note").textContent=scene.note;
    const kind=scene.name.startsWith("USB FS")?"fs":scene.name.startsWith("RMII")?"rmii":"";
    el("customBurst").hidden=!kind;
    el("responseByte").value=kind==="fs"?"ff":"02";
    el("compileReply").onclick=()=>{
      const value=el("responseByte").value.trim();
      if(!/^[0-9a-f]{1,2}$/i.test(value)){
        el("status").textContent="Expected one hex byte. Previous reply retained.";
        return;
      }
      el("res").value=dump(burstWords(kind,parseInt(value,16)));
      run();
    };
    run("match");
  };
  el("scene").onchange();
}
