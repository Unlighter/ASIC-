"use strict";

const $ = id => document.getElementById(id);
const guide = "https://github.com/Unlighter/ASIC-/blob/main/docs/weave2.md";
const canvas = $("canvas");
const diagram = canvas.querySelector("svg");
const source = new XMLSerializer().serializeToString(diagram);
const blocks = Array.from(diagram.querySelectorAll("[data-node]"));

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

const exchanges = table(["UART in", "SPI reply", "I²C"], [
    ["35","C2","Written"], ["81","55","NACK"], ["0F","8E","Written"]
]);
const bridgeGuide = "#connect-uart-spi-and-i²c-in-one-image";
const steps = {
    studio: {
        title: "Open the studio",
        text: `<p>Follow one byte through four programmable processors on the same 50 MHz chip. The studio runs the bridge on first open.</p>
               <p class="note"><strong>Try this first</strong><br>Select station D after the run. Look for <code>R5 = 02</code> and <code>R6 = 01</code>. Two writes succeeded and one address was rejected.</p>
               <p>Switch back to Map to follow the signals. Your edits stay in the studio.</p>`,
        action: "Run the bridge", station: 3, link: bridgeGuide
    },
    bridge: {
        title: "Load the bridge",
        text: `<p>The first preset connects UART, SPI mode 2 and I²C. Each station has a private 256-word program.</p>
               <p>To run it again, choose <strong>Build &amp; reset</strong>, then <strong>Run</strong>. Change <strong>Preload SRAM</strong> to <strong>Serial upload</strong> to simulate the SPI loader.</p>
               <p class="note">The peer inputs are recorded. The live peer test is available from the project guide.</p>`,
        action: "View the programs", station: 0, link: bridgeGuide
    },
    trace: {
        title: "Run and inspect",
        text: `<p>Compare the three exchanges at the pins. The I²C target rejects its second address. The next transfer succeeds without a reset.</p>${exchanges}
               <p>The analyzer shows 27,040 samples, including the launch. Pick <strong>Output enables</strong> to see when D releases the wires. Use <strong>VCD</strong> to export the trace.</p>`,
        action: "Inspect the trace", station: 3, trace: true, link: "#debug-and-reproduce"
    },
    a: {
        title: "A · Receive UART",
        text: `<p>Station A listens on <code>UIO0</code> at 115,200 baud. It checks the start and stop bits before passing a byte to B.</p>
               <p class="note">A short pulse and a bad stop bit arrive first. Neither reaches the SPI bus. The first accepted byte is <code>35</code> hex.</p>
               <p>Look for two errors in A’s inspector after the bridge finishes.</p>`,
        action: "Inspect station A", station: 0, link: bridgeGuide
    },
    b: {
        title: "B · Transmit SPI",
        text: `<p>B clocks <code>35</code> out on <code>UIO2</code>, most significant bit first. <code>UIO3</code> supplies the 2.5 MHz clock. Select is active high on <code>UO2</code>.</p>
               <p class="note">The dashed arrow carries timing. C takes its data from the external target’s MISO pin.</p>
               <p>This project uses mode 2. The firmware generator also supports modes 0, 1 and 3.</p>`,
        action: "Inspect station B", station: 1, link: bridgeGuide
    },
    c: {
        title: "C · Capture the reply",
        text: `<p>C synchronizes with B’s marker and samples <code>UIO4</code> while B transmits. The first target reply is <code>C2</code> hex.</p>
               <p class="note">C forwards each byte to D and returns it over UART on <code>UIO5</code>. A rejected I²C address does not cancel the UART reply.</p>
               <p>Watch the three replies <code>C2 55 8E</code> in the recorded exchange.</p>`,
        action: "Inspect station C", station: 2, link: bridgeGuide
    },
    d: {
        title: "D · Write over I²C",
        text: `<p>D writes to address <code>0x52</code> at 400 kHz. SDA uses <code>UIO6</code> and SCL uses <code>UIO7</code>. Both require pull-ups on a physical board.</p>
               ${exchanges}
               <p>The first transfer stretches by 137 clocks. After a NACK on the second address, D sends STOP and handles the next byte.</p>`,
        action: "Check D’s counters", station: 3, link: bridgeGuide
    },
    timing: {
        title: "Timing margins",
        text: `<p>All three corners have positive setup and hold slack at a 20 ns period. Values are in nanoseconds.</p>
               ${table(["Corner", "Setup", "Hold"],reports.timing)}
               <p class="note">The fast corner uses a −55 °C SRAM library. The results are static timing estimates for nominal interconnect.</p>
               <p>The earlier 60 MHz attempt failed. This release targets 50 MHz.</p>`,
        link: "#physical-evidence"
    },
    layout: {
        title: "Layout checks",
        text: `<p>KLayout checks the design rules. LVS checks whether the layout and netlist agree.</p>
               ${table(["Final check","Errors"],Object.entries(reports.layout))}
               <p>The geometry checker also confirms 416 SRAM supply contacts and 36 supply trunks.</p>`,
        link: "#physical-evidence"
    },
    precheck: {
        title: "Tiny Tapeout precheck",
        text: `<p>All ${reports.precheck.length} prechecks passed for the Weave 2 submission package.</p>${results(reports.precheck)}`,
        link: "#physical-evidence"
    },
    gates: {
        title: "Functional gate tests",
        text: `<p>All ${reports.gates.length} scenarios passed on the routed netlist. The test names come from the archived report.</p>
               ${results(reports.gates)}
               <p>The bridge replay adds a separate check of 27,040 samples. These simulations exclude physical delays.</p>`,
        link: "#physical-evidence"
    }
};

