"use strict";
const fs=require("node:fs"), assert=require("node:assert/strict");
const {assemble,Lane}=require("../lab/machine.js");
const sources=fs.readdirSync("firmware").filter(p=>p.endsWith(".rv"));
for (const file of sources) {
  const img=assemble(fs.readFileSync("firmware/"+file,"utf8"));
  assert.deepEqual(Buffer.from(img.bytes),fs.readFileSync("build/"+file.replace(/\.rv$/,".bin")));
}
for (const bad of ["wait 4 1 2","add 256","sample 0","width 1 0 2 1","publish","loop missing"])
  assert.throws(()=>assemble("gate tx zzzz\n"+bad+"\nend"));

let lane, cycle=0;
for (const line of fs.readFileSync("build/cycles.txt","utf8").trimEnd().split("\n")) {
  const [reset,bus,data,pins,want]=line.split(" ");
  const cmd=parseInt(bus,16);
  if (reset==="1") lane=new Lane();
  else lane.step(parseInt(pins,16),cmd&128 ? cmd&127 : undefined,parseInt(data,16));
  const s=lane;
  const prefix=(((s.epoch*32+s.pc)*16+s.fault)*16+s.drive)*16+s.oe;
  const head=((prefix*8+s.tx.length)*8+s.rx.length)*2+Number(s.running);
  const hex=(n,w)=>n.toString(16).padStart(w,"0");
  const got=hex(head,8)+hex(s.duration,4)+hex(s.x,2)+hex(s.y,2)+hex(s.saved,2)+hex(s.rx[0]||0,4);
  assert.equal(got,want,"Browser diverged at cycle "+(++cycle));
}
console.log("Browser ·",sources.length,"images and",cycle,"lane edges agree");
