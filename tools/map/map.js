/*
 * Copyright (c) 2026 Aditya Bhoj
 * SPDX-License-Identifier: Apache-2.0
 *
 * Signum - Map navigation, evidence panels and live simulation.
 */

"use strict";

const $ = id => document.getElementById(id);
const guide = "https://github.com/Unlighter/Signum/blob/main/docs/architecture.md";
const canvas = $("canvas");
function escapeText(value) {
    const span = document.createElement("span");
    span.textContent = value;
    return span.innerHTML;
}

function table(headers, rows) {
    const header = headers.map(label => "<th>" + escapeText(label) + "</th>").join("");
    const body = rows.map(row => "<tr>" + row.map(item =>
        "<td>" + escapeText(item) + "</td>").join("") + "</tr>").join("");
    return "<table><thead><tr>" + header + "</tr></thead><tbody>" + body + "</tbody></table>";
}

function results(names) {
    return "<ul>" + names.map(name => "<li>" + escapeText(name.replaceAll("_"," ")) + "</li>").join("") + "</ul>";
}


const overview = {
    chip: "Each station has private program memory. A passes data to B, B to C, C to D and D back to A.",
    station: "All four processors use this circuit. The host grants permission before a neighbour can replace an idle program.",
    boot: "Hold UI0 low for host programming or high for flash boot. Both flash slots use the same checks.",
    bridge: "The 50 MHz bridge replays recorded target inputs. At D, R5 = 02 counts two writes and R6 = 01 counts one rejected address.",
    checks: "Build #28 · 65 MHz. Select a block to inspect tests and timing margins. These are post-route calculations. Silicon measurements are pending."
};
const sections = {
    chip:"#program-the-chip", station:"#pins-and-instructions", boot:"#start-without-a-host",
    bridge:"#connect-uart-spi-and-ic-in-one-image", checks:"#official-checks"
};

