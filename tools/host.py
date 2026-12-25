"""Dependency-free SPI host. Usable with MicroPython machine.SPI or a mock."""


def packet(op, data):
    if not (0 <= op <= 255 and 0 <= data <= 65535):
        raise ValueError("command out of range")
    raw = bytearray((op, data >> 8, data & 255, 0))
    crc = 0
    for byte in raw[:3]:
        for i in range(7, -1, -1):
            carry = ((byte >> i) ^ (crc >> 7)) & 1
            crc = ((crc << 1) & 255) ^ (7 * carry)
    raw[3] = crc
    return raw


class Port:
    def __init__(self, spi, select, wait_us):
        self.spi = spi
        self.cs = select
        self.sleep = wait_us
        self.cs(1)

    def exchange(self, op, data=0):
        tx = packet(op, data)
        rx = bytearray(4)
        self.cs(0)
        try:
            self.sleep(2)
            self.spi.write_readinto(tx, rx)
            self.sleep(2)
        finally:
            self.cs(1)
            self.sleep(2)
        return (rx[0] << 8) | rx[1]

    def command(self, lane, op, data=0, expect=None):
        if lane not in (0, 1) or not 0 <= op <= 11:
            raise ValueError("bad address")
        self.exchange((lane << 7) | op, data)
        answer = self.exchange(0)
        if expect is not None and answer != expect:
            raise OSError("unexpected response", op, answer)
        return answer

    def load(self, lane, image, fresh=False):
        if len(image) != 65 or image[0] > 15:
            raise ValueError("invalid bank")
        if fresh:
            self.command(lane, 4, expect=0x5a04)
        prev = self.command(lane, 9) >> 8
        self.command(lane, 1, expect=0x5a01)
        for i in range(32):
            self.command(lane, 2, (image[2*i+1] << 8) | image[2*i+2], i)
        self.command(lane, 3, image[0], 0x5a03)
        for _ in range(256):
            if self.command(lane, 9) >> 8 == ((prev + 1) & 255):
                return (prev + 1) & 127
        raise OSError("bank exchange timed out")

    def push(self, lane, byte):
        if not 0 <= byte <= 255:
            raise ValueError("expected one byte")
        self.command(lane, 5, byte, 0x5a05)

    def pop(self, lane):
        result = self.command(lane, 6)
        if result == 0xe006:
            return None
        if result & 0x8000:
            raise OSError("read failed", result)
        return (result >> 8, result & 255)
