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