const notes = {
    chip: {
        spi:"UI0 carries MOSI, UI1 the clock and UI2 active-low select. Use mode 0 and keep SCK at or below one tenth of the system clock.",
        frame:"Raising select commits exactly 32 bits with zero CRC-8 residue. A bad frame has no effect and returns E0FF. UO7 reports framing errors in host-only mode.",
        reply:"The first 16 bits of the next transfer report the previous result. A successful write returns 5A followed by its opcode.",
        miso:"Sample the most significant bit first. The initial reply is 5249 hex. Leave six system clocks between commands.",
        flash:"UI0 is sampled at reset release. With flash connected, hold it high and keep host select high. UI3 receives the serial data.",
        loader:"The loader drives select on UO7, clock on UO1 and MOSI on UO2. All eight bidirectional pads are released during boot.",
        cmd:"Flash owns the command bus during startup. The host takes over afterwards. The high nibble 0, 1, 2 or 3 selects station A, B, C or D.",
        a:"A receives from D and sends to B. In the bridge, A checks the UART start and stop bits before publishing a byte.",
        b:"B receives from A and sends to C. In the bridge, B clocks the SPI request and uses its marker to synchronize C.",
        c:"C receives from B and sends to D. In the bridge, C samples the external SPI reply, then forwards it to D and the UART.",
        d:"D receives from C and sends to A. Keep D idle and release its pins before enabling the two-bit receiver.",
        pa:"A owns UIO0 and UIO1. The bridge listens for UART on UIO0. The Ethernet example drives a pair on these pins.",
        pb:"B owns UIO2 and UIO3. In the bridge they carry MOSI and the SPI clock. The active-high target select uses UO2.",
        pc:"C owns UIO4 and UIO5. In the bridge UIO4 samples MISO and UIO5 sends the UART reply.",
        pd:"D owns UIO6 and UIO7 unless the two-bit receiver is enabled. In the bridge they carry SDA and SCL. Both require pull-ups.",
        out:"UO1–4 normally show the four markers. UO5 indicates any active station and UO6 any active handler. UO4 shows the table bit when the receiver is enabled.",
        sym:"Each valid clock samples UIO6 first and UIO7 second. A sampled low on UI7 ends the frame. Use an external physical interface.",
        rx:"The optional receiver checks a preamble, length, field and Ethernet FCS. A programmable transition table and pair-indexed bit flip are independently selectable.",
        evt:"A sees acceptance, B rejection, C the table output and D each applied bit flip. These signals replace the four local probes on input 2."
    },
    station: {
        host:"Command 2 stores the low half and command 3 completes a word. The station number occupies the upper nibble.",
        prev:"The ring order is A → B → C → D → A. A marker carries one bit separately from the byte mailbox.",
        pins:"Each station sees its own pad pair, one of UI3–6 and the shared UI7 input.",
        write:"A local register holds the pending address and word. The host cannot write an active store. A peer must also have a grant.",
        sample:"Two clocked registers sample the external pins. No instruction is clocked from an external signal.",
        mem:"One 256-word program occupies 1 KiB. The four SRAMs hold 4 KiB in total. An entry address must point inside the loaded image.",
        inbox:"Only one unread byte fits. A sender waits when the next inbox is full. A receiver waits while its inbox is empty.",
        inputs:"The core selects a local pad, probe or receiver event, UI7, the previous marker, mailbox state or the shift register’s high bit.",
        core:"Each 32-bit instruction has a five-bit opcode. The core can branch on a sampled input, drive pins, move a byte or wait for up to 4,096 clocks.",
        drive:"A register drive assigns both output enables and both data bits in the same instruction.",
        math:"The byte ALU supports arithmetic, comparisons and shifts. The program can set the polynomial and seed for the 32-bit CRC accumulator.",
        trap:"A timed-out or failed instruction records the cause and program counter. A program can also raise an explicit alarm.",
        link:"Send moves a byte. Mark changes a separate timing signal. Stage writes a granted word from R3 through R0 and handoff requests launch.",
        pads:"Release an open-drain line by disabling the driver. Reset and flash ownership suppress all output enables.",
        recover:"Recover jumps to a chosen address and rearms the handler. Halt stops execution and releases the pins.",
        peer:"The next station accepts a patch only up to the granted length. A host command takes priority. Handoff waits for the final store write."
    },
    boot: {
        reset:"Choose the boot source before releasing reset. For host-only operation, disconnect flash. When flash is attached, keep the strap high through every reset.",
        primary:"The loader issues SPI command 03 with a 24-bit address. The first slot begins at byte zero. Its header starts with 52 56 02 01 hex.",
        check:"A slot has 2–4,096 frames. Every frame needs a valid CRC-8. The final group launch waits for a CRC-32/MPEG-2 over the header, count and frames.",
        backup:"A rejected image clears the station metadata. The second attempt starts 32 KiB later. Read bit 1 of command 44 hex to check whether it ran.",
        manual:"After two failures the stations are empty and the host can load new programs. Command 44 reports failure in bit 2. Flash select stays high.",
        upload:"Use mode 0. Clear the selected station, upload low and high instruction halves, then set the entry and trap addresses. Wait for all pending writes.",
        launch:"Command 40 hex takes a nonzero four-bit mask. Every selected station must be ready. Command 43 hex returns the readiness bitmap in bits 7–4.",
        run:"All selected stations start on the same clock edge. Command 41 hex stops a selected group. Command 42 flushes mailboxes when all stations are idle."
    },
    bridge: {
        serial:"The host programming bus is separate. The test injects a false start and an invalid stop before three valid 8N1 requests.",
        a:"A checks the start bit at its midpoint. Two malformed requests are counted and discarded. The accepted bytes are 35, 81 and 0F hex.",
        b:"B sends each accepted byte most significant bit first. Its marker drives active-high select on UO2 and gives C a timing reference.",
        target:"The external target replies C2, 55 and 8E hex on UIO4. The studio replays recorded inputs. The RTL test instead responds to live clock edges.",
        c:"C uses B’s marker to line up its samples. The data comes from UIO4. Each captured byte goes to D and to the UART transmitter.",
        tx:"C sends all three replies on UIO5, even when the I²C device rejects its second address.",
        d:"D waits for the clock to be released, then checks both acknowledgements. R5 = 02 counts successful writes and R6 = 01 counts the rejected address.",
        bus:"Both wires need pull-ups. The target stretches the first transfer by 137 clocks and rejects the second address. D issues STOP and the third transaction succeeds."
    },
    checks: {
        rtl:"Build #28 uses commit " + reports.commit.slice(0,7) + ". It has four SRAMs and no artwork. The 50 MHz bridge is a separate reference capture.",
        config:"The source sets a 15.384 ns clock period, 0.250 ns clock uncertainty and 0.750 ns maximum transition. Tighter cell limits still apply.",
        proof:"Lean checks processor traces, flash launch and CRC folding. Yosys SAT checks selected station, receiver and ring properties. The proofs exclude physical timing.",
        sim:"Run make pins for portable memory and make ihp for the IHP models on the current source.",
        cases:"The 33 cases cover the four stations, the I²C peer, five link tests, ten transmitter checks, two Modbus exchanges and eight recovery or boundary cases.",
        flow:"The official ttihp27a flow built this 8 × 4 IHP SG13CMOS5L tile. The archive contains the GDS, netlist, parasitics and timing reports.",
        net:"Functional gate simulations check the routed logic. Select a test to see an example. Static timing analysis checks delay separately.",
        uart:"The gate test sends 35, C1, 00 and FF in hexadecimal together. It checks all four outputs every clock. The separate 1.625 Mbaud studio example uses two 55 bytes on each output.",
        retry:"A bad CRC must produce no Modbus reply. The next valid request must receive the expected response without a reset.",
        route:"The map checks the archive digest, source commit and official run before displaying the results.",
        geometry:"The only macros are four 256-word memories. The supply check covers all 416 SRAM contacts and 36 full-height trunks.",
        sta:"The check uses extracted interconnect and three sets of cell models. Positive margins mean the timing checks passed for those models.",
        gates:results(reports.gates),
        precheck:results(reports.precheck),
        layout:table(["Physical check","Errors"],Object.entries(reports.layout)),
        timing:table(["Corner","Setup (ns)","Hold (ns)"],reports.timing) +
            "<p>The fast corner uses a −55 °C SRAM library.</p>",
        limits:table(["Corner","Slew","Fanout","Cap"],reports.limits) +
            "<p>Official signoff counts. The global slew limit is 0.75 ns. Individual cells can have tighter limits.</p>"
    }
};

