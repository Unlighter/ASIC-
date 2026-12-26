"use strict";
// Independent browser implementation of the binary format and lane boundary.
// Never interpret the user's source as JavaScript.
const Rivet = (() => {
  const math = ["load", "xor", "add", "and", "reply", "fold", "sample", "recall"];
  function assemble(source) {
    const labels = new Map(), rows = [], words = [];
    let od = 0, line = 0;
    const fail = message => { throw Error("Line " + line + " · " + message); };
    function num(text, high, low=0) {
      if (!/^(?:0+|[1-9]\d*|0x[\da-f]+|0b[01]+|0o[0-7]+)$/.test(text) ||
          !(+text >= low && +text <= high)) fail("Expected " + low + "…" + high);
      return Number(text);
    }
    function pins(text) {
      if (!/^[01z]{4}$/.test(text)) fail("Use four states, P3 first, e.g. zz01");
      return [...text].reduce((v, p) => 2*v + (p === "z" ? 0 : 16 + Number(p)), 0);
    }
    for (const raw of source.toLowerCase().split("\n")) {
      line++;
      const s = raw.split("#")[0].trim();
      if (!s) continue;
      const tokens = s.split(/\s+/);
      if (tokens[0].endsWith(":")) {
        const key = tokens.shift().slice(0,-1);
        if (!/^[\p{ID_Start}_]\p{ID_Continue}*$/u.test(key) || labels.has(key))
          fail("Invalid or duplicate label");
        labels.set(key, rows.length);
      }
      if (!tokens.length) continue;
      if (!rows.length && tokens[0] === ".od" && tokens.length === 2) od = num(tokens[1],15);
      else rows.push({line, op:tokens.shift(), args:tokens, raw:raw.trim()});
    }
    if (rows.length < 2 || rows.length > 32 || rows[0].op !== "gate")
      fail("Start with a gate, then 1…31 instructions");
    if (!["end","publish","jump"].includes(rows.at(-1).op)) fail("Missing terminal instruction");

    for (const row of rows) {
      line = row.line;
      const {op,args} = row, [a,b,c,d] = args;
      const check = n => { if (args.length !== n) fail(op + " takes " + n + " operands"); };
      const pin = () => num(a,3) << 10, flag = () => num(b,1) << 9;
      const delay = (t,max) => num(t,max,1)-1;
      function branch(label) {
        const target = labels.get(label);
        if (!(target > 0 && target < rows.length)) fail("Invalid destination " + label);
        return target;
      }
      let w;
      switch (op) {
        case "gate": {
          check(2);
          const mode = ["auto","tx","rx","duplex"].indexOf(a);
          if (words.length || mode < 0) fail("Invalid gate");
          w = mode*256 + pins(b); break;
        }
        case "drive": check(2); w = 0x1000 | delay(b,16)<<8 | pins(a); break;
        case "sleep": check(1); w = 0x2000 | delay(a,4096); break;
        case "wait": check(3); w = 0x3000 | pin() | flag() | delay(c,512); break;
        case "check": check(2); w = 0x4000 | pin() | flag(); break;
        case "in": case "out":
          check(3);
          if (!["lsb","msb"].includes(b)) fail("Expected msb or lsb");
          w = (op === "out" ? 0x5000 : 0x6000) | pin() | (b === "lsb" ? 512 : 0) | delay(c,512);
          break;
        case "count": check(1); w = 0x7000 | num(a,255,1); break;
        case "loop": case "jump":
          check(1); w = (op === "loop" ? 0x8000 : 0xa000) | branch(a); break;
        case "if": check(3); w = 0x9000 | pin() | flag() | branch(c); break;
        case "save": check(0); w = 0x9100; break;
        case "publish":
          check(0);
          if (!(words[0] & 512)) fail("Gate needs RX space");
          w = 0xb000; break;
        case "set": check(3); w = 0xc100 | pin() | flag() | delay(c,256); break;
        case "bit": case "ybit":
          check(3); w = (op === "bit" ? 0xd000 : 0xd100) | num(a,7)<<5 | flag() | branch(c); break;
        case "width": check(4); w = 0xe000 | pin() | flag() | num(c,15)<<5 | num(d,31,+c); break;
        case "end": check(0); w = 0xf000; break;
        default:
          if (!math.includes(op)) fail("Unknown instruction " + op);
          check(op === "sample" ? 0 : 1);
          w = 0xc000 | math.indexOf(op)<<9 | (args.length ? num(a,255) : 0);
      }
      words.push(w);
    }
    while (words.length < 32) words.push(0);
    return {od,words,rows,bytes:Uint8Array.from([od,...words.flatMap(w=>[w>>8,w&255])])};
  }

  class Lane {
    constructor(image=null) {
      this.tx=[]; this.rx=[]; this.staging=null; this.pending=null;
      this.epoch=0;
      this.install(image);
    }
    install(image) {
      this.image=image;
      if (image) this.epoch=(this.epoch+1)&255;
      this.drive=this.oe=this.fault=this.duration=this.saved=0;
      this.pc=this.delay=this.age=this.used=this.x=this.y=this.count=0;
      this.reserved=false;
    }
    get running() { return !!this.image && !this.fault; }
    step(pins, cmd, value=0) {
      if (cmd===4) return Object.assign(this,new Lane());
      const push=cmd===5 && this.tx.length<4, pop=cmd===6 && this.rx.length>0;
      if (this.pending && (!this.running || !this.pc)) {
        this.install(this.pending);
        this.pending=null;
      } else {
        if (this.running) this.issue(pins);
        if (cmd===1 && !this.pending) this.staging=[];
        if (cmd===2 && this.staging?.length<32) this.staging.push(value);
        if (cmd===3 && this.staging?.length===32) {
          this.pending={od:value&15,words:this.staging};
          this.staging=null;
        }
      }
      if (push) this.tx.push(value&255);
      if (pop) this.rx.shift();
    }
    output(oe,drive) {
      this.drive=drive & ~this.image.od & 15;
      this.oe=oe & ~(drive & this.image.od) & 15;
    }
    abort(code) {
      this.fault=code;
      this.duration=this.used;
      this.drive=this.oe=0;
    }
    issue(pins) {
      const w=this.image.words[this.pc], op=w>>12, k=w&255, p=w>>10&3;
      const mask=1<<p, bit=w>>9&1, sense=pins>>p&1, target=w&31;
      if (!this.pc) {
        if (op) return this.abort(1);
        this.output(w>>4,w);
        if ((w&256 && !this.tx.length) || (w&512 && this.rx.length===4)) return;
        this.used=this.age=this.delay=this.y=this.count=0;
        this.x=w&256 ? this.tx.shift() : 0;
        this.reserved=!!(w&512);
        this.pc=1;
        return;
      }
      if (this.used===65535) return this.abort(2);
      if (this.delay) { this.delay--; this.used++; return; }
      let next=(this.pc+1)&31, age=0;
      const set = b => this.output(this.oe|mask,(this.drive & ~mask) | b<<p);
      switch (op) {
        case 0: return this.abort(1);
        case 1: this.output(w>>4,k); this.delay=w>>8&15; break;
        case 2: this.delay=w&4095; break;
        case 3:
          if (sense!==bit) {
            if (this.age >= (w&511)) return this.abort(3);
            next=this.pc; age=this.age+1;
          }
          break;
        case 4: if (sense!==bit) return this.abort(4); break;
        case 5:
          set(bit ? this.x&1 : this.x>>7);
          this.x=bit ? this.x>>1 : this.x<<1&255;
          this.delay=w&511; break;
        case 6:
          this.y=bit ? this.y>>1 | sense<<7 : this.y<<1&255 | sense;
          this.delay=w&511; break;
        case 7: this.count=k; break;
        case 8:
          if (!this.count) return this.abort(5);
          if (--this.count) next=target;
          break;
        case 9:
          if (w&256) this.saved=this.y;
          else if (sense===bit) next=target;
          break;
        case 10: next=target; break;
        case 11: case 15:
          if (op===11) {
            if (!this.reserved || this.rx.length===4) return this.abort(6);
            this.rx.push((this.epoch&127)<<8 | this.y);
          }
          next=0; this.duration=this.used+1; break;
        case 12:
          if (w&256) { set(bit); this.delay=k; break; }
          switch (w>>9&7) {
            case 0: this.x=k; break;
            case 1: this.y^=k; break;
            case 2: this.y=(this.y+k)&255; break;
            case 3: this.y&=k; break;
            case 4: this.x=this.y^k; break;
            case 5:
              this.y=(this.y<<1&255) ^ ((this.x^this.y)&128 ? k : 0);
              this.x=this.x<<1&255; break;
            case 6: this.y=this.y<<4&255 | pins; break;
            case 7: this.y=this.saved^k; break;
          }
          break;
        case 13:
          if (((w&256 ? this.y : this.x) >> (w>>5&7) & 1)===bit) next=target;
          break;
        case 14:
          if (sense===bit) {
            if (this.age>=target) return this.abort(7);
            next=this.pc; age=this.age+1;
          } else if (this.age<(w>>5&15)) return this.abort(7);
          break;
      }
      this.pc=next; this.age=age; this.used++;
    }
  }
  return {assemble,Lane};
})();
if (typeof module!=="undefined") module.exports=Rivet;
