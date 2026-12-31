/*
 * Copyright (c) 2026 Aditya Bhoj
 * SPDX-License-Identifier: Apache-2.0
 *
 * Signum - Layer controls, pin traces and timing plots.
 */

"use strict";
const get = id => document.getElementById(id);
const clamp = (value, min, max) => Math.min(max, Math.max(min, value));
const fmt = n => n.toLocaleString("en-US", {maximumFractionDigits: 3});
const menu = get("menu");
menu.onclick = () => menu.setAttribute("aria-expanded", menu.getAttribute("aria-expanded") !== "true");
get("sections").onclick = () => menu.setAttribute("aria-expanded", "false");
document.addEventListener("keydown", e => {
  if (e.key === "Escape" && menu.getAttribute("aria-expanded") === "true") {
    menu.setAttribute("aria-expanded", "false");
    menu.focus();
  }
});
const links = Array.from(document.querySelectorAll("#sections a"));
function highlight() {
  const current = links.filter(a => document.querySelector(a.hash).getBoundingClientRect().top < 130).pop();
  links.forEach(a => a === current ? a.setAttribute("aria-current", "location") : a.removeAttribute("aria-current"));
}
addEventListener("scroll", highlight, {passive:true});
highlight();

const camera = get("camera"), die = get("die");
let tilt = 42, angle = -17, scale = 1, spaced = false, drag;
function project() {
  const small = camera.clientWidth < 435;
  const shift = spaced ? (small ? 13 : 21) : 2;
  die.style.setProperty("--gap", shift+"px");
  die.style.transform = "scale("+scale+") rotateX("+tilt+"deg) rotateZ("+angle+"deg) translateZ("+(-shift*3)+"px)";
  get("separate").setAttribute("aria-pressed", spaced);
  get("separate").textContent = spaced ? "Stack layers" : "Separate layers";
}
function zoom(step) {
  scale = clamp(scale+step, .55, 1.5);
  project();
}
get("minus").onclick = () => zoom(-.1);
get("plus").onclick = () => zoom(.1);
function metalOnly(enabled) {
  die.classList.toggle("m2", enabled);
  get("metal").setAttribute("aria-pressed", enabled);
  get("metal").textContent = enabled ? "All layers" : "Metal2";
}
get("metal").onclick = () => {
  spaced = false;
  metalOnly(!die.classList.contains("m2"));
  project();
};
get("reset").onclick = () => { metalOnly(true); tilt=42; angle=-17; scale=1; spaced=false; project(); };
get("separate").onclick = () => { metalOnly(false); spaced=!spaced; project(); };
camera.onpointerdown = e => {
  camera.setPointerCapture(e.pointerId);
  drag = {x:e.clientX, y:e.clientY, tilt, angle, id:e.pointerId};
};
camera.onlostpointercapture = () => { drag = null; };
camera.onpointermove = e => {
  if (!drag || drag.id !== e.pointerId) return;
  angle = drag.angle + (e.clientX - drag.x) * .4;
  tilt = clamp(drag.tilt - (e.clientY - drag.y)*.45, 0, 82);
  project();
};
camera.onkeydown = e => {
  switch(e.key) {
    case "ArrowUp": tilt = Math.min(82, tilt+5); break;
    case "ArrowDown": tilt = Math.max(0, tilt-5); break;
    case "ArrowRight": angle += 5; break;
    case "ArrowLeft": angle -= 5; break;
    case "+": case "=": zoom(.1); break;
    case "-": zoom(-.1); break;
    case "0": get("reset").click(); break;
    default: return;
  }
  e.preventDefault();
  project();
};
new ResizeObserver(project).observe(camera);

