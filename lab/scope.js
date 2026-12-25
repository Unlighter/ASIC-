"use strict";
function compile(yes, no, slack) {
  const n = yes[0]?.length;
  if (!n || !(n % 2) || n > 27) throw Error("Use 1–27 runs, ending high.");
  if (!Number.isInteger(slack) || slack < 0) throw Error("Check tolerance.");
  for (const row of yes.concat(no)) {
    if (row.length !== n || row.some(v => !Number.isInteger(v) || v < 1))
      throw Error("Use the same number of positive widths on each line.");
  }
  const bounds = yes[0].map((_, i) => {
    const column = yes.map(row => row[i]);
    const lo = Math.max(1, Math.min(...column) - slack);
    const hi = Math.max(...column) + slack;
    if (lo > 16 || hi > 32) throw Error("Width field overflow.");
    return [lo, hi];
  });
  if (no.some(row => row.every((v, i) => v >= bounds[i][0] && v <= bounds[i][1])))
    throw Error("A rejected example fits every window. Reduce tolerance or change the examples.");
  const lines = ["gate auto zz0z", "if 0 0 idle"];
  const words = [32, 0x9000 + n + 4];
  bounds.forEach(([l, h], i) => {
    const bit = 1 - i % 2;
    lines.push(["width", 0, bit, l-1, h-1].join(" "));
    words.push(0xe000 | bit << 9 | (l-1) << 5 | (h-1));
  });
  lines.push("set 1 1 16", "set 1 0 1", "idle: end");
  words.push(0xc70f, 0xc500, 0xf000);
  const bytes = new Uint8Array(65);
  words.forEach((w, i) => { bytes[1+i*2] = w >> 8; bytes[2+i*2] = w & 255; });
  return {bounds, lines, bytes};
}

// Evaluate only the straight-line recognizer emitted above.
function simulate(bounds, widths) {
  const runs = widths.flatMap((w, i) => Array(w).fill(1-i%2));
  let pc = 0, age = 0, fault = false, out = 0;
  const rows = [];
  for (const level of [0, ...runs, ...Array(20).fill(0)]) {
    const issued = pc;
    if (!fault && pc !== null) {
      if (pc < 2) pc++;
      else if (pc < 2+bounds.length) {
        const [min, max] = bounds[pc-2];
        if (level === 1-pc%2) fault = ++age >= max;
        else {
          fault = age+1 < min;
          if (!fault) { age = 0; pc++; }
        }
      } else if (pc === 2+bounds.length) {
        out = 1;
        if (++age === 16) pc++;
      } else if (pc === 3+bounds.length) { out = 0; pc++; }
      else pc = null;
    }
    rows.push({level, out, pc:issued, fault});
  }
  return rows;
}

if (typeof module !== "undefined") module.exports = {compile, simulate};
if (typeof document !== "undefined") {
  const el = id => document.getElementById(id);
  let model, widths, rows;
  const read = id => el(id).value.trim().split(/\n/).filter(s=>s.trim())
    .map(s=>s.trim().split(/\s+/).map(Number));
  function draw() {
    const i = +el("cursor").value, row = rows[i], dx = 620/rows.length;
    let svg = "";
    for (let k = 0; k < rows.length; k += Math.max(5, Math.ceil(rows.length/12))) {
      const x = 62+k*dx;
      svg += '<path stroke="#23323d" d="M'+x+' 0v176"/><text font-size="12" x="'+x+'" y="193" fill="#91a4ad">'+k+'</text>';
    }
    for (const [key,y,color,label] of [["level",80,"#82ebbd","IN"],["out",158,"#ffc577","OUT"]]) {
      const d = rows.map(r=>'V'+(y-43*r[key])+'h'+dx).join("");
      svg += '<text fill="'+color+'" x="10" y="'+(y-16)+'">'+label+'</text><path stroke-width="2" fill="none" stroke="'+color+'" d="M62 '+y+d+'"/>';
    }
    el("waves").innerHTML = svg+'<path d="M'+(62+(i+.5)*dx)+' 8v165" stroke="white"/>';
    el("state").textContent = 't='+i+' · '+40*i+' ns · '+(row.pc===null?"capture ended":'PC '+row.pc)+(row.fault?' · released':'');
    [...el("code").children].forEach((line,j)=>line.classList.toggle("on",j===row.pc));
  }
  function update() {
    rows = simulate(model.bounds,widths);
    const bad = rows.findIndex(r=>r.fault), rise = rows.findIndex(r=>r.out);
    el("verdict").textContent = bad<0 ? "Reply · 640 ns" : "Refused · fault 7";
    el("verdict").className = bad<0?"":"bad";
    el("timing").textContent = "Cycle "+Math.max(bad,rise);
    el("cursor").max = rows.length-1;
    el("cursor").value = Math.max(bad,rise);
    draw();
  }
  function sliders() {
    el("runs").replaceChildren();
    model.bounds.forEach(([lo,hi],i)=>{
      const input = document.createElement("input"), label = document.createElement("label");
      input.type="range"; input.min=1; input.max=33; input.id="w"+i;
      input.value=widths[i]; label.htmlFor=input.id;
      label.textContent=(i%2?"Low":"High")+" · "+lo+"–"+hi;
      const value=document.createElement("output");
      value.textContent=widths[i]; label.append(value);
      input.oninput=()=>{value.textContent=widths[i]=+input.value;update();};
      el("runs").append(label,input);
    });
    update();
  }
  function rebuild() {
    try {
      model=compile(read("yes"),read("no"),+el("slack").value);
      el("code").replaceChildren(...model.lines.map((line,i)=>{
        const item=document.createElement("span");
        item.textContent=String(i).padStart(2,"0")+"  "+line; return item;
      }));
      widths=read("yes")[0]; sliders();
    } catch (e) {
      model=null;
      for (const id of ["code","runs","waves","timing","state"]) el(id).replaceChildren();
      el("verdict").textContent=e.message; el("verdict").className="bad";
    }
    for (const id of ["early","late","good","binary","source","cursor"]) el(id).disabled=!model;
  }
  for (const id of ["yes","no","slack"]) el(id).oninput=rebuild;
  el("good").onclick=rebuild;
  el("early").onclick=()=>{widths[0]=Math.max(1,model.bounds[0][0]-1);sliders();};
  el("late").onclick=()=>{widths[0]=model.bounds[0][1]+1;sliders();};
  el("cursor").oninput=draw;
  function save(data,ext) {
    const a=document.createElement("a");
    a.href=URL.createObjectURL(new Blob([data])); a.download="reply."+ext;
    a.click(); setTimeout(()=>URL.revokeObjectURL(a.href),500);
  }
  el("binary").onclick=()=>save(model.bytes,"bin");
  el("source").onclick=()=>save(model.lines.join("\n")+"\n","rv");
  rebuild();
}
