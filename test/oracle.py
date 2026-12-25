from pathlib import Path

from model import Engine
from rivet import assemble

frames = Path("build/frames.txt").read_text().splitlines()
assert len(frames) == 256
core = Engine()
core.image = assemble(Path("firmware/uart_tx.rv").read_text())
for byte, symbols in enumerate(frames):
    core.tx.append(byte)
    core.step(0)  # gate
    core.step(0)  # count
    for expected in symbols:
        for _ in range(217):
            core.step(0)
            assert core.oe == 1 and core.drive == int(expected)
    core.step(0)
    assert core.pc == 0 and len(symbols) == 10
print("Parrot and the cycle model agree on 256 full UART frames")
