/*
 * Copyright (c) 2026 Aditya Bhoj
 * SPDX-License-Identifier: Apache-2.0
 *
 * Signum - Station debugging, waveforms and project export.
 */

"use strict";
const $=id=>document.getElementById(id);
const hex=(n,k=2)=>n.toString(16).toUpperCase().padStart(k,"0");
const letters="ABCD";
let cpu,project,images,inputs,trace=[],station=0,dirty=true,first=0,span=0,hover=-1;
function status(s,bad=false) {
    $("status").textContent=s;
    $("status").classList.toggle("bad",bad);
}
function guard(fn) {
    return (...args)=>{try {fn(...args);} catch(e) {status(e.message,true);}};
}
function changes(s) {
    let rows=[];
    for (const raw of s.split("\n")) {
        const line=raw.split("#")[0].trim();
        if (!line) continue;
        const t=line.split(/\s+/);
        check(t.length===3 && t.slice(1).every(x=>/^[a-f0-9]{2}$/i.test(x)),"Expected clock, UIO byte and probe byte");
        const [cycle,pins,probes]=[number(t[0],16),parseInt(t[1],16),parseInt(t[2],16)];
        check((rows.length ? cycle>rows.at(-1).cycle : !cycle) && (probes&7)===0,"Start at zero, increase clocks, use probe bits 7…3");
        rows.push({cycle,pins,ui:probes|4});
    }
    check(rows.length,"Missing inputs");
    return rows;
}
function receiver(s) {
    const r=JSON.parse(s);
    const limits={mode:63,limit:16383,offset:16383,pattern:65535,injury:65535};
    check(r && typeof r==="object" && !Array.isArray(r),"Expected receiver object");
    for (const [key,value] of Object.entries(r)) {
        if (key==="rows") check(Array.isArray(value)&&value.length<=64&&value.every(n=>Number.isInteger(n)&&n>=0&&n<64),"Invalid table");
        else check(Object.hasOwn(limits,key)&&Number.isInteger(value)&&value>=0&&value<=limits[key],"Invalid receiver field "+key);
    }
    return r;
}
function readProject() {
    project.code[station]=$("code").value;
    project.hz=number($("hz").value,30,1);
    project.cycles=number($("amount").value,16,1);
    project.stim=$("stim").value;
    project.receiver=receiver($("rx").value);
    return project;
}
function compile() {
    const p=readProject();
    return p.code.map((text,i)=>{
        try {return assemble(text,p.hz);}
        catch(e) {throw Error(letters[i]+" · "+e.message);}
    });
}
function listing() {
    const mode=$("view").value;
    $("code").hidden=mode!=="source";
    $("listing").hidden=mode==="source";
    if (mode==="source") return;
    const image=compile()[station];
    if (mode==="words") $("listing").textContent="PC  HEX WORD  LINE\n"+image.words.map((w,i)=>
        hex(i)+"  "+hex(w,8)+"  "+image.lines[i]).join("\n");
    else $("listing").textContent="Line    Tick   Clock   Delay inserted\n"+
        (image.schedule.map(r=>[r.line,r.tick,r.clock,r.slack].map(n=>String(n).padEnd(8)).join("")).join("\n")||
        "No .rate blocks in this station.");
}
function select(i) {
    station=i;
    $("code").value=project.code[i];
    for (const b of document.querySelectorAll("[data-index]")) b.classList.toggle("selected",+b.dataset.index===i);
    listing(); inspect();
}
function loadProject(p) {
    check(Array.isArray(p?.code)&&p.code.length===4&&p.code.every(s=>typeof s==="string")&&
          typeof p.stim==="string","Invalid project");
    project=structuredClone(p);
    $("note").textContent=String(p.note||"Local project");
    $("hz").value=p.hz;
    $("amount").value=p.cycles;
    $("stim").value=p.stim;
    $("break").value="";
    $("rx").value=JSON.stringify(p.receiver||{},null,2);
    $("view").value="source";
    $("startup").value="debug";
    dirty=true;select(0);reset();
}
function inspect() {
    if (!cpu||!images) return;
    const s=cpu.stations[station],read=k=>cpu.read(s[k]),net=k=>cpu.read(k);
    const active=net("active")>>station&1;
    $("pc").textContent="Station "+letters[station]+"   ·   PC "+hex(read("pc"))+"   ·   "+images[station].words.length+" / 256";
    $("state").textContent=dirty?"Edited":!active?"Halted":read("handling")?"Handler":read("pause")?"Delay "+read("pause"):read("age")?"Waiting "+read("age"):"Running";
    let regs="";
    for (let k=0;k<8;k++) regs+="<div>r"+k+"<b>"+hex(read("regs["+k+"]"))+"</b></div>";
    const r=k=>net("receiver."+k);
    $("stats").innerHTML='<div class="reg">'+regs+'</div>'+
        "CRC "+hex(read("crc"),8)+" · Shift "+hex(read("shift"))+" · Mail "+hex(net("full"),1)+
        "<br>Faults "+read("errors")+" · Cause "+hex(read("cause"))+" · EPC "+hex(read("epc"))+
        '<div id="flags">'+(r("mode")&1?"RX "+r("hits")+" accepted / "+r("misses")+" rejected · Reason "+hex(r("reason")):
        "Clock "+(trace.length-1)+" · "+((trace.length-1)*1e6/project.hz).toFixed(3)+" µs")+"</div>";
}
function reset() {
    dirty=true;
    images=compile();
    inputs=changes(project.stim);
    cpu.start(images,inputs[0].pins,$("startup").value,project.receiver);
    trace=[cpu.capture()]; dirty=false;
    first=span=0;hover=-1;
    status("Ready · "+images.reduce((n,x)=>n+x.words.length,0)+" words");
    inspect();listing();paint();
}
function advance(n) {
    if (dirty) reset();
    check(n<=32768 && trace.length+n<=65537,"Capture limit · reset or shorten the run");
    let k=0;
    const stop=$("break").value===""?-1:number($("break").value,8);
    for (let j=0;j<n;j++) {
        while (k+1<inputs.length && inputs[k+1].cycle<=trace.length-1) k++;
        const t=cpu.advance(inputs[k].pins,inputs[k].ui);
        trace.push(t);
        if (t.pc[station]===stop && (cpu.read("active")>>station&1) && !cpu.read(cpu.stations[station].pause)) break;
    }
    status("Clock "+(trace.length-1));
    hover=-1;first=span?Math.max(0,trace.length-span):0;
    inspect();paint();
}
function pin(t,i,bank) {
    return bank===0 ? (t.oe>>i&1?t.out:t.input)>>i&1 :
        bank===1 ? t.oe>>i&1 : i<4 ? t.uo>>(i+1)&1 : t.events>>(i-4)&1;
}
function paint() {
    if (!trace.length) return;
    const c=$("wave"),g=c.getContext("2d"),w=c.clientWidth,h=c.clientHeight,d=devicePixelRatio||1;
    c.width=w*d;c.height=h*d;g.scale(d,d);
    const bank=$("track").selectedIndex,n=Math.max(1,Math.min(trace.length-first,span||trace.length));
    const x=i=>78+(i-first)*(w-90)/n;
    g.fillStyle="#11191e";g.fillRect(0,0,w,h);g.font="12px monospace";
    for (let i=0;i<Math.min(n,Math.max(2,Math.floor(w/95)));i++) {
        let t=first+Math.floor(i*n/Math.min(n,Math.max(2,Math.floor(w/95))));
        g.fillStyle="#29373c";g.fillRect(x(t),24,1,h-24);
        g.fillStyle="#98acaf";g.fillText(t,x(t),17);
    }
    for (let i=0;i<8;i++) {
        const y=49+i*26;
        let name=bank===2?["M0","M1","M2","M3 / TX","Accept","Reject","Emit","Inject"][i]:
                 (bank===1?"OE":"UIO")+i+" "+letters[i>>1]+i%2;
        g.fillStyle="#a4b6b8";g.fillText(name,10,y-2);
        g.fillStyle="#263236";g.fillRect(78,y+6,w-90,1);
        g.strokeStyle=["#80dfc3","#ffac6a","#99bdfa","#d1b2ff"][i>>1];
        g.lineWidth=1.6;g.beginPath();
        let prev=-1;
        for(let j=first;j<first+n;j++) {
            const v=pin(trace[j],i,bank);
            if (prev===v) continue;
            if(prev>=0) g.lineTo(x(j),y-prev*15);
            g.lineTo(x(j),y-v*15);prev=v;
        }
        g.lineTo(x(first+n),y-prev*15);g.stroke();
    }
    const pos=hover>=first&&hover<first+n?hover:first+n-1,t=trace[pos],pc=t.pc[station];
    g.fillStyle="#efefdd";g.fillRect(x(pos),24,1,h-24);
    $("cursor").textContent="Clock "+pos+" · "+letters[station]+" PC "+hex(pc)+" · Line "+(images[station].lines[pc]??"–");
}
function vcd() {
    const fields=["input","ui","out","oe","uo","events","pcA","pcB","pcC","pcD"];
    let s="$timescale 1ps $end\n$scope module signum $end\n";
    fields.forEach((f,i)=>s+="$var wire 8 "+String.fromCharCode(i+65)+" "+f+" $end\n");
    s+="$upscope $end\n$enddefinitions $end\n";
    trace.forEach((t,j)=>{
        s+="#"+Math.round(j*1e12/project.hz)+"\n";
        [t.input,t.ui,t.out,t.oe,t.uo,t.events,...t.pc].forEach((v,i)=>
            s+="b"+v.toString(2).padStart(8,"0")+" "+String.fromCharCode(i+65)+"\n");
    });
    return s;
}
function download(name,data) {
    const a=document.createElement("a");
    a.href=URL.createObjectURL(new Blob([data],{type:"application/octet-stream"}));
    a.download="signum."+name;a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),3000);
}
async function init() {
    cpu=await Circuit.create(NET);
    $("size").textContent=NET.gates.toLocaleString()+" logic gates · "+NET.flops.toLocaleString()+" flip-flops";
    DEMOS.forEach((p,i)=>$("presets").add(new Option(p.title,i)));
    $("presets").onchange=guard(()=>loadProject(DEMOS[+$("presets").value]));
    for (const b of document.querySelectorAll("[data-index]")) b.onclick=guard(()=>{
        project.code[station]=$("code").value;select(+b.dataset.index);paint();
    });
    for (const key of ["code","stim","hz","rx","startup"]) $(key).oninput=()=>{
        dirty=true;status("Edited · run to rebuild");inspect();
    };
    $("view").onchange=guard(listing);
    $("reset").onclick=guard(reset);
    $("run").onclick=guard(()=>advance(number($("amount").value,16,1)));
    $("step").onclick=guard(()=>advance(1));
    $("spi").onclick=guard(()=>download("spi",stream(compile(),project.receiver)));
    $("flash").onclick=guard(()=>{
        const images=compile();
        check(!project.receiver.mode,"Flash slots carry programs only · use SPI to include the receiver");
        download("bin",flash(images));
    });
    $("vcd").onclick=guard(()=>{check(!dirty,"Rebuild before exporting");download("vcd",vcd());});
    $("save").onclick=guard(()=>download("json",JSON.stringify(readProject(),null,2)));
    $("open").onclick=()=>$("file").click();
    $("file").onchange=async()=>{
        const f=$("file").files[0];if (!f) return;
        try {check(f.size<=2000000,"Project too large");loadProject(JSON.parse(await f.text()));$("presets").selectedIndex=-1;}
        catch(e){status(e.message,true);}
        $("file").value="";
    };
    $("track").onchange=paint;
    $("wave").onpointermove=e=>{
        const n=Math.min(trace.length-first,span||trace.length);
        hover=first+Math.floor((e.offsetX-78)*n/($("wave").clientWidth-90));paint();
    };
    $("zoomIn").onclick=()=>{
        const center=hover>=0?hover:first+Math.floor((span||trace.length)/2);
        span=Math.min(trace.length,Math.max(4,Math.floor((span||trace.length)/2)));
        first=Math.max(0,Math.min(trace.length-span,center-Math.floor(span/2)));paint();
    };
    $("zoomOut").onclick=()=>{span=Math.min(trace.length,(span||trace.length)*2);first=Math.max(0,Math.min(first,trace.length-span));paint();};
    $("back").onclick=()=>{first=Math.max(0,first-Math.ceil(span/2));paint();};
    $("forward").onclick=()=>{first=Math.min(trace.length-(span||trace.length),first+Math.ceil(span/2));paint();};
    window.onresize=paint;
    loadProject(DEMOS[0]);advance(project.cycles);
}
init().catch(e=>status(e.message,true));
