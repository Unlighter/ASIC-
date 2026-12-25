"use strict";
const hex = (n, digits=1) => n.toString(16).padStart(digits, "0");
const dump = words => words.map(w => hex(w,4)).join(" ");
function parse(text) {
  const items = text.trim().split(/\s+/);
  if (!items.every(w=>/^[0-9a-f]{4}$/i.test(w)) || items.length > 64)
    throw Error("Enter 1–64 four-digit hexadecimal words per field.");
  return items.map(w=>parseInt(w,16));
}
function expand(words) {
  const result = [];
  for (const w of words)
    for (let i=0; i<=(w & 4095); i++) result.push(w>>12);
  return result;
}

// Work from the complete input window. The final low is itself a sample.
// Output values describe the registered bus immediately after each edge.
function evaluate(request, reply, mask, actual) {
  if (!request.length || request.length+reply.length>64) throw Error("Store exceeds 64 rows.");
  if (!Number.isInteger(mask) || mask<1 || mask>15) throw Error("Select a nonzero mask.");
  if (!actual.length) throw Error("An empty window never triggers.");
  const expected = expand(request), suffix = expand(reply);
  let cycle = 0, row = 0, age = 0, fault = 0;
  for (const word of request) {
    for (age=0; age<=(word&4095); age++,cycle++) {
      if (cycle===actual.length) fault=3;
      else if ((expected[cycle]^actual[cycle]) & mask) fault=2;
      if (fault) break;
    }
    if (fault) break;
    row++;
  }
  if (row===request.length && actual.length>cycle) {
    fault=4;
    row--;
    age=0;
  }
  const start=expected.length+1;
  const size=Math.max(start+suffix.length+1, actual.length+2);
  const output = new Uint8Array(size);
  if (!fault) output.set(suffix,start);
  return {expected, actual, fault, cycle, row, age, start, output, size};
}

function packet(op, arg=0) {
  const bytes=[op,arg>>8,arg&255];
  let crc=0;
  for (const byte of bytes) {
    crc ^= byte;
    for (let i=0;i<8;i++) crc=((crc<<1)^((crc&128)?7:0))&255;
  }
  return [...bytes,crc].map(v=>hex(v,2)).join("");
}
function frames(request, reply, mask) {
  const words = request.concat(reply);
  return [packet(32), ...words.map(w=>packet(33,w)), packet(36,mask<<12|request.length),packet(0)];
}
function vcd(result, mhz) {
  const lines=["$timescale 1ps $end","$scope module witness $end",
    "$var wire 1 g gate $end","$var wire 4 e expected [3:0] $end",
    "$var wire 4 a actual [3:0] $end","$var wire 4 o output [3:0] $end",
    "$upscope $end","$enddefinitions $end"];
  const bits=n=>n===undefined?"xxxx":n.toString(2).padStart(4,"0");
  const {size,actual,expected,output}=result;
  for (let i=0;i<size;i++) {
    if (!i || i===size-1 || [actual,expected,output].some(a=>a[i]!==a[i-1]))
      lines.push("#"+Math.round(i*1e6/mhz), (i<actual.length?"1":"0")+"g",
        "b"+bits(expected[i])+" e","b"+bits(actual[i])+" a","b"+bits(output[i])+" o");
  }
  return lines.join("\n")+"\n";
}
if (typeof module!=="undefined") module.exports={expand,parse,dump,evaluate,frames,vcd};
