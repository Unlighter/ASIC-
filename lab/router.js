"use strict";
const Relay = (() => {
  const functions = "mov add sub xor and or shl shr swap lt eq rol ror fold reverse not".split(" ");
  function assemble(source) {
    const labels=new Map(), rows=[], words=[];
    source.toLowerCase().split("\n").forEach((raw,i)=>{
      let line=raw.split("#")[0].trim();
      if(line.includes(":")){
        const label=line.slice(0,line.indexOf(":"));
        if(!/^[a-z_][a-z0-9_]*$/.test(label)||labels.has(label))
          throw Error("Line "+(i+1)+" · invalid or duplicate label");
        labels.set(label,rows.length);
        line=line.slice(label.length+1).trim();
      }
      if(line) rows.push({line,n:i+1});
    });
    if(!rows.length||rows.length>64) throw Error("Expected 1–64 instructions");
    for(const {line,n} of rows){
      const [op,...args]=line.split(/\s+/), [a,b,c]=args;
      const fail=msg=>{throw Error("Line "+n+" · "+msg)};
      const check=k=>{if(args.length!==k) fail("Expected "+k+" operands")};
      const index=(s,options)=>{const j=options.split(" ").indexOf(s);if(j<0) fail("Invalid operand "+s);return j};
      const r=s=>index(s,"r0 r1 r2 r3 r4 r5 r6 r7");
      const d=()=>r(a)<<9;
      const target=s=>{const i=labels.get(s);if(i===undefined||i>=64)fail("Unknown label "+s);return i};
      const num=(s,max,min=0)=>{
        if(!/^(?:0|[1-9][0-9]*|0x[0-9a-f]+|0b[01]+|0o[0-7]+)$/.test(s)||+s>max||+s<min)
          fail("Expected "+min+"–"+max);
        return +s;
      };
      let w;
      switch(op){
        case "halt":check(0);w=0;break;
        case "delay":check(1);w=num(a,4097,3)-2;break;
        case "li":case "addi":case "xori":case "andi":
          check(2);w=(1+index(op,"li addi xori andi"))<<12|d()|num(b,255);break;
        case "read":check(2);w=0x6000|d()|index(b,"probe pins flags ticklo tickhi pads");break;
        case "out":check(2);w=0x7000|d()|num(b,15);break;
        case "set":check(2);w=0x7100|num(a,15)<<4|num(b,15);break;
        case "jump":check(1);w=0x8100|target(a);break;
        case "jz":case "jnz":case "djnz":
          check(2);w=(8+index(op,"jz jnz djnz"))<<12|d()|target(b);break;
        case "bit":check(3);w=0xb000|d()|num(b,7)<<6|target(c);break;
        case "recv":case "send":
          check(2);w=(op==="recv"?0xc000:0xd000)|d()|index(b,"a b")<<8;break;
        case "wait":check(2);w=0xe000|num(a,4)<<9|num(b,1)<<8;break;
        case "msb":case "lsb":
          check(2);w=0xf000|d()|(op==="lsb"?256:0)|num(b,4);break;
        default:{
          const f=functions.indexOf(op);
          if(f===-1)fail("Unknown instruction "+op);
          const unary=[6,7,8,11,12,14,15].includes(f);
          check(unary?1:2);
          w=0x5000|d()|(unary?0:r(b)<<5)|f;
        }
      }
      words.push(w);
    }
    while(words.length<64)words.push(0);
    return {words,rows,bytes:Uint8Array.from(words.flatMap(w=>[w>>8,w&255]))};
  }

  class Core {
    constructor(){
      this.registers=new Uint8Array(8);
      this.pc=this.pads=this.ir=this.delay=this.time=0;
      this.execute=this.halted=false;
    }
    request(){
      if(this.execute && (this.ir>>13)===6)
        return {lane:this.ir>>8&1,send:(this.ir>>12)===13,value:this.registers[this.ir>>9&7]};
    }
    step(word,probe,pins,flags,response,host=false,reset=false){
      if(reset)return Object.assign(this,new Core());
      if(this.halted)return;
      const t=this.time;
      this.time=t+1&65535;
      if(this.delay){this.delay--;return}
      if(!this.execute){this.ir=word;this.execute=true;return}
      const i=this.ir, op=i>>12, d=i>>9&7, k=i&255, dest=i&63;
      const regs=this.registers, x=regs[d], y=regs[k>>5&7];
      if(this.request() && (host||response&32768))return;
      if(op===14 && (probe>>d&1)!==(i>>8&1))return;
      this.execute=false;
      this.pc=this.pc+1&63;
      switch(op){
        case 0:
          this.delay=i;
          if(!i){this.halted=true;this.pads=0}
          break;
        case 1:regs[d]=k;break;
        case 2:regs[d]+=k;break;
        case 3:regs[d]^=k;break;
        case 4:regs[d]&=k;break;
        case 5:{
          let rev=0;
          for(let j=0;j<8;j++)rev=rev<<1|(x>>j&1);
          regs[d]=[y,x+y,x-y,x^y,x&y,x|y,x<<1,x>>1,x<<4|x>>4,
            +(x<y),+(x===y),x<<1|x>>7,x>>1|x<<7,x<<1^(x&128?y:0),rev,~x][k&15];
          break;
        }
        case 6:regs[d]=[probe,pins,flags,t,t>>8,this.pads,0,0][k&7];break;
        case 7:this.pads=(this.pads&~k)|((i&256?k>>4:x)&k&15);break;
        case 8:if(!x||i&256)this.pc=dest;break;
        case 9:if(x)this.pc=dest;break;
        case 10:regs[d]--;if(regs[d])this.pc=dest;break;
        case 11:if(x>>(i>>6&7)&1)this.pc=dest;break;
        case 12:regs[d]=response;break;
        case 15:{
          const bit=probe>>(i&7)&1;
          regs[d]=i&256?bit<<7|x>>1:x<<1|bit;
          break;
        }
      }
    }
  }
  return {assemble,Core};
})();
if(typeof module!=="undefined") module.exports=Relay;
