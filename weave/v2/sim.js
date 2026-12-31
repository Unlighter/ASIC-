/*
 * Copyright (c) 2026 Aditya Bhoj
 * SPDX-License-Identifier: Apache-2.0
 *
 * Signum - WebAssembly simulation and pin sampling.
 */

/* Keep all control, pin synchronizers, handshakes and CPU logic in the
   synthesized circuit. The debugger can preload an idle image directly. */
"use strict";
class Circuit {
    static async create(design) {
        const packed=Uint8Array.from(atob(design.wasm),x=>x.charCodeAt(0));
        const bytes=new Blob([packed]).stream().pipeThrough(new DecompressionStream("gzip"));
        const {instance}=await WebAssembly.instantiate(await new Response(bytes).arrayBuffer());
        return new Circuit(design,instance.exports);
    }
    constructor(design,chip) {
        this.chip=chip;
        this.data=new Uint8Array(chip.memory.buffer);
        this.nets=design.nets;
        this.stations=design.stations;
    }
    read(bus) {
        if (typeof bus==="string") bus=this.nets[bus];
        let n=0;
        for (let i=bus.length-1;i>=0;i--) n=2*n+(this.data[bus[i]]||0);
        return n;
    }
    set(bus,n) {
        if (typeof bus==="string") bus=this.nets[bus];
        bus.forEach((b,i)=>this.data[b]=n>>>i&1);
    }
    init(idle,strap=0) {
        this.data.fill(0);
        this.set("uio_in",idle);
        this.set("ui_in",4|strap);
        this.set("ena",1);
        this.clock(12);
        this.set("rst_n",1);
        this.clock(12);
    }
    clock(n) {
        while (n-->0) {this.chip.eval();this.chip.edge();}
        this.chip.eval();
    }
    upload(bytes) {
        for (let j=0;j<bytes.length;j++) {
            for (let k=7;k>=0;k--) {
                const bit=(bytes[j]>>>k)&1;
                this.set("ui_in",bit); this.clock(5);
                this.set("ui_in",2|bit); this.clock(5);
            }
            if (j%4===3) {
                this.set("ui_in",0); this.clock(5);
                this.set("ui_in",4);
                for (let k=0;k<6;k++) {
                    this.clock(1);
                    if (this.read("active")) return;
                }
            }
        }
    }
    preload(images) {
        images.forEach(({words,entry,vector},i)=>{
            this.set(this.stations[i].length,words.length);
            this.set(this.stations[i].entry,entry);
            this.set(this.stations[i].vector,vector);
            words.forEach((w,j)=>{
                for (let b=0;b<32;b++) this.data[32768+i*8192+j*32+b]=w>>>b&1;
            });
        });
        this.upload(frame(64,(1<<images.length)-1));
    }
    boot(bytes) {
        let prev=0, bits=0, address=0;
        for (let t=0;t<2200000;t++) {
            const out=this.read("uo_out");
            if (out&128) {bits=0;address=0;}
            else {
                if (out&2 && !prev) {
                    if (bits<32) address=(address*2+((out>>2)&1))>>>0;
                    bits++;
                }
                if (!(out&2) && prev && bits>=32) {
                    const index=(address&0xffffff)+Math.floor((bits-32)/8);
                    const bit=((bytes[index]??255) >>> (7-bits%8))&1;
                    this.set("ui_in",5|bit<<3);
                }
            }
            prev=out&2;
            this.clock(1);
            if (this.read("loader.state")===9) return t+1;
        }
        throw Error("Flash transfer timed out");
    }
    start(images,idle,mode,receiver) {
        this.init(idle,mode==="flash"?1:0);
        if (receiver?.mode && mode!=="spi") {
            check(mode!=="flash","Receiver configuration requires host startup");
            for (const name of ["limit","offset","pattern","injury","mode"])
                this.set("receiver."+name,receiver[name]||0);
            (receiver.rows||[]).forEach((x,i)=>this.set("receiver.rows["+i+"]",x));
        }
        if (mode==="flash") this.boot(flash(images));
        else if (mode==="spi") this.upload(stream(images,receiver));
        else this.preload(images);
        check(this.read("active")===(1<<images.length)-1,"No group launch");
    }
    capture() {
        const uo=this.read("uo_out"),oe=this.read("uio_oe");
        return {uo,oe,out:this.read("uio_out"),input:this.read("uio_in"),ui:this.read("ui_in"),
                pc:this.stations.map(s=>this.read(s.pc)),events:this.read("events")};
    }
    advance(pins,ui) {
        this.set("uio_in",pins);
        this.set("ui_in",ui);
        this.clock(1);
        return this.capture();
    }
}
if (typeof module!=="undefined") module.exports=Circuit;
