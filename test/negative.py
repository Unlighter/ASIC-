import json
from pathlib import Path

from host import packet, Port
from rivet import assemble
from teach import infer


def reject(f, *args):
    try:
        f(*args)
    except ValueError:
        return
    raise AssertionError(args)


for body in ("sleep 0", "set 4 1 10", "loop absent", "width 1 0 7 6",
             "gate tx 0000", "publish", "a: count 2\na: loop a",
             "wait 0 1 513", "jump bad\nbad: jump bad\n" + "sleep 1\n"*30):
    reject(assemble, f"gate auto zzzz\n{body}\nend")
reject(infer, [[5, 6, 7], [7, 6, 5]], [[6, 6, 6]])
reject(infer, [[17]], [])
reject(infer, [[1, 2]], [])
reject(infer, [[3]], [[2]], 1)
examples = json.loads(Path("examples/knock.json").read_text())
learned = assemble(infer(**examples))
assert learned == assemble(Path("firmware/pulse_lock.rv").read_text())


class Loop:
    def __init__(self):
        self.reply = 0x5249
        self.words = []
        self.active = False
        self.epoch = 0

    def select(self, cs):
        self.active = not cs

    def write_readinto(self, buf, answer):
        assert self.active
        answer[:2] = self.reply.to_bytes(2, "big")
        residue = int.from_bytes(buf, "big")
        for bit in reversed(range(8, 32)):
            if residue & (1 << bit):
                residue ^= 0x107 << (bit-8)
        assert not residue
        op = buf[0] & 127
        self.reply = {0: 0, 1: 0x5a01, 2: len(self.words), 3: 0x5a03,
                      4: 0x5a04, 5: 0x5a05, 6: 0xe006, 9: self.epoch << 8}[op]
        if op == 2:
            self.words.append(int.from_bytes(buf[1:3], "big"))
        if op == 3:
            self.epoch += 1


spi = Loop()
port = Port(spi, spi.select, lambda n: None)
assert port.load(1, learned.packed(), fresh=True) == 1
assert not spi.active and tuple(spi.words) == learned.words
port.push(1, 255)
assert port.pop(1) is None
reject(port.push, 0, 256)
reject(packet, 500, 0)
print("Bad sources, ambiguous observations and host packet checks passed")