let active = 0;
const base = diagram.viewBox.baseVal;
const width = base.width;
const height = base.height;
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

function choose(index, focus=false) {
    active = index;
    const step = steps[blocks[index].dataset.node];
    $("jump").value = index;
    $("chapter").textContent = ["01   /   Run the demo","02   /   Follow the byte",
                                 "03   /   Verify the build"][index<3 ? 0 : index<7 ? 1 : 2];
    $("title").textContent = step.title;
    $("detail").innerHTML = step.text;
    $("action").hidden = !step.action;
    $("action").textContent = step.action || "";
    $("reference").href = guide+step.link;
    $("previous").disabled = index===0;
    $("next").disabled = index===blocks.length-1;
    blocks.forEach((b,i)=>b.setAttribute("aria-pressed",i===index));
    if (focus) locate(zoom>1 ? zoom : 2.6);
}

function focusBlock() {
    locate(active<3 ? 2.45 : 3.1);
}

$("jump").onchange = e => choose(+e.target.value, zoom>1 || canvas.clientWidth<600);
$("previous").onclick = () => choose(active-1,zoom>1 || canvas.clientWidth<600);
$("next").onclick = () => choose(active+1,zoom>1 || canvas.clientWidth<600);
$("focus").onclick = focusBlock;
$("fit").onclick = () => frame(1,0,0);
$("plus").onclick = () => magnify(zoom*1.35);
$("minus").onclick = () => magnify(zoom/1.35);
$("svg").onclick = () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([source], {type:"image/svg+xml"}));
    a.download = "Rivet-Weave2.svg";
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),3000);
};
blocks.forEach((block,i)=>{
    const label = steps[block.dataset.node].title;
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
            choose(i,zoom>1 || canvas.clientWidth<600);
        }
    };
});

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
    if (tap && tap.index>=0) choose(tap.index,canvas.clientWidth<600 && zoom===1);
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
    $("show-map").setAttribute("aria-pressed",!open);
    $("show-studio").setAttribute("aria-pressed",open);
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
        if (wanted.trace) doc.querySelector("#trace").scrollIntoView({block:"start"});
        else doc.documentElement.scrollTop=0;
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
                if (active===0) $("action").textContent = "Return to studio";
                steps.studio.action = "Return to studio";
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
$("action").onclick = ()=>openStudio(steps[blocks[active].dataset.node]);
$("workflow").href = reports.url;
frame(1,0,0);
choose(0);
