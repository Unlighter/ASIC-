"use strict";
const fs=require("fs"), assert=require("assert");
const {Core,assemble}=require("../lab/router.js");
const library=JSON.parse(fs.readFileSync("build/routers.js","utf8").slice("const routers = ".length,-2));
for(const [key,source] of Object.entries(library)){
  const image=assemble(source);
  assert.deepStrictEqual(Buffer.from(image.bytes),fs.readFileSync("build/"+key+".relay"),key);
}
const core=new Core();
let cycles=0;
for(const line of fs.readFileSync("build/router.txt","utf8").trim().split("\n")){
  const [lhs,rhs]=line.split(" ").map(x=>BigInt("0x"+x));
  const take=(i,k)=>Number(BigInt.asUintN(k,lhs>>BigInt(i)));
  core.step(take(35,16),take(30,5),take(22,8),take(16,6),take(0,16),take(51,1),take(52,1));
  let state=0n;
  for(let j=7;j>=0;j--)state=state*256n+BigInt(core.registers[j]);
  for(const [x,w] of [[core.ir,16],[core.time,16],[core.pc,6],[core.execute,1],
                     [core.halted,1],[core.delay,12],[core.pads,4]]){
    state=state<<BigInt(w)|BigInt(x);
  }
  assert.strictEqual(state,BigInt.asUintN(120,rhs),"clock "+(++cycles));
}
console.log(Object.keys(library).length,"Relay images and",cycles,"processor states agree");
const examples=JSON.parse(fs.readFileSync("build/cases.js","utf8").slice("const routeCases = ".length,-2));
let elapsed=0;
for(const [key,text] of Object.entries(library)){
  const s=examples[key],cpu=new Core(),{words}=assemble(text),output=[[],[]],queue=s.input;
  const levels=new Map(s.probe),pads=[];
  let probe=0,last=-1;
  for(let t=0;t<s.ticks;t++){
    if(levels.has(t))probe=levels.get(t);
    const r=cpu.request();
    const flags=3|(queue[0].length?4:0)|(queue[1].length?8:0);
    let response=0;
    if(r?.send){
      output[r.lane].push(r.value);
      response=0x5a05;
    }else if(r)response=queue[r.lane].shift()??0xe006;
    cpu.step(words[cpu.pc],probe,255,flags,response);
    if(cpu.pads!==last)pads.push([t,last=cpu.pads]);
    elapsed++;
  }
  assert.deepStrictEqual(output,s.output,key);
  assert.deepStrictEqual(pads,s.pads,key);
  assert.deepStrictEqual([...cpu.registers],s.registers,key);
}
console.log(elapsed,"browser test clocks, all pin edges, transfers and final registers agree");
