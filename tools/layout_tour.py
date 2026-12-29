"""Render a silent camera tour from the layout browser with ffmpeg and Chromium."""
from pathlib import Path
from argparse import ArgumentParser
from base64 import b64decode
import shutil
import subprocess
from playwright.sync_api import sync_playwright

cli = ArgumentParser(description=__doc__)
variant = cli.add_mutually_exclusive_group()
variant.add_argument("--weave2", action="store_true", help="tour the flash-capable layout")
variant.add_argument("--weave", action="store_true", help="tour the SRAM layout")
args = cli.parse_args()
weave = args.weave or args.weave2
name = "Weave2" if args.weave2 else "Weave" if weave else "Rivet"
work = Path("build/layout") / (name.lower() if weave else "")
fps = 24
frames = 6*fps
setup = """
document.body.insertAdjacentHTML("beforeend",'<canvas id="film" width="1280" height="720"></canvas>');
document.head.insertAdjacentHTML("beforeend",'<style>article,#die{width:1280px;height:720px}</style>');
const film=document.getElementById("film"),ctx=film.getContext("2d");
window.capture=(i,n,frames)=>{
  if(!n)document.querySelectorAll("#sites button")[i].click();
  const q=n/(frames-1),ease=.5-.5*Math.cos(q*Math.PI);
  const a=document.getElementById("rot"),b=document.getElementById("gap"),e=document.getElementById("elev");
  a.value=-45+78*ease;e.value=26+21*ease;b.value=8+20*Math.sin(Math.PI*q);
  a.oninput();
  const tone=ctx.createLinearGradient(0,0,0,720);
  tone.addColorStop(0,"#152934");tone.addColorStop(1,"#051019");
  ctx.fillStyle=tone;ctx.fillRect(0,0,1280,720);
  ctx.drawImage(document.getElementById("die"),0,0);
  ctx.fillStyle="#08141cee";ctx.fillRect(0,0,1280,98);
  ctx.fillRect(0,632,1280,88);
  ctx.fillStyle="#acefd2";ctx.font="bold 20px monospace";
  ctx.fillText("R I V E T    /    IHP SG13CMOS5L",38,37);
  ctx.font="bold 31px sans-serif";ctx.fillStyle="#f3f6f4";
  ctx.fillText(["Clock input","Power rails","Signal paths","North-east corner"][i],38,78);
  ctx.drawImage(document.getElementById("map"),1024,4,217,89);
  ctx.fillStyle="#b5ccdc";ctx.font="19px monospace";
  ctx.fillText(document.getElementById("origin").textContent+"   ·   Layer spacing exaggerated",38,666);
  const keys=["M1","V1","M2","V2","M3","V3","M4"];
  const hues=["#4986ae","#a0d8f1","#4ad2bd","#c9fff6","#df814f","#ffe2ac","#ffcd65"];
  keys.forEach((k,j)=>{ctx.fillStyle=hues[j];ctx.fillRect(38+j*78,683,16,16);ctx.fillText(k,63+j*78,698)});
  ctx.fillStyle="#98f0cd";ctx.fillRect(0,714,1280*(i+q)/4,6);
  ctx.font="20px monospace";ctx.fillText("0"+(i+1)+" / 04",1136,697);
  return film.toDataURL("image/jpeg",.94).split(",")[1]
}
"""
if weave:
    setup = setup.replace("R I V E T    /", "R I V E T   W E A V E    /")
    setup = setup.replace('["Clock input","Power rails","Signal paths","North-east corner"][i]',
                          'document.querySelectorAll("#sites button")[i].textContent')
if args.weave2:
    setup = setup.replace("W E A V E    /","W E A V E   2    /")
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=shutil.which("chromium"))
    page = browser.new_page(viewport={"width":1800,"height":1200})
    page.set_content((work/(name+"-Layout.html")).read_text())
    page.wait_for_function('document.querySelector("#origin").textContent.length > 0')
    page.evaluate(setup+";void 0")
    encoder = subprocess.Popen(["ffmpeg","-y","-loglevel","error","-f","image2pipe","-vcodec","mjpeg",
        "-framerate",str(fps),"-i","-","-an","-c:v","libx264","-crf","19","-threads","2",
        "-pix_fmt","yuv420p","-movflags","+faststart",work/(name+"-Tour.mp4")],stdin=subprocess.PIPE)
    try:
        for i in range(4):
            for n in range(frames):
                raw = b64decode(page.evaluate("a=>capture(...a)",[i,n,frames]))
                if n==frames//2:
                    (work/f"site{i}.jpg").write_bytes(raw)
                encoder.stdin.write(raw)
    finally:
        encoder.stdin.close()
        browser.close()
    if encoder.wait():
        raise RuntimeError("ffmpeg failed")
