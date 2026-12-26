"use strict";
{
  const ui=id=>document.getElementById(id);
  const draftKey="rivet.studio.1";
  const defaults=()=>["uart40_tx","uart40_rx"].map((name,i)=>({
    name, code:library[name], fifo:i?"":"a6", stim:"0=f", breaks:[]
  }));
  let drafts=defaults(), selected=0, lanes=[], trace=[], cycle=0, zoom=1;
  let valid=false, animation=null, resumed=false, limit=0;
  const ids=["single","runBoth","push","pop","image","upload","exportVcd"];
  const faults=["","bad opcode","watchdog","timeout","pin mismatch","empty loop","RX overflow","pulse width"];
  function status(text,bad=false) {
    ui("buildStatus").textContent=text;
    ui("buildStatus").classList.toggle("bad",bad);
  }
  function pause() {
    cancelAnimationFrame(animation);
    animation=null;
    ui("pauseBoth").disabled=true;
    for (const id of ids) ui(id).disabled=!valid;
  }
  function project() {
    return JSON.stringify({version:1,drafts,patch:ui("patch").value,
      mhz:frequency(),budget:ui("budget").valueAsNumber},null,2);
  }
  function restore(obj) {
    if (obj?.version!==1 || !Array.isArray(obj.drafts) || obj.drafts.length!==2 ||
        !obj.drafts.every(d=>d && typeof d.name==="string" && typeof d.code==="string" &&
          typeof d.stim==="string" && typeof d.fifo==="string" && Array.isArray(d.breaks) &&
          d.breaks.every(i=>Number.isInteger(i) && i>=0 && i<32)) ||
        !["uart","none","local"].includes(obj.patch) || !(obj.mhz>=1 && obj.mhz<=40) ||
        !(Number.isInteger(obj.budget) && obj.budget>=1 && obj.budget<=65536))
      throw Error("Invalid studio project");
    drafts=obj.drafts;
    ui("patch").value=obj.patch;
    ui("frequency").value=obj.mhz;
    ui("budget").value=obj.budget;
  }
  function save() {
    try { localStorage.setItem(draftKey,project()); }
    catch { ui("persistence").textContent="Browser storage unavailable. Save your source before closing."; }
  }
  try {
    const stored=JSON.parse(localStorage.getItem(draftKey));
    if (stored) restore(stored);
  } catch { /* Source export also works without browser storage. */ }

  function listing() {
    const parent=ui("listing");
    parent.replaceChildren();
    if (!valid) return;
    const lane=lanes[selected], points=drafts[selected].breaks;
    lane.image.rows.forEach(({raw,line},i)=>{
      const button=document.createElement("button");
      button.textContent=(points.includes(i)?"● ":"  ")+String(i).padStart(2,"0")+
        " "+hex(lane.image.words[i],4)+"  "+raw;
      button.title="Source line "+line+" · "+raw;
      button.classList.toggle("stop",points.includes(i));
      button.classList.toggle("current",lane.pc===i);
      button.onclick=()=>{
        if (points.includes(i)) points.splice(points.indexOf(i),1);
        else points.push(i);
        resumed=false;
        save(); listing();
      };
      parent.append(button);
    });
    ui("usage").textContent=lane.image.rows.length+" / 32 words";
    const row=parent.children[lane.pc];
    if (row && (row.offsetTop-parent.offsetTop<parent.scrollTop ||
        row.offsetTop-parent.offsetTop>parent.scrollTop+parent.clientHeight-30))
      parent.scrollTop=row.offsetTop-parent.offsetTop-80;
  }
  function select(i) {
    selected=i;
    const d=drafts[i];
    ui("laneA").setAttribute("aria-pressed",String(!i));
    ui("laneB").setAttribute("aria-pressed",String(!!i));
    ui("editor").value=d.code;
    ui("library").value=d.name;
    ui("fifo").value=d.fifo;
    ui("stim").value=d.stim;
    ui("popped").textContent="";
    listing();
    if (valid) render();
  }
  function edit() {
    valid=false; pause();
    const d=drafts[selected];
    Object.assign(d,{code:ui("editor").value,stim:ui("stim").value,fifo:ui("fifo").value});
    if (library[d.name]!==d.code) d.name=ui("library").value="";
    save();
    status("Edited · build to run");
    for (const id of ["timeline","registers","inspect","usage","listing","clockCount"]) ui(id).replaceChildren();
    ui("scrub").disabled=true;
    ui("exportVcd").disabled=true;
  }

  function parseLane(d) {
    const lane=new Rivet.Lane(Rivet.assemble(d.code));
    const bytes=d.fifo.trim().split(/\s+/).filter(Boolean);
    if (bytes.length>4 || bytes.some(b=>!/^[0-9a-f]{1,2}$/i.test(b)))
      throw Error("Use up to four hex bytes separated by spaces");
    lane.tx=bytes.map(b=>parseInt(b,16));
    lane.events=new Map();
    for (const item of d.stim.trim().split(/\s+/)) {
      const m=/^(\d+)=([0-9a-f])$/i.exec(item);
      if (!m) throw Error("Use input pairs like 0=f 12=0");
      lane.events.set(+m[1],parseInt(m[2],16));
    }
    if (!lane.events.has(0)) throw Error("Set the initial input at clock 0");
    lane.external=lane.events.get(0);
    lane.pipe=[lane.external,lane.external];
    return lane;
  }
  function build() {
    edit();
    let which=0;
    try {
      lanes=drafts.map((d,i)=>{ which=i; return parseLane(d); });
      cycle=0; trace=[]; zoom=1; resumed=false;
      valid=true;
      ui("scrub").disabled=false;
      ui("popped").textContent="";
      status("Built · ready");
      pause(); render();
      return true;
    } catch (error) {
      select(which);
      status("AB"[which]+" · "+error.message,true);
      return false;
    }
  }
  function tick(command,byte) {
    const patch=ui("patch").value;
    const pins=lanes.map((s,i)=>{
      if (s.events.has(cycle)) s.external=s.events.get(cycle);
      const delayed=s.pipe.shift();
      if (patch==="local") return delayed;
      if (patch==="uart" && i===1) return s.external&14 | delayed&1;
      return s.external;
    });
    const row=lanes.map((s,i)=>{
      const pc=s.pc;
      s.step(pins[i],selected===i?command:undefined,byte);
      return {pc,pins:pins[i],drive:s.drive,oe:s.oe,x:s.x,y:s.y,saved:s.saved};
    });
    lanes.forEach((s,i)=>{
      const driver=patch==="uart" && i===1 ? lanes[0] : s;
      s.pipe.push(driver.drive&driver.oe | s.external & ~driver.oe);
    });
    trace.push(row);
    cycle++;
  }
  function frame() {
    const stop=Math.min(cycle+512,limit);
    while (cycle<stop) {
      const id=lanes.findIndex((s,i)=>!s.delay && drafts[i].breaks.includes(s.pc));
      if (id!==-1 && !resumed) {
        status("Break · "+"AB"[id]+" PC "+lanes[id].pc);
        resumed=true; pause(); render(); return;
      }
      resumed=false;
      tick();
      if (lanes.some(s=>s.fault)) break;
    }
    if (cycle>=limit || lanes.some(s=>s.fault)) {
      pause(); status("Stopped"); render();
    } else {
      ui("clockCount").textContent=cycle+" clocks";
      animation=requestAnimationFrame(frame);
    }
  }
  function run() {
    const amount=ui("budget").valueAsNumber;
    if (!Number.isInteger(amount) || amount<1 || amount>65536)
      return status("Run 1…65,536 clocks",true);
    if (cycle+amount>262144) return status("Trace full · rebuild to reset",true);
    limit=cycle+amount;
    for (const id of ids) ui(id).disabled=true;
    ui("pauseBoth").disabled=false;
    status("Running"); frame();
  }
  function step(cmd,byte) {
    if (cycle>=262144) return status("Trace full · rebuild to reset",true);
    resumed=false; tick(cmd,byte); status("Stepped"); render();
  }
  const queue=q=>q.map(n=>hex(n&255,2)).join(" ")||"—";
  function render() {
    ui("clockCount").textContent=cycle.toLocaleString()+" clocks";
    ui("registers").textContent=lanes.map((s,i)=>{
      if (s.fault) status("AB"[i]+" · "+faults[s.fault],true);
      return "AB"[i]+"  PC "+String(s.pc).padStart(2,"0")+"   hold "+s.delay+"   N "+s.count+
        "\nX "+hex(s.x,2)+"   Y "+hex(s.y,2)+"   saved "+hex(s.saved,2)+
        "\nTX "+queue(s.tx)+"\nRX "+queue(s.rx)+"\nOE "+hex(s.oe)+"   out "+hex(s.drive)+"   age "+s.age;
    }).join("\n\n");
    listing();
    ui("scrub").max=Math.max(0,cycle-1);
    ui("scrub").value=ui("scrub").max;
    ui("exportVcd").disabled=!cycle;
    plot();
  }
  let left=0, span=0;
  function plot() {
    if (!valid) return;
    const t=+ui("scrub").value;
    span=Math.max(1,Math.ceil(cycle/zoom));
    left=Math.max(0,Math.min(cycle-span,t-Math.floor(span/2)));
    const x=i=>+(70+(i-left)*555/span).toFixed(2);
    const text=(a,b,s)=>'<text x="'+a+'" y="'+b+'" fill="#aec3d0" font-family="monospace" font-size="13">'+s+'</text>';
    let svg="";
    for (let i=0;i<=5;i++) {
      const pos=70+111*i;
      svg+='<path stroke="#22323b" d="M'+pos+' 0v239"/>'+text(pos-20,257,Math.round(left+span*i/5));
    }
    const signals=[["A in",0,"pins",0],["A0",0,"drive",0],["A1",0,"drive",1],
      ["A2",0,"drive",2],["A3",0,"drive",3],["B in",1,"pins",0],
      ["B0",1,"drive",0],["B1",1,"drive",1],["B2",1,"drive",2],["B3",1,"drive",3]];
    signals.forEach(([name,lane,key,bit],j)=>{
      const base=21+23*j;
      svg+=text(9,base,name);
      let path="",last;
      for (let i=left;i<left+span && i<cycle;i++) {
        const s=trace[i][lane];
        const v=key==="drive" && !(s.oe>>bit&1) ? 0.5 : s[key]>>bit&1;
        if (v!==last) path+=(path?"H"+x(i)+"V":"M"+x(i)+" ")+(base-14*v);
        last=v;
      }
      if (path) svg+='<path fill="none" stroke="'+(lane?"#9ecafa":"#82ebbd")+'" stroke-width="1.6" d="'+path+"H625"+'"/>';
    });
    if (cycle) svg+='<path stroke="#ffc577" d="M'+x(t+0.5)+' 0v238"/>';
    ui("timeline").innerHTML=svg;
    ui("inspect").textContent=cycle ?
      "t="+t+" · "+(t/frequency()).toFixed(3)+" µs · "+trace[t].map((s,i)=>
        "AB"[i]+" PC "+s.pc+" in "+hex(s.pins)+" out "+hex(s.drive)+"/"+hex(s.oe)).join(" · ") :
      "Run the UART demo. Look for a6 in B’s RX queue.";
  }
  function frequency() { return Math.max(1,Math.min(40,+ui("frequency").value||40)); }
  function exportTrace() {
    const lines=["$timescale 1ps $end","$scope module lanes $end"];
    const buses=["pc","pins","drive","oe","x","y","saved"];
    for (const l of "AB") for (const [i,name] of buses.entries())
      lines.push("$var wire "+[5,4,4,4,8,8,8][i]+" "+l+i+" "+l+"_"+name+" $end");
    lines.push("$upscope $end","$enddefinitions $end");
    trace.forEach((row,t)=>{
      const changes=[];
      row.forEach((s,i)=>buses.forEach((key,j)=>{
        if (!t || s[key]!==trace[t-1][i][key])
          changes.push("b"+s[key].toString(2)+" "+"AB"[i]+j);
      }));
      if (changes.length) lines.push("#"+Math.round(t*1e6/frequency()),...changes);
    });
    download("lanes.vcd",lines.join("\n")+"\n");
  }
  function download(name,data) {
    const a=document.createElement("a");
    a.href=URL.createObjectURL(new Blob([data]));
    a.download=name; a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),1000);
  }
  ui("library").add(new Option("Custom source",""));
  for (const name of Object.keys(library)) ui("library").add(new Option(name,name));
  ui("library").onchange=()=>{
    const name=ui("library").value;
    if (!name) return;
    ui("editor").value=library[name];
    drafts[selected].name=name;
    drafts[selected].breaks=[];
    edit();
  };
  ui("openProject").onclick=()=>ui("projectInput").click();
  ui("saveProject").onclick=()=>download("studio.json",project());
  ui("projectInput").onchange=async e=>{
    const file=e.target.files[0];
    if (!file) return;
    e.target.value="";
    if (file.size>524288) return status("Project exceeds 512 KiB",true);
    try {
      restore(JSON.parse(await file.text()));
      select(0); build();
    } catch { status("Invalid studio project",true); }
  };
  ui("openCode").onclick=()=>ui("pickCode").click();
  ui("pickCode").onchange=async e=>{
    const file=e.target.files[0];
    if (!file) return;
    if (file.size>65536) return status("Source exceeds 64 KiB",true);
    ui("editor").value=await file.text();
    e.target.value=""; edit();
  };
  for (const id of ["editor","stim","fifo","patch"]) ui(id).oninput=edit;
  ui("laneA").onclick=()=>select(0);
  ui("laneB").onclick=()=>select(1);
  ui("buildBoth").onclick=build;
  ui("editor").onkeydown=e=>{
    if (e.key==="Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); build(); }
  };
  ui("restoreDemo").onclick=()=>{
    drafts=defaults(); ui("patch").value="uart"; ui("budget").value=3600;
    ui("frequency").value=40; select(0); if (build()) run();
  };
  // Drive two independently timed masters from the same command list.
  ui("service").onclick=()=>{
    const uart=["0=1"],spi=["0=8"];
    [0x85,0,0].forEach((cmd,i)=>{
      const at=i*8000+350;
      uart.push(at+"=0");
      for (let k=0;k<8;k++) uart.push((at+(k+1)*347)+"="+(cmd>>k&1));
      uart.push((at+9*347)+"=1");
      for (let k=0;k<16;k++) {
        const value=k<8 ? cmd>>(7-k)&1 : 0;
        const start=at+48*k;
        spi.push(start+"="+value,(start+24)+"="+(2+value));
      }
      spi.push((at+768)+"=0",(at+780)+"=8");
    });
    drafts=["counter_spi","counter_uart"].map((name,i)=>({
      name,code:library[name],fifo:"",stim:(i?uart:spi).join(" "),breaks:[]
    }));
    ui("patch").value="none";
    ui("frequency").value=40; ui("budget").value=24000;
    select(0);
    if (build()) {
      for (let i=0;i<24000;i++) tick();
      status("SPI + UART · 85 00 00"); render();
    }
  };
  ui("runBoth").onclick=run;
  ui("pauseBoth").onclick=()=>{ pause(); status("Paused"); render(); };
  ui("single").onclick=()=>step();
  ui("push").onclick=()=>{
    const b=ui("enqueue").value;
    if (!/^[0-9a-f]{1,2}$/i.test(b)) return status("Enter a hex byte",true);
    if (lanes[selected].tx.length===4) return status("TX full",true);
    step(5,parseInt(b,16));
  };
  ui("pop").onclick=()=>{
    const result=lanes[selected].rx[0];
    if (result===undefined) return status("RX empty",true);
    ui("popped").textContent="Read "+hex(result&255,2);
    step(6);
  };
  ui("scrub").oninput=plot;
  ui("frequency").oninput=()=>{ save(); plot(); };
  ui("budget").onchange=save;
  ui("timeline").onpointerdown=e=>{
    const box=ui("timeline").getBoundingClientRect();
    ui("scrub").value=left+Math.floor(((e.clientX-box.left)/box.width*640-70)*span/555);
    plot();
  };
  ui("zoomIn").onclick=()=>{ zoom=Math.min(Math.max(1,cycle/8),zoom*2); plot(); };
  ui("zoomOut").onclick=()=>{ zoom=Math.max(1,zoom/2); plot(); };
  ui("fit").onclick=()=>{ zoom=1; plot(); };
  ui("saveCode").onclick=()=>download("lane"+"AB"[selected]+".rv",drafts[selected].code);
  ui("image").onclick=()=>download("lane"+"AB"[selected]+".bin",lanes[selected].image.bytes);
  ui("upload").onclick=()=>{
    const {words,od}=lanes[selected].image, base=selected<<7;
    const frames=[packet(base+1),...words.map(w=>packet(base+2,w)),packet(base+3,od),packet(base)];
    download("lane"+"AB"[selected]+".hex",frames.join("\n")+"\n");
  };
  ui("exportVcd").onclick=exportTrace;
  select(0);
  if (build() && drafts.every((d,i)=>d.code===defaults()[i].code && d.fifo===defaults()[i].fifo && !d.breaks.length) && ui("patch").value==="uart") {
    for (let t=0;t<3600;t++) tick();
    status("Simulated"); render();
  }
}