const formats = get("protocol"), wave = get("wave"), slider = get("zoom"), position = get("position");
const frequency = hz => hz >= 1e6 ? fmt(hz/1e6)+" MHz" : fmt(hz/1e3)+" kHz";
function plot() {
  const data = evidence.traces[formats.value];
  const w = wave.clientWidth, h = wave.clientHeight, dpr = devicePixelRatio || 1;
  if (!data || w < 80) return;
  const ctx = wave.getContext("2d");
  wave.width = Math.round(w*dpr);
  wave.height = Math.round(h*dpr);
  ctx.scale(dpr,dpr);
  ctx.font = "12px monospace";
  const span = Math.ceil(data.count/2**slider.value);
  position.disabled = span === data.count;
  const first = Math.round((data.count-span)*position.value/1000);
  const end = first+span;
  const x = k => 53+(w-67)*(k-first)/span;
  const ticks = Math.min(span,w < 460 ? 3 : 6);
  ctx.lineWidth=1;
  for (let i=0;i<=ticks;i++) {
    const k = first+Math.round(i*span/ticks);
    ctx.fillStyle = "#324963";
    ctx.fillRect(x(k),9,1,h-40);
    ctx.fillStyle = "#d6e8ff";
    ctx.textAlign = i===ticks ? "right" : i ? "center" : "left";
    ctx.fillText(k,x(k),h-7);
  }
  ctx.textAlign="left";
  ctx.fillText("Clock",0,h-7);
  data.labels.forEach((label,bit) => {
    const mid = (bit+.5)*(h-33)/data.labels.length+3;
    ctx.strokeStyle = ctx.fillStyle = ["#68efcd","#ffca64","#8dc4ff"][bit];
    ctx.fillText(label,0,mid+4);
    const y = pins => mid+16-32*(pins>>bit&1);
    ctx.beginPath();
    let last = data.changes[0][1], ctxStarted = false;
    for (const [k, pins] of data.changes) {
      if (k <= first) { last = pins; continue; }
      if (k >= end) break;
      if (!((last^pins)>>bit&1)) continue;
      if (!ctxStarted) ctx.moveTo(x(first), y(last));
      ctxStarted = true;
      ctx.lineTo(x(k),y(last));
      ctx.lineTo(x(k),y(pins));
      last = pins;
    }
    if (!ctxStarted) ctx.moveTo(x(first),y(last));
    ctx.lineTo(x(end),y(last));
    ctx.lineWidth=1.8;
    ctx.stroke();
  });
  get("rate").textContent = frequency(data.hz)+" · "+fmt(span*1e6/data.hz)+" µs";
  wave.setAttribute("aria-label",data.title+" pin levels, clocks "+first+" to "+(end-1));
}
function selectFormat() {
  const key = formats.value, data = evidence.traces[key];
  get("decode").textContent = "Sigrok decoded "+data.fields.map(s=>s.trim()).join(" · ")+".";
  get("rerun").href="studio.html#"+data.preset;
  get("trace").href=key+".trace";
  get("spi").href=key+".bin";
  get("project").href=key+".json";
  for (const row of get("runs").rows) row.classList.toggle("active", row.dataset.name === key);
  slider.value=position.value=0;
  plot();
}
Object.entries(evidence.traces).forEach(([key, data])=>{
  formats.add(new Option(data.title,key));
  const row = get("runs").insertRow();
  row.dataset.name = key;
  const button = document.createElement("button");
  button.textContent = data.title;
  button.onclick = ()=>{
    formats.value=key;
    selectFormat();
    location.hash="waveforms";
    get("waveforms").scrollIntoView();
    formats.focus({preventScroll:true});
  };
  row.insertCell().append(button);
  row.insertCell().textContent = data.drawn ? "Draw" : "Extra";
  row.insertCell().textContent = fmt(data.samples);
  row.insertCell().textContent = frequency(data.hz);
});
formats.onchange=selectFormat;
slider.oninput=position.oninput=plot;
new ResizeObserver(plot).observe(wave);
selectFormat();

function predict() {
  const p = +get("period").value, skew = +get("skew").value;
  const m = evidence.margin;
  const pass = m.rows[m.periods.indexOf(p)][m.skew.indexOf(skew)] === "1";
  get("ticks").value = p;
  get("offset").value = skew>0 ? "+"+skew : skew;
  get("result").value = pass ? "Accepted" : "Rejected";
  get("result").classList.toggle("reject",!pass);
}
get("period").oninput=get("skew").oninput=predict;
predict();
