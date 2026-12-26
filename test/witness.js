// Generate *external* outcomes from the browser's window semantics.
// No RTL counters or state numbers enter the model.
const fs = require("node:fs");
const assert = require("node:assert/strict");
const w = require("../lab/witness.js");
const scenes = require("node:vm").runInNewContext(fs.readFileSync("lab/presets.js","utf8")+"presets");
const fd = fs.openSync("build/windows.txt","w");
let tests=0, seed=0x0095c0de;
function random(n) {
  seed=(Math.imul(1664525,seed)+1013904223)>>>0;
  return Math.floor(seed/4294967296*n);
}
function check(req, res, mask, actual) {
  const r=w.evaluate(req,res,mask,actual);
  const words=req.concat(res);
  const lines=[[words.length,req.length,mask,r.size,r.fault,r.row,r.age,
    r.fault===2?r.expected[r.cycle]*16+actual[r.cycle]:0].join(" "), words.join(" ")];
  for(let i=0;i<r.size;i++)
    lines.push((i<actual.length?16+actual[i]:0)+" "+r.output[i]);
  fs.writeSync(fd,lines.join("\n")+"\n");
  tests++;
  return r;
}
for(const {request,reply,mask,clock} of scenes) {
  const samples=w.expand(request);
  const r=check(request,reply,mask,samples);
  assert.equal(r.fault,0);
  assert.match(w.vcd(r,clock),/\$enddefinitions/);
  assert.equal(w.dump(w.parse(w.dump(request))),w.dump(request));
  for(let i=0;i<samples.length;i+=Math.max(1,Math.floor(samples.length/60))) {
    for(let bit=1;bit<=8;bit*=2) {
      const bad=samples.slice();
      bad[i]^=bit;
      assert.equal(check(request,reply,mask,bad).fault,(bit&mask)?2:0);
    }
  }
  assert.equal(check(request,reply,mask,samples.slice(0,-1)).fault,3);
  assert.equal(check(request,reply,mask,[...samples,0]).fault,4);
}
for(let k=0;k<640;k++) {
  const words=Array.from({length:1+k%64},()=>random(16)*4096+random(8));
  const split=1+random(words.length), mask=1+k%15;
  const req=words.slice(0,split), actual=w.expand(req);
  if(k%4===0) actual[random(actual.length)]^=random(16);
  if(k%4===1) actual.length=1+random(actual.length);
  if(k%4===2) actual.push(random(16));
  check(req,words.slice(split),mask,actual);
}
check([0xffff],[],15,Array(4095).fill(15));
for (const req of [[0xffff,0xf000],Array(64).fill(0xa000),[0]]) {
  check(req,[],15,w.expand(req));
}
assert.throws(()=>w.parse("1234a"));
assert.throws(()=>w.evaluate([1],Array(64).fill(2),1,[0]));
assert.throws(()=>w.evaluate([1],[],0,[0]));
fs.closeSync(fd);
fs.writeFileSync("build/frames.json",JSON.stringify(scenes.map(s=>w.frames(s.request,s.reply,s.mask))));
console.log(tests,"window comparisons");
const burst=require("../lab/burst.js");
fs.writeFileSync("build/bursts.json",JSON.stringify(
  Array.from({length:256},(_,v)=>[burst("fs",v),burst("rmii",v)])));
