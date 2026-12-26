"use strict";
{
  const el=id=>document.getElementById(id);
  const hex=v=>v.toString(16).padStart(2,"0");
  const stream=a=>a.map(hex).join(" ")||"—";
  const list=el("routeList"),editor=el("routeCode");
  const seed="31 12 23 03 81 83 70 42 32";
  for(const key of Object.keys(routers)) list.add(new Option(key,key));
  const names=["Q0","Q1","Q2","Q3","UART","CS_n","SCK","MOSI"];
  let run;
  const stops=new Set();
  const structured=()=>Object.hasOwn(rules,list.value);
  function compile(){
    const {source,origin}=structured()?compileRelay(editor.value):{source:editor.value};
    const image=Relay.assemble(source);
    return {...image,source,origin:origin||image.rows.map(row=>row.n)};
  }
  function listing(){
    el("routeListing").replaceChildren();
    run.image.rows.forEach((row,pc)=>{
      const entry=document.createElement("button");
      entry.textContent=hex(pc)+"  "+run.image.words[pc].toString(16).padStart(4,"0")+"  "+row.line;
      entry.title="Line "+run.image.origin[pc];
      entry.setAttribute("aria-pressed",stops.has(pc));
      entry.onclick=()=>{
        if(stops.has(pc)) stops.delete(pc); else stops.add(pc);
        entry.setAttribute("aria-pressed",stops.has(pc));
      };
      el("routeListing").append(entry);
    });
  }
  el("routeClear").onclick=()=>{stops.clear();if(run){listing();render()}};
  function guard(f){
    return ()=>{
      try{f()}catch(error){el("routeStatus").textContent=error.message}
    };
  }
  function save(name,data){
    const a=document.createElement("a");
    a.href=URL.createObjectURL(new Blob([data]));a.download=name;a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),1000);
  }
  function laneKeys(){
    return ["uart40_rx",el("routeMode").value==="stream"?"spi0_write":"spi0"];
  }
  function upload(){
    // Start from reset with RX idle. Each line is a separate 32-bit SPI frame.
    const rows=[];
    if(el("routeMode").value!=="queue"){
      laneKeys().forEach((key,i)=>{
        const {words,od}=Rivet.assemble(library[key]),base=i<<7;
        rows.push(packet(base+1),...words.map(w=>packet(base+2,w)),packet(base+3,od));
      });
    }
    const {words}=compile();
    rows.push(packet(32),...words.map(w=>packet(33,w)),packet(48,3),packet(0));
    save(list.value+".hex",rows.join("\n")+"\n");
  }
  function hint(){
    const queue=el("routeMode").value==="queue";
    el("routeHint").textContent="SPI upload from reset · "+(queue?"Relay only. Load compatible lane images separately.":laneKeys().join(" + ")+" + Relay. Keep RX idle while loading.");
  }
  el("routeLoad").onclick=guard(upload);
  function build(){
    hint();
    run=null;
    const image=compile();
    const parseBytes=id=>el(id).value.trim().split(/\s+/).filter(Boolean).map(s=>{
      if(!/^[a-f0-9]{1,2}$/i.test(s))throw Error("Expected hex bytes");
      return parseInt(s,16);
    });
    const bytes=parseBytes("routeData"),other=parseBytes("routeB");
    let last=-1;
    const probe=el("routeProbe").value.trim().split(/\s+/).map(item=>{
      const match=item.match(/^(\d+)=([0-9a-f]{1,2})$/i);
      if(!match||+match[1]<=last||parseInt(match[2],16)>31)throw Error("Use increasing clock=level pairs, levels 00–1f");
      last=+match[1];return [last,parseInt(match[2],16)];
    });
    const wire=el("routeMode").value!=="queue";
    const hz=wire?40000000:+el("routeHz").value;
    if(!Number.isInteger(hz)||hz<1||hz>40000000)throw Error("Use 1–40,000,000 Hz");
    el("routeHz").disabled=wire;
    if(wire)el("routeHz").value="40000000";
    el("routeExtra").hidden=wire;
    run={hz,cpu:new Relay.Core(),image,wire,bytes,other,toA:[],probe,level:0,t:0,out:[],spi:[],bit:0,acc:0,
      trace:[],frame:-1,zoom:false,lanes:laneKeys().map(key=>new Rivet.Lane(Rivet.assemble(library[key])))};
    listing();
    el("routeStatus").textContent="Built "+image.rows.length+" / 64 words";
    el("routeExplain").textContent=wire?"Each group of three UART bytes has 300 extra idle clocks. Full-duplex SPI stops after four unread results. Select write-only SPI for a continuous stream.":"P0–P4 follow the recorded probe schedule. Inputs replay as entered, even if an edit changes the output timing. Build to reset.";
    render();
  }
  function step(){
    const s=run,c=s.cpu;
    if(s.probe.length && s.probe[0][0]===s.t)s.level=s.probe.shift()[1];
    const pos=s.t-40, group=Math.floor(pos/10710), offset=pos%10710;
    const byte=s.bytes[3*group+Math.floor(offset/3470)], bit=Math.floor(offset/347)%10;
    const rx=pos<0||offset>=10410||byte===undefined||bit===9?1:bit===0?0:byte>>(bit-1)&1;
    const req=c.request(),[a,b]=s.lanes;
    let response=0,flags=0;
    if(s.wire) {
      flags=+a.running|b.running<<1|!!a.rx.length<<2|!!b.rx.length<<3|!!a.fault<<4|!!b.fault<<5;
      if(req){
        const lane=s.lanes[req.lane];
        response=req.send?(lane.tx.length<4?0x5a05:0xe005):(lane.rx[0]??0xe006);
      }
    } else {
      flags=3|(s.bytes.length?4:0)|(s.other.length?8:0);
      if(req)response=req.send?0x5a05:((req.lane?s.other:s.bytes).shift()??0xe006);
    }
    if(req?.send && response===0x5a05)(req.lane?s.out:s.toA).push(req.value);
    c.step(s.image.words[c.pc],s.level,s.wire?254|rx:255,flags,response);
    if(s.wire){
      const prev=b.drive;
      s.lanes.forEach((lane,i)=>lane.step(i?15:14|rx,req?.lane===i?(req.send?5:6):undefined,req?.value));
      if(!(b.drive&8) && b.drive&2 && !(prev&2)){
        if(s.frame<0)s.frame=s.t;
        s.acc=s.acc<<1|(b.drive&1);
        if(++s.bit===8){s.spi.push(s.acc);s.acc=s.bit=0}
      }
    }
    s.trace.push(c.pads|(s.wire?rx<<4|(b.drive&8)<<2|(b.drive&2)<<5|(b.drive&1)<<7:s.level<<4));
    s.t++;
  }
  function advance(count){
    if(!run)build();
    if(!Number.isInteger(count)||count<=0||run.t+count>500000)throw Error("Use 1–500,000 clocks or reset");
    if(run.stopped) el("routeStatus").textContent="Resumed";
    const resume=run.stopped;
    run.stopped=false;
    for(let i=0;i<count;i++){
      const cpu=run.cpu;
      if(count>1 && (i||!resume) && !cpu.execute && !cpu.delay && !cpu.halted && stops.has(cpu.pc)){
        run.stopped=true;
        el("routeStatus").textContent="Stopped before PC "+hex(cpu.pc)+" · clock "+run.t;
        break;
      }
      step();
    }
    render();
  }
  function render(){
    const s=run,c=s.cpu, q=c.request(), lanes=s.lanes;
    const line=s.image.origin[c.pc];
    el("routeLine").textContent=line?"Line "+line+" · "+editor.value.split("\n")[line-1].trim():"Padding";
    Array.from(el("routeListing").children).forEach((entry,i)=>entry.classList.toggle("current",i===c.pc));
    const wait=q?(q.send?"Send ":"Receive ")+(q.lane?"B":"A"):c.execute?"Execute":"Fetch";
    el("routeRegs").textContent="PC  "+hex(c.pc)+"   "+(c.halted?"Halted":c.delay?"Delay "+c.delay:wait)+"\n"+
      (s.image.rows[c.pc]?.line||"halt")+"\n\n"+Array.from(c.registers,(x,i)=>"R"+i+"  "+hex(x)+(i%2?"\n":"    ")).join("")+
      "\nQ   "+c.pads.toString(2).padStart(4,"0")+(s.wire?"\n\n"+lanes.map((l,i)=>(i?"B":"A")+"   RX "+l.rx.length+"  TX "+l.tx.length+"  F"+l.fault).join("\n"):"");
    el("routeOut").textContent=stream(s.out);
    el("sentToA").hidden=!s.toA.length;
    el("routeAOut").textContent=stream(s.toA);
    el("wireOut").textContent=s.wire?stream(s.spi):"Queue mode";
    const start=s.zoom?Math.max(0,s.frame-36):0,end=s.zoom?Math.min(s.t,s.frame+226):s.t;
    el("routeZoom").disabled=s.frame<0;
    el("routeMetrics").textContent=s.t.toLocaleString("en")+" clocks · view "+start+"–"+end;
    const x=i=>+(94+706*(i-start)/Math.max(1,end-start)).toFixed(2);
    let svg="";
    for(let n=0;n<(s.wire?8:9);n++){
      const y=34+n*35;
      svg+='<text x="12" y="'+(y-3)+'" fill="#cedae4" font-family="monospace" font-size="16">' +(s.wire||n<4?names[n]:"P"+(n-4))+'</text>' ;
      let path="",old=-1,last=-1;
      for(let i=start;i<end;i++){
        const level=s.trace[i]>>n&1;
        if(level===old)continue;
        const pixel=x(i);
        if(Math.floor(pixel)===last) continue;
        last=Math.floor(pixel);old=level;
        path+=(path?"H"+pixel+"V":"M94 ")+(y-level*18);
      }
      if(path)svg+='<path d="'+path+'H800" stroke="'+(n<4?"#82ebbd":"#ffc577")+'" stroke-width="2" fill="none"/>';
    }
    el("routeWave").setAttribute("viewBox","0 0 820 "+(s.wire?295:330));
    el("routeWave").innerHTML=svg;
  }
  function choose(){
    stops.clear();
    editor.value=structured()?rules[list.value]:routers[list.value];
    el("routeLabel").textContent=structured()?"Structured bytes · .rpy":"Relay assembly";
    el("routeSource").textContent=structured()?"Save .rpy":"Save .rr";
    const sample=routeCases[list.value];
    el("routeData").value=list.value==="bridge"?seed:sample.input[0].map(hex).join(" ");
    el("routeB").value=sample.input[1].map(hex).join(" ");
    el("routeMode").value=list.value==="bridge"?"wire":list.value==="hysteresis"?"stream":"queue";
    el("routeBudget").value=list.value==="bridge"?33000:list.value==="hysteresis"?310000:sample.ticks;
    const match=editor.value.match(/at (\d+) Hz/i);
    const defaults={hx711:4000000,adc:4000000,dht22:4000000};
    el("routeHz").value=match?+match[1]:defaults[list.value]||40000000;
    el("routeProbe").value=sample.probe.map(([i,v])=>i+"="+hex(v)).join(" ");
    build();
  }
  function demo(){list.value="bridge";choose();advance(33000)}
  list.onchange=guard(choose);
  for(const field of [editor,el("routeData"),el("routeB"),el("routeProbe"),el("routeMode"),el("routeHz")]){
    field.oninput=()=>{
      hint();
      if(field===editor) stops.clear();
      el("routeLine").textContent="";
      el("routeListing").replaceChildren();
      el("routeExtra").hidden=el("routeHz").disabled=el("routeMode").value!=="queue";
      run=null;el("routeStatus").textContent="Edited · Run rebuilds from reset"};
  }
  el("wireDemo").onclick=guard(demo);
  el("routeBuild").onclick=guard(build);
  el("routeRun").onclick=guard(()=>advance(+el("routeBudget").value));
  el("routeStep").onclick=guard(()=>advance(1));
  el("routeFit").onclick=guard(()=>{if(run){run.zoom=false;render()}});
  el("routeZoom").onclick=guard(()=>{if(run){run.zoom=true;render()}});
  el("routeSource").onclick=()=>save(list.value+(structured()?".rpy":".rr"),editor.value);
  el("routeAsm").onclick=guard(()=>save(list.value+".rr",compile().source));
  el("routeImage").onclick=guard(()=>save(list.value+".relay",compile().bytes));
  el("routeDump").onclick=guard(()=>{
    if(!run?.t)throw Error("Run the program to capture a trace");
    const ps=t=>Math.round(t*1e12/run.hz);
    const rows=["$timescale 1ps $end","$scope module relay $end"];
    const channels=run.wire?names:[...names.slice(0,4),"P0","P1","P2","P3","P4"];
    channels.forEach((name,i)=>rows.push("$var wire 1 "+i+" "+name+" $end"));
    rows.push("$upscope $end","$enddefinitions $end");
    run.trace.forEach((v,t)=>{
      const change=t?v^run.trace[t-1]:511;
      if(change)rows.push("#"+ps(t));
      for(let n=0;n<channels.length;n++)if(change>>n&1)rows.push(String(v>>n&1)+n);
    });
    rows.push("#"+ps(run.t));save("relay-clocks.vcd",rows.join("\n")+"\n");
  });
  demo();
}
