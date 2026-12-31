/*
 * Copyright (c) 2026 Aditya Bhoj
 * SPDX-License-Identifier: Apache-2.0
 *
 * Signum - Browser assembler and timing directive expansion.
 */

/* Browser assembler. All address checks happen after expanding timed regions. */
"use strict";
const alu = "mov add sub xor and or shl shr swap lt eq rol ror fold reverse not".split(" ");
const ops = "halt li addi xori andi _ read drive jz jnz djnz bit recv send wait delay poly seed load_shift mark edge sample transmit shiftout alarm recover fork expect stage handoff msb".split(" ");
const ports = "inputs shift cause epc errors pads handling _ crc0 crc1 crc2 crc3".split(" ");
function check(ok, message) { if (!ok) throw Error(message); }
function number(s, bits=32, minimum=0) {
    let x=Number(s);
    check(/^(?:0|[1-9]\d*|0x[\da-f]+|0b[01]+|0o[0-7]+)$/i.test(s) && x>=minimum && x<2**bits,
          "Expected "+minimum+"…"+(2**bits-1)+", got "+s);
    return x;
}
function reg(s) {
    check(/^r[0-7]$/.test(s),"Expected r0…r7");
    return +s[1];
}
function pads(s) {
    check(/^[z01]{2}$/.test(s),"Expected a pin pair such as z1");
    const level=c=>c==="z" ? 0 : 4+Number(c);
    return 2*level(s[0])+level(s[1]);
}
function duration(s) {
    const n=number(s,13,1);
    check(n<=4096,"Maximum wait is 4096 clocks");
    return n-1;
}
function encode([line,op,args],target) {
    const [a,b,c,d,e]=args;
    let i=ops.indexOf(op);
    const n=alu.includes(op) ? 2 : op==="jump" ? 1 :
        [0,2,2,2,2,-1,2,1,2,2,2,3,2,2,3,1,1,1,1,1,5,5,5,5,1,1,3,2,1,1,2][i];
    check(n>=0,"Unknown instruction "+op);
    check(args.length===n,op+" expects "+n+" operands");
    if (alu.includes(op)) return 5<<27|reg(a)<<24|reg(b)<<21|alu.indexOf(op);
    if (op==="jump") return 8<<27|1<<20|target(a)<<8;
    const base=i<<27;
    switch(i) {
        case 0: return 0;
        case 1: case 2: case 3: case 4: case 30:
            return base|reg(a)<<24|number(b,i===30?3:8);
        case 6:
            check(ports.includes(b) && b!=="_","Unknown port "+b);
            return base|reg(a)<<24|ports.indexOf(b);
        case 7: return base|(a.startsWith("r") ? reg(a)<<24|1<<20 : pads(a));
        case 8: case 9: case 10: return base|reg(a)<<24|target(b)<<8;
        case 11: return base|reg(a)<<24|number(b,3)<<16|target(c)<<8;
        case 12: case 13: return base|reg(a)<<24|duration(b);
        case 14: case 27: return base|number(a,3)<<24|number(b,1)<<20|(i===14?duration(c):0);
        case 15: case 28: case 29: return base|duration(a);
        case 18: return base|reg(a)<<24;
        case 20: case 21: case 22: case 23:
            return base|number(a,3)<<24|pads(b)<<20|pads(c)<<16|target(d)<<8|target(e);
        case 25: return base|target(a)<<8;
        case 26: return base|number(a,3)<<24|target(b)<<8|target(c);
        default: return base|number(a,i===19?1:8);
    }
}

