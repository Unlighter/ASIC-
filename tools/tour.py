"""Render a captioned tour of the local simulator with Chromium and FFmpeg."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from shutil import which
from threading import Thread
import subprocess

from playwright.sync_api import sync_playwright


out = Path("build/tour")
out.mkdir(exist_ok=True, parents=True)
(out / "tour.html").write_text("""<!doctype html>
<meta charset="utf-8">
<style>
body{margin:0;background:#081116;color:white;font-family:system-ui,sans-serif}
aside{position:absolute;top:0;left:0;bottom:0;width:432px;padding:62px 46px;
background:#12242b;box-sizing:border-box;border-right:1px solid #3c5057}
iframe{position:absolute;top:0;left:432px;width:1488px;height:1080px;border:0}
b{font-size:38px;color:#82ebbd;letter-spacing:-1px}
h1{font-size:53px;letter-spacing:-2px;line-height:1.06;margin:24px 0}
p{font-size:27px;color:#d6e2e5;line-height:1.48}
small,footer{display:block;font:21px monospace;color:#82ebbd}
small{margin-top:178px}
footer{position:absolute;bottom:60px;color:#aec3d0}
footer div{background:#37555a;margin-top:22px;width:300px;height:4px}
em{display:block;background:#82ebbd;height:100%}
</style>
<aside><b>Rivet</b><small></small><h1></h1><p></p>
<footer>OFFLINE SIMULATION<div><em></em></div></footer></aside>
<iframe src="/build/Rivet.html"></iframe>""")


def render(page):
    page.goto(f"http://127.0.0.1:{server.server_port}/build/tour/tour.html")
    ui = page.frames[1]
    ui.add_style_tag(content="""
      .intro{margin:22px 0}.intro h1{font-size:48px}.intro p{font-size:17px}
      .focus{outline:3px solid #ffc577;outline-offset:5px}
      ::-webkit-scrollbar{display:none}""")

    def shot(i, tag, title, caption, focus, expected):
        selector, phrase = expected
        assert phrase in ui.inner_text(selector)
        page.evaluate("""([i,tag,title,caption])=>{
          document.querySelector("small").textContent="0"+i+" / 08   "+tag;
          document.querySelector("h1").textContent=title;
          document.querySelector("p").textContent=caption;
          document.querySelector("em").style.width=(i*12.5)+"%";
        }""", [i, tag, title, caption])
        ui.evaluate("""selector=>{
          document.querySelectorAll(".focus").forEach(n=>n.classList.remove("focus"));
          document.querySelector(selector).classList.add("focus");
          window.scrollTo(0,0);
        }""", focus)
        page.screenshot(path=out / f"{i}.png")

    ui.click("#showStudio")
    shot(1, "TWO LANES", "Follow one byte.",
         "A transmits A6 over UART. A two-clock patch connects its output to B. The receive queue holds A6.",
         "#registers", ("#registers", "RX a6"))
    ui.click("#laneB")
    ui.click("#buildBoth")
    ui.locator("#listing button").nth(6).click()
    ui.click("#runBoth")
    ui.wait_for_function("document.querySelector('#buildStatus').textContent.includes('Break')")
    shot(2, "DEBUG", "Pause before sampling.",
         "The receiver stops at PC 6. Step one clock to shift the first bit into Y.",
         "#listing", ("#buildStatus", "Break"))
    ui.click("#service")
    shot(3, "SPI", "Write 5. Add twice.",
         "Command 85 writes the low seven bits. Two 00 commands increment the saved byte. Lane A returns 07 on the last transfer.",
         "#editor", ("#registers", "saved 07"))
    ui.click("#laneB")
    shot(4, "UART", "Same rule. New bus.",
         "Lane B runs a UART version of the same counter. Each program computes its replies without waiting for the host.",
         "#registers", ("#buildStatus", "SPI + UART"))
    ui.click("#showTrace")
    ui.select_option("#scene", "1")
    shot(5, "WITNESS", "Check 2,200 clocks.",
         "Two lanes exchanged an I²C byte in RTL. Its recording fits in 52 rows. A perfect replay earns a 200 ns reply.",
         "#status", ("#status", "Reply at t=2201"))
    ui.click("#long")
    shot(6, "WITNESS", "One clock late.",
         "The byte still looks right. One extra sample at the end suppresses the entire reply.",
         "#status", ("#status", "fault 4"))
    ui.click("#flip")
    shot(7, "WITNESS", "Find the first bad bit.",
         "Flip one selected bit. The first mismatch is at clock 5. The diagnostic also names the row and offset.",
         "#status", ("#status", "Mismatch at t=5"))
    ui.click("#showTeach")
    ui.click("#good")
    shot(8, "LEARNING", "Allow some jitter.",
         "The pulse teacher builds a program from examples. A request inside the learned windows earns a 640 ns reply.",
         "#verdict", ("#verdict", "640 ns"))


with ThreadingHTTPServer(("127.0.0.1", 0), SimpleHTTPRequestHandler) as server, sync_playwright() as p:
    Thread(target=server.serve_forever, daemon=True).start()
    browser = p.chromium.launch(executable_path=which("google-chrome") or which("chromium"))
    render(browser.new_page(viewport={"width": 1920, "height": 1080}))
    browser.close()
    server.shutdown()

subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", "1/6",
                "-start_number", "1", "-i", str(out / "%d.png"),
                "-vf", "fps=24", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-crf", "17", "-movflags", "+faststart", "build/Rivet-demo.mp4"], check=True)
