"use strict";
{
  const el=id=>document.getElementById(id);
  const sliders=[el("pinA"),el("pinB")];
  const colors=["#82ebbd","#ffc577"];
  let record, chosen=0, scale=1, left, width;
  const time=i=>(i*record.period/1000).toLocaleString("en-US",{maximumFractionDigits:3})+" ns";
  const level=(row,t)=>row[1] ^ (row[2].filter(v=>v<=t).length&1);
  function draw() {
    const cursors=sliders.map(s=>Number(s.value));
    const delta=Math.abs(cursors[0]-cursors[1]);
    el("delta").textContent="Δ "+delta+" clocks · "+time(delta);
    el("pinSource").textContent=record.source;
    el("period").textContent=record.samples+" samples · "+time(1)+" per clock";
    const table=el("probeTable");
    table.replaceChildren();
    for (const row of [["Sample",...cursors],...record.lines.map(line=>
        [line[0],...cursors.map(t=>level(line,t))])]) {
      for (const cell of row) {
        const span=document.createElement("span");
        span.textContent=cell; table.append(span);
      }
    }
    width=Math.ceil(record.samples/scale);
    left=Math.min(record.samples-width,Math.max(0,cursors[chosen]-Math.floor(width/2)));
    const x=i=>+(120+860*(i-left)/width).toFixed(3);
    const label=(px,y,t,c="#b5cad8")=>'<text x="'+px+'" y="'+y+'" font-size="17" fill="'+c+'" font-family="monospace">'+t+'</text>';
    let svg="";
    for (let i=0;i<=8;i++) {
      const t=left+Math.round(i*(width-1)/8);
      svg+='<path d="M'+x(t)+' 44V400" stroke="#223641"/>'+label(x(t)-20,429,t);
    }
    record.lines.forEach(([name,start,changes],i)=>{
      const y=74+i*(330/record.lines.length);
      let value=start, path="";
      for (const edge of changes) {
        if (edge<=left) value^=1;
        else if (edge<left+width) {
          if (!path) path="M120 "+(y-value*23);
          value^=1;
          path+="H"+x(edge)+"V"+(y-value*23);
        }
      }
      if (!path) path="M120 "+(y-value*23);
      svg+=label(6,y-5,name)+'<path d="'+path+'H980" stroke="#95c9ff" stroke-width="2" fill="none"/>';
    });
    cursors.forEach((t,i)=>{
      const pos=x(t+0.5);
      sliders[i].previousElementSibling.textContent="Cursor "+"AB"[i]+" · "+t+" · "+time(t)+(chosen===i?"  ◀":"");
      if (pos>=120 && pos<=980) {
        svg+='<path d="M'+pos+' 38V401" stroke="'+colors[i]+'" stroke-width="2"/>';
        svg+=label(pos-5,16+i*17,"AB"[i],colors[i]);
      }
    });
    el("pinScope").innerHTML=svg;
  }
  function reset() {
    record=captures[Number(el("captureList").value)];
    chosen=0; scale=1;
    el("caption").textContent=record.note;
    el("edgeSignal").replaceChildren();
    record.lines.forEach(([name],i)=>el("edgeSignal").add(new Option(name,i)));
    sliders.forEach((s,i)=>{s.max=record.samples-1; s.value=i?record.b:record.a;});
    draw();
  }
  function edge(direction) {
    const edges=record.lines[Number(el("edgeSignal").value)][2];
    const t=sliders[chosen];
    const next=(direction>0?edges:[...edges].reverse()).find(n=>direction*(n-t.value)>0);
    if (next!==undefined) t.value=next;
    draw();
  }
  captures.forEach((r,i)=>el("captureList").add(new Option(r.title,i)));
  el("captureList").onchange=el("pinReset").onclick=reset;
  sliders.forEach((s,i)=>{
    s.onfocus=s.oninput=()=>{ chosen=i; draw(); };
  });
  el("pinScope").onpointerdown=e=>{
    const box=el("pinScope").getBoundingClientRect();
    sliders[chosen].value=left+Math.floor(((e.clientX-box.left)/box.width*1000-120)*width/860);
    draw();
  };
  el("prevEdge").onclick=()=>edge(-1);
  el("nextEdge").onclick=()=>edge(1);
  el("pinPlus").onclick=()=>{ scale=Math.min(record.samples/12,scale*2); draw(); };
  el("pinMinus").onclick=()=>{ scale=Math.max(1,scale/2); draw(); };
  el("pinFit").onclick=()=>{ scale=1; draw(); };
  el("pinVcd").onclick=()=>{
    const rows=["$timescale 1ps $end","$scope module "+record.source+" $end"];
    record.lines.forEach(([name],i)=>rows.push("$var wire 1 s"+i+" "+name.replace(/[^a-z0-9_]/gi,"_")+" $end"));
    rows.push("$upscope $end","$enddefinitions $end");
    const events=new Set([0,record.samples,...record.lines.flatMap(line=>line[2])]);
    for (const t of [...events].sort((a,b)=>a-b)) {
      rows.push("#"+t*record.period);
      record.lines.forEach((line,i)=>{
        if (!t || line[2].includes(t)) rows.push(level(line,t)+"s"+i);
      });
    }
    const a=document.createElement("a");
    a.href=URL.createObjectURL(new Blob([rows.join("\n")+"\n"]));
    a.download=record.source+"-"+el("captureList").value+".vcd";
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),1000);
  };
  reset();
}