let zoom = 1;
const clamp = (x,low,high) => Math.max(low, Math.min(high,x));

function frame(scale, x, y) {
    zoom = clamp(scale, 1, 5);
    const w = width/zoom, h = height/zoom;
    base.width = w;
    base.height = h;
    base.x = clamp(x,0,width-w);
    base.y = clamp(y,0,height-h);
    $("scale").textContent = Math.round(100*zoom)+"%";
    $("minus").disabled = $("fit").disabled = zoom === 1;
    $("plus").disabled = zoom === 5;
    $("left").disabled = base.x<=0;
    $("right").disabled = base.x+w>=width-.01;
    $("up").disabled = base.y<=0;
    $("down").disabled = base.y+h>=height-.01;
    canvas.classList.toggle("zoomed", zoom>1);
}

function pointer(event) {
    const bounds = canvas.getBoundingClientRect();
    return {x:(event.clientX-bounds.left)/bounds.width, y:(event.clientY-bounds.top)/bounds.height};
}

function magnify(scale, pivot={x:.5,y:.5}, dest=pivot) {
    const next = clamp(scale, 1, 5);
    frame(next, base.x+base.width*pivot.x-width/next*dest.x,
          base.y+base.height*pivot.y-height/next*dest.y);
}

function locate(scale) {
    const box = blocks[active].querySelector("rect").getBoundingClientRect();
    const at = pointer({clientX:box.left+box.width/2, clientY:box.top+box.height/2});
    magnify(scale, at, {x:.5,y:.5});
}


const defaultView = () => frame(1,0,0);
let diagram, blocks, base, width, height, active, sheet;

function sizeCanvas() {
    canvas.style.setProperty("--ratio",width+"/"+height);
    canvas.style.setProperty("--maxwidth",Math.max(480,innerHeight*.73*width/height)+"px");
}

function display(key) {
    sheet = key;
    diagram = $("sheet-"+key).content.firstElementChild.cloneNode(true);
    canvas.replaceChildren(diagram);
    base = diagram.viewBox.baseVal;
    width = base.width;
    height = base.height;
    sizeCanvas();
    defaultView();
    blocks = Array.from(diagram.querySelectorAll("[data-node]"));
    $("jump").replaceChildren(new Option("Select a block","-1"));
    blocks.forEach((block,i)=>{
        const label = [...block.querySelectorAll("text")].map(t=>t.textContent).join(" · ");
        $("jump").add(new Option(label,i));
        block.setAttribute("role","button");
        block.setAttribute("aria-label",label);
        block.setAttribute("tabindex","0");
        block.onfocus = () => {
            if (block.matches(":focus-visible") && zoom>1) choose(i,true);
        };
        block.onkeydown = event => {
            if (event.key==="Enter" || event.key===" ") {
                event.preventDefault();
                choose(i,zoom>1 || canvas.clientWidth<700);
            }
        };
    });
    choose(-1);
}

