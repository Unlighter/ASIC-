"""Compile exact full-speed token or RMII exchanges to Witness storage."""
import argparse
from zlib import crc32
from witness import encode, usb_in, usb_data


def full_speed(samples):
    # Full speed uses reverse J polarity and three clocks per symbol.
    it = iter(samples)
    for level in it:
        assert all(next(it)==level for _ in range(15))
        yield from [level ^ (3 if level else 0)]*3


def usb(address=63, endpoint=1, report=255, odd=False):
    token = list(full_speed(usb_in(address,endpoint)))
    # Three pipeline clocks plus three idle clocks after the gate falls.
    answer = [0]*3+[v|4 for v in full_speed(usb_data([report],odd))]
    return token, answer


def frame(destination, source, payload):
    if len(destination)!=6 or len(source)!=6 or len(payload)>1500:
        raise ValueError("use two six-byte addresses and at most 1500 payload bytes")
    body = destination+source+bytes.fromhex("88b5")+payload.ljust(46,b"\0")
    raw = b"\x55"*7+b"\xd5"+body+crc32(body).to_bytes(4,"little")
    return [(b>>n)&3 for b in raw for n in (0,2,4,6)]


def rmii(request=b"\x01", reply=b"\x02"):
    local = bytes.fromhex("020000000001")
    peer = bytes.fromhex("020000000002")
    # The falling window is visible at the output three clocks later.
    return (frame(local,peer,request),
            [0]*45+[v|4 for v in frame(peer,local,reply)])


def compile_exchange(request, answer):
    left,right = encode(request),encode(answer)
    if len(left)+len(right)>64:
        raise ValueError("request and answer exceed the shared 64 rows")
    return left+right,len(left)


if __name__=="__main__":
    from host import packet
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("protocol",choices=["usb","rmii"])
    args = cli.parse_args()
    words,split = compile_exchange(*(usb() if args.protocol=="usb" else rmii()))
    packets = [packet(32,0),*(packet(33,n) for n in words),packet(36,0x3080|split),packet(0,0)]
    for data in packets:
        print(data.hex())