function assemble(source,hz=50000000) {
    const rows=[], labels=new Map(), directives=new Map(), schedule=[];
    let line=0,rate=0,elapsed=0;
    function add(op,args) {
        check(rows.length<256,"Program exceeds 256 words");
        rows.push([line,op,args]);
        if (rate) {
            check(alu.includes(op) ||
                  "li addi xori andi read drive delay poly seed load_shift mark msb".split(" ").includes(op),
                  "Variable control flow in a timed region");
            elapsed+=op==="delay"?duration(args[0])+1:1;
        }
    }
    try {
        for (const raw of source.split("\n")) {
            line++;
            let t=raw.split("#")[0].split(/[,\s]+/).filter(Boolean);
            if (t[0]?.endsWith(":")) {
                let key=t.shift().slice(0,-1);
                check(/^[A-Za-z_]\w*$/.test(key) && !labels.has(key) && !rate,"Bad or duplicate label");
                labels.set(key,rows.length);
            }
            if (!t.length) continue;
            const op=t.shift();
            if (!op.startsWith(".")) {add(op,t);continue;}
            check(t.length===1,op+" expects one operand");
            let a=t[0];
            if (op===".entry"||op===".trap") {
                check(!directives.has(op),"Duplicate directive");
                directives.set(op,a);
            } else if (op===".poly"||op===".seed") {
                for (let k=24;k>=0;k-=8) add(op.slice(1),[String(number(a)>>>k&255)]);
            } else if (op===".rate") {
                check(!rate && number(a,32,1)<=hz,"Invalid timed region");
                rate=Number(a); elapsed=0;
            } else if (op===".at"||op===".end") {
                check(rate>0,"Missing .rate");
                const tick=number(a,20),goal=Math.round(tick*hz/rate);
                check(elapsed<=goal,"Missed deadline by "+(elapsed-goal)+" clocks");
                schedule.push({line,tick,clock:goal,slack:goal-elapsed});
                while (elapsed<goal) add("delay",[String(Math.min(4096,goal-elapsed))]);
                if (op===".end") rate=0;
            } else throw Error("Unknown directive "+op);
        }
        check(!rate,"Close the timed region with .end");
        check(rows.length,"Empty program");
        function target(key) {
            let addr=labels.get(key)??number(key,8);
            check(addr<rows.length,"Address outside program");
            return addr;
        }
        const words=rows.map(row=>{line=row[0];return encode(row,target)>>>0;});
        const entry=target(directives.get(".entry")??"0");
        const vector=directives.has(".trap")?target(directives.get(".trap")):255;
        check(vector!==255||!directives.has(".trap"),"255 disables trapping");
        return {words,entry,vector,schedule,lines:rows.map(r=>r[0])};
    } catch(e) {throw Error("Line "+line+" · "+e.message);}
}

function frame(op,n) {
    let data=[op,n>>>8&255,n&255],crc=0;
    for (const byte of data) {
        crc^=byte;
        for (let i=0;i<8;i++) crc=((crc<<1)^((crc&128)?7:0))&255;
    }
    return [...data,crc];
}

function stream(images,receiver) {
    const bytes=[];
    if (receiver?.mode) {
        bytes.push(...frame(80,0));
        (receiver.rows||[]).forEach((x,i)=>bytes.push(...frame(128+i,x)));
        ["limit","offset","pattern","injury"].forEach((key,i)=>bytes.push(...frame(81+i,receiver[key]||0)));
        bytes.push(...frame(80,receiver.mode));
    }
    images.forEach(({words,entry,vector},i)=>{
        const put=(op,data)=>bytes.push(...frame(i*16+op,data));
        put(1,0); put(4,vector<<8|entry);
        for (let w of words) {put(2,w&65535);put(3,w>>>16);}
    });
    return Uint8Array.from([...bytes,...frame(64,(1<<images.length)-1)]);
}

function flash(primary,backup=primary) {
    function slot(images) {
        const data=stream(images), n=data.length/4;
        const out=[82,86,2,1,0,0,n>>>8,n&255,...data];
        let crc=-1;
        for (let x of out) {
            crc^=x<<24;
            for (let i=0;i<8;i++) crc=crc<<1^(crc<0?0x04c11db7:0);
        }
        return [...out,crc>>>24,crc>>>16&255,crc>>>8&255,crc&255];
    }
    const image=new Uint8Array(65536).fill(255);
    image.set(slot(primary));image.set(slot(backup),32768);
    return image;
}
if (typeof module!=="undefined") module.exports={check,assemble,stream,flash,frame};