function choose(index, focus=false) {
    active = index;
    const block = blocks[index];
    const key = block?.dataset.node;
    const station = ["a","b","c","d"].indexOf(key);
    $("jump").value = index;
    $("title").textContent = block ? block.getAttribute("aria-label") : $("sheet").selectedOptions[0].text;
    $("detail").innerHTML = block ? notes[sheet][key] : overview[sheet];
    $("inspect").hidden = station<0 || (sheet!=="bridge" && sheet!=="chip");
    $("inspect").onclick = () => openStudio({station});
    let anchor = sections[sheet];
    if (sheet==="chip" && ["sym","evt","rx"].includes(key)) anchor = "#configure-the-receiver";
    let doc = sheet==="station" ? "isa.md" : "architecture.md";
    if (sheet==="checks") {
        doc = "65mhz.md";
        if (["buffers","config"].includes(key)) anchor = "#how-the-layout-changed";
        if (["delay","limits","sta"].includes(key)) anchor = "#timing-cross-check";
        if (["route","geometry"].includes(key)) anchor = "#inspect-the-layout";
        if (key==="proof") {
            doc = "verification.md";
            anchor = "#proof-boundaries";
        }
        if (["sim","cases","gates"].includes(key)) {
            doc = "qualification.md";
            anchor = "#what-the-tests-exercise";
        }
    }
    $("reference").textContent = sheet==="checks" ? "Verification guide" : "Programming guide";
    $("reference").href = guide.replace("architecture.md",doc) + anchor;
    $("previous").disabled = index<=0;
    $("next").disabled = index===blocks.length-1;
    $("focus").disabled = !block;
    blocks.forEach((b,i)=>b.setAttribute("aria-pressed",i===index));
    for (const path of diagram.querySelectorAll("[data-from]")) {
        path.classList.toggle("connected",path.dataset.from===key || path.dataset.to===key);
    }
    if (!block) defaultView();
    else if (focus) locate(zoom>1 ? zoom : 3.1);
}

function focusBlock() {
    if (active>=0) locate(3.1);
}

function move(dx,dy) {
    frame(zoom,base.x+base.width*dx,base.y+base.height*dy);
}

function linkedSheet() {
    const key = location.hash.slice(1);
    $("sheet").value = Object.hasOwn(overview,key) ? key : "chip";
    display($("sheet").value);
}
$("sheet").onchange = e => {
    display(e.target.value);
    if (location.protocol === "https:") history.replaceState(null,"","#"+sheet);
};
window.addEventListener("hashchange", linkedSheet);
window.addEventListener("resize",sizeCanvas);
$("jump").onchange = e => choose(+e.target.value,zoom>1 || canvas.clientWidth<700);
$("previous").onclick = () => choose(active-1,zoom>1 || canvas.clientWidth<700);
$("next").onclick = () => choose(active+1,zoom>1 || canvas.clientWidth<700);
$("focus").onclick = focusBlock;
$("fit").onclick = defaultView;
$("plus").onclick = () => magnify(zoom*1.35);
$("minus").onclick = () => magnify(zoom/1.35);
$("left").onclick = () => move(-.2,0);
$("right").onclick = () => move(.2,0);
$("up").onclick = () => move(0,-.2);
$("down").onclick = () => move(0,.2);
$("svg").onclick = () => {
    const a = document.createElement("a");
    const source = new XMLSerializer().serializeToString($("sheet-"+sheet).content.firstElementChild);
    a.href = URL.createObjectURL(new Blob([source], {type:"image/svg+xml"}));
    a.download = "Signum-"+sheet+".svg";
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),3000);
};

