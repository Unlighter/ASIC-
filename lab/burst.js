"use strict";
// Compile the complete packet before counting runs. An edit changes its
// checksum and can change the storage requirement in either direction.
function burstWords(kind, value) {
  if (!Number.isInteger(value) || value<0 || value>255) throw Error("Use a single byte.");
  const bits=bytes=>bytes.flatMap(b=>Array.from({length:8},(_,i)=>b>>i&1));
  function crc(data,poly,mask) {
    let r=mask;
    for(const b of bits(data)) r=(r>>>1)^((r^b)&1?poly:0);
    return (r^mask)>>>0;
  }
  const wave=[];
  function hold(level,n) {
    for(let i=0;i<n;i++)wave.push(level);
  }
  if(kind==="fs") {
    const check=crc([value],0xa001,65535);
    hold(0,3);
    let state=2,ones=0;
    for(const b of bits([128,195,value,check&255,check>>8])) {
      if(!b)state^=3;
      hold(state|4,3);
      ones=b?ones+1:0;
      if(ones===6){state^=3;hold(state|4,3);ones=0}
    }
    hold(4,6);hold(6,3);
  } else if(kind==="rmii") {
    const body=[2,0,0,0,0,2,2,0,0,0,0,1,136,181,value,...Array(45).fill(0)];
    const check=crc(body,0xedb88320,0xffffffff);
    hold(0,45);
    for(const b of [...Array(7).fill(85),213,...body,check,check>>>8,check>>>16,check>>>24]){
      for(let i=0;i<8;i+=2)hold(4|(b>>i&3),1);
    }
  } else throw Error("Unknown packet type");
  const rows=[];
  for(let i=0;i<wave.length;){
    let end=i+1;
    while(wave[end]===wave[i])end++;
    rows.push(wave[i]<<12|(end-i-1));
    i=end;
  }
  return rows;
}
if(typeof module!=="undefined")module.exports=burstWords;
