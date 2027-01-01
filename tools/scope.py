# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Open pin captures in Surfer with the transaction already in view.

"""Run at the repo root. Viewing existing VCD files needs only Python and Surfer."""
from argparse import ArgumentParser
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from zipfile import ZipFile

DEST = Path("build/scope")
TRACES = Path("docs/traces")
UART = TRACES/"uart65.vcd"

# A preset identifies the VCD scope, displayed signals and window in picoseconds.
VIEWS = {
    "uart65": ("uart65", "TX_A TX_B TX_C TX_D OE_A PC_A", 0, 12_322_584),
    "spi": ("bridge", "SELECT SCK MOSI MISO", 197_800_000, 202_200_000),
    "uart": ("bridge", "TX", 194_000_000, 296_000_000),
    "i2c": ("bridge", "SCL SDA", 200_000_000, 258_000_000),
    "usb-full": ("usb_full", "DP DM DRIVE", 3_229_167, 7_645_833),
    "usb-low": ("usb_low", "DP DM DRIVE", 24_583_333, 40_416_667),
    "ethernet": ("ethernet", "TX_EN BAD_TX_EN TX0 TX1", 0, 13_600_000),
}


def capture():
    """Observe the four UARTs and station A's PC on the real portable RTL."""
    sys.path.insert(0, "bench")
    from rig import compile_chip, upload

    case = json.loads(Path("examples/signum-uart65.json").read_text())
    assert (case["hz"], case["cycles"], case["stim"]) == (65_000_000, 801, "0 ff 00")
    # Keep the SPI loader and stimulus sequencing identical to the gate fixture.
    # Only RTL exposes the processor's PC as a stable hierarchical signal.
    source = Path("signum/v2/replay.v").read_text()
    observation = '$display("%02h%02h%02h",uo,drive,oe);'
    assert source.count(observation) == 2
    fixture = DEST/"observe.v"
    fixture.write_text(source.replace(observation,
        '$display("sample %02h%02h%02h %02h",uo,drive,oe,dut.stations[0].core.pc);'))
    work = compile_chip(fixture=fixture)
    (work/"image.txt").write_text(upload(case["code"]).hex("\n", 4)+"\n")
    (work/"stim.txt").write_text("ff\n"+"04ff\n"*case["cycles"])
    period = round(json.loads(Path("src/config.json").read_text())["CLOCK_PERIOD"]*1000)
    assert period == 15384
    text = subprocess.check_output(["vvp", "run", f"+half={period / 2000:.3f}"], cwd=work, text=True)
    records = re.findall(r"^sample ([0-9a-f]{6}) ([0-9a-f]{2})$", text, re.M)
    assert len(records) == 802
    lines = ["$timescale 1ps $end", "$scope module uart65 $end"]
    lines += [f"$var wire 1 {key} TX_{key} $end" for key in "ABCD"]
    lines += ["$var wire 1 E OE_A $end", "$var wire 8 P PC_A $end", "$upscope $end", "$enddefinitions $end"]
    last = None
    for i, (hexword, pc) in enumerate(records):
        pins = int(hexword, 16)
        # One start bit, 0x55 LSB first, one stop bit. Each bit lasts 40 clocks.
        bit = ((i-2)//40) % 10
        expected = 0x200000 if i < 2 else 0x200055 | ((bit & 1)*0x5500)
        if pins != expected:
            raise ValueError(f"Pin mismatch at sample {i}: {pins:06x} vs {expected:06x}")
        values = [str((pins >> (8+2*n)) & 1)+key for n,key in enumerate("ABCD")]
        values.append(f"{pins & 1}E")
        values.append(f"b{int(pc,16):08b} P")
        if values != last or i == len(records)-1:
            lines.append(f"#{i*period}")
            lines.extend(v for n,v in enumerate(values) if not last or last[n]!=v)
        last = values
    return ("\n".join(lines)+"\n").encode()


def prepare():
    with ZipFile(TRACES/"Signum-traces.zip") as archive:
        for name, (scope, signals, start, end) in VIEWS.items():
            data = UART.read_bytes() if scope=="uart65" else archive.read(scope+".vcd")
            signals = signals.split()
            labels = {row.split()[4] for row in data.decode().splitlines() if row.startswith("$var ")}
            if not set(signals) <= labels or f"$scope module {scope} $end".encode() not in data:
                raise ValueError(f"Unexpected scope or pins for {name}")
            (DEST/(scope+".vcd")).write_bytes(data)
            commands = [f"variable_add {scope}.{pin}" for pin in signals]
            commands += [f"zoom_to {start} {end}", "toggle_side_panel"]
            (DEST/(name+".sucl")).write_text("\n".join(commands)+"\n")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("view", nargs="?", choices=VIEWS)
    parser.add_argument("--surfer", help="Path to the Surfer executable")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--capture", action="store_true", help="Refresh the UART trace with Icarus")
    mode.add_argument("--check", action="store_true", help="Replay and compare all 802 samples")
    args = parser.parse_args()
    DEST.mkdir(parents=True, exist_ok=True)
    if args.capture or args.check:
        data = capture()
        if args.capture:
            UART.write_bytes(data)
        elif data != UART.read_bytes():
            raise SystemExit("65 MHz pin timing or PC differs from the checked-in capture")
        print("802 RTL samples checked against two UART characters on each output")
    prepare()
    if args.view:
        app = args.surfer or shutil.which("surfer")
        if not app:
            raise SystemExit("Install Surfer or use --surfer PATH. The VCD files are in build/scope.")
        scope = VIEWS[args.view][0]
        subprocess.run([app, DEST/(scope+".vcd"), "-c", DEST/(args.view+".sucl")], check=True)
    else:
        print("Prepared VCDs and Surfer commands in", DEST)


if __name__ == "__main__":
    main()
