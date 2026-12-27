"""MicroPython controller for the Reach candidate. Use with tools/host.py."""


class Reach:
    def __init__(self, port):
        self.port = port

    def _request(self, command, value=0):
        self.port.exchange(command, value)
        answer = self.port.exchange(0)
        if command in (0x40, 0x41, 0x42, 0x43, 0x44, 0x47) and answer != 0x5a00 + command:
            raise OSError("Reach command rejected", command, answer)
        return answer

    def stop(self):
        self._request(0x44)

    def status(self):
        s = self._request(0x45)
        return dict(active=bool(s & 32768), halted=bool(s & 16384), fault=bool(s & 8192),
                    partial=bool(s & 4096), executing=bool(s & 2048), blocked=bool(s & 1024),
                    pc=s & 1023, words=self._request(0x46))

    def inspect(self, register):
        if not 0 <= register <= 7:
            raise ValueError("register outside r0..r7")
        both = self._request(0x48, register)
        return both >> 8, both & 255

    def load(self, image, options=0, entry=0):
        if not 0 <= entry < len(image)//4 <= 1024 or len(image)%4 or not 0 <= options <= 7:
            raise ValueError("expected big-endian Reach words and a valid entry point")
        self.stop()
        self._request(0x40)
        self._request(0x47, options)
        for i in range(0, len(image), 4):
            self._request(0x41, image[i+2]*256 + image[i+3])
            self._request(0x42, image[i]*256 + image[i+1])
        if self._request(0x46) != len(image)//4:
            raise OSError("incomplete upload")
        self._request(0x43, entry)


def qualify(port, image):
    """Check every possible input byte using the controller's SPI connection.

    Use the output of sweep.py on an idle bench. The test replaces Reach
    firmware. No lane activity, link connection or loopback is needed.
    """
    chip = Reach(port)
    rows = []
    try:
        chip.load(image)
        for entry in range(0, 1024, 4):
            if entry:
                chip.stop()
                chip._request(0x43, entry)
            state = chip.status()
            tag, x = chip.inspect(0)
            expected = entry//4 ^ 0xa5
            if (state["words"] != 1024 or not state["halted"] or state["fault"] or
                    state["pc"] != (entry+4)%1024 or (tag,x)!=(expected,expected)):
                raise OSError("program-store sweep", entry, tag, x, state)
            rows.append((entry, tag))
    finally:
        chip.stop()
    return rows
