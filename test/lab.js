const fs = require("node:fs");
const assert = require("node:assert/strict");
const {compile, simulate} = require("../lab/scope.js");
const {accept, reject, slack} = require("../examples/knock.json");
const image = compile(accept, reject, slack);
assert.deepEqual(Buffer.from(image.bytes), fs.readFileSync("build/pulse_lock.bin"));
assert.throws(() => compile(accept, accept, slack));
for (let i=1; i<=33; i++) {
  for (let j=1; j<=33; j++) {
    for (let k=1; k<=33; k++) {
      const rows=simulate(image.bounds,[i,j,k]);
      const valid=i>=6 && i<=10 && j>=9 && j<=13 && k>=12 && k<=16;
      assert.equal(rows.some(row=>row.fault), !valid);
      assert.equal(rows.filter(row=>row.out).length, valid?16:0);
      if(valid) assert.equal(rows.findIndex(row=>row.out), i+j+k+2);
    }
  }
}
console.log("Browser encoder matches Python; 35,937 pulse combinations passed");