canvas.addEventListener("keydown",event=>{
    const keys = {
        "+":()=>magnify(zoom*1.35), "=":()=>magnify(zoom*1.35),
        "-":()=>magnify(zoom/1.35), "0":()=>frame(1,0,0), "f":focusBlock,
        ArrowLeft:()=>frame(zoom,base.x-base.width*.15,base.y),
        ArrowRight:()=>frame(zoom,base.x+base.width*.15,base.y),
        ArrowUp:()=>frame(zoom,base.x,base.y-base.height*.15),
        ArrowDown:()=>frame(zoom,base.x,base.y+base.height*.15)
    };
    if (event.ctrlKey || event.metaKey || event.altKey || !Object.hasOwn(keys,event.key)) return;
    event.preventDefault();
    keys[event.key]();
});
canvas.addEventListener("wheel", event=>{
    if (event.ctrlKey || event.metaKey) return;
    event.preventDefault();
    const delta = event.deltaY*(event.deltaMode===1 ? 18 : 1);
    magnify(zoom*Math.exp(-clamp(delta,-180,180)/480),pointer(event));
}, {passive:false});

// Keep the midpoint of a pinch attached to the same point in chip coordinates.
const fingers = new Map();
function gesture() {
    const [a,b] = fingers.values();
    if (!b) return {center:a, span:1};
    return {center:{x:(a.x+b.x)/2,y:(a.y+b.y)/2},
            span:Math.max(.001,Math.hypot((b.x-a.x)*width/height,b.y-a.y))};
}
let tap = null;
canvas.onpointerdown = e=>{
    if (e.button!==0) return;
    const index = blocks.indexOf(e.target.closest("[data-node]"));
    canvas.setPointerCapture(e.pointerId);
    fingers.set(e.pointerId,pointer(e));
    tap = fingers.size===1 ? {index,x:e.clientX,y:e.clientY} : null;
};
canvas.onpointermove = e=>{
    if (!fingers.has(e.pointerId)) return;
    const before = gesture();
    fingers.set(e.pointerId,pointer(e));
    if (tap && Math.hypot(tap.x-e.clientX,tap.y-e.clientY)<5) return;
    tap = null;
    const after = gesture();
    canvas.classList.toggle("dragging",zoom>1);
    magnify(zoom*after.span/before.span,before.center,after.center);
};
canvas.onpointerup = e=>{
    if (tap && tap.index>=0) choose(tap.index,canvas.clientWidth<700 && zoom===1);
    endGesture(e);
};
function endGesture(e) {
    fingers.delete(e.pointerId);
    if (!fingers.size) canvas.classList.remove("dragging");
    tap = null;
}
canvas.onpointercancel = canvas.onlostpointercapture = endGesture;

// Keep the same iframe alive when switching views so edits and traces survive.
const studio = $("studio");
let ready = false, wanted;
function toggle(open) {
    $("map").hidden = open;
    $("show-map").hidden = !open;
    $("show-studio").hidden = $("action").hidden = $("map-tools").hidden = open;
    studio.hidden = !open;
    $("load").hidden = !open || !!ready;
    window.scrollTo(0,0);
}
function inspect() {
    const doc = studio.contentDocument;
    if (wanted && doc.getElementById("presets").value!=="0") {
        $("load").hidden = false;
        $("load").textContent = "The map follows the first preset. Save any edits before switching back to the bridge.";
    } else if (wanted) {
        doc.querySelectorAll("[data-index]")[wanted.station].click();
        doc.documentElement.scrollTop=0;
    }
    studio.contentWindow.dispatchEvent(new Event("resize"));
    wanted = null;
}
function openStudio(step) {
    wanted = step;
    toggle(true);
    if (ready) return inspect();
    if (studio.hasAttribute("srcdoc")) return;
    studio.onload = ()=>{
        const doc = studio.contentDocument;
        const status = doc.getElementById("status");
        if (!status) return;
        const observer = new MutationObserver(check);
        function check() {
            if (status.classList.contains("bad")) {
                $("load").textContent = status.textContent;
                observer.disconnect();
            } else if (status.textContent.startsWith("Clock ")) {
                ready = true;
                $("load").hidden = true;
                $("action").textContent = "Return to bridge";
                observer.disconnect();
                if (!studio.hidden) inspect();
            }
        }
        observer.observe(status,{childList:true,subtree:true,attributes:true});
        check();
    };
    studio.srcdoc = new TextDecoder().decode(Uint8Array.from(atob(studioSource), c=>c.charCodeAt(0)));
}
$("show-map").onclick = ()=>toggle(false);
$("show-studio").onclick = ()=>openStudio(null);
$("action").onclick = () => openStudio({station:3});
$("workflow").href = reports.url;
linkedSheet();
