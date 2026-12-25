"""Synthesize a four-wire matcher from captures and explicit counterexamples."""
import argparse
import json
from pathlib import Path
from host import packet
from witness import encode, expand


def learn(accept, reject, reply):
    """Use every invariant pin. Ignore differing bits globally, never per row."""
    if not accept:
        raise ValueError("need a positive capture")
    reference = bytes(expand(accept[0]))
    mask = 15
    for i, words in enumerate(accept[1:], 2):
        trace = bytes(expand(words))
        if len(trace) != len(reference):
            raise ValueError(f"positive {i} has a different gate length")
        for x, y in zip(reference, trace):
            mask &= ~(x ^ y)
    if not mask:
        raise ValueError("no invariant pins")
    # The projection can collapse adjacent runs that differ only on
    # unselected pins. Compress *after* selecting the comparison mask.
    request = encode(x & mask for x in reference)
    suffix = encode(expand(reply)) if reply else []
    if len(request) + len(suffix) > 64:
        raise ValueError("request and reply need more than 64 rows")
    evidence = []
    for i, words in enumerate(reject, 1):
        trace = bytes(expand(words))
        for t, (x, y) in enumerate(zip(reference, trace)):
            if (x ^ y) & mask:
                evidence.append(dict(clock=t, fault=2, differing_pins=(x ^ y) & mask))
                break
        else:
            if len(trace) == len(reference):
                raise ValueError(f"negative {i} is indistinguishable on mask {mask:x}")
            evidence.append(dict(clock=min(len(reference), len(trace)),
                                 fault=3 if len(trace) < len(reference) else 4))
    commands = [(32, 0)] + [(33, word) for word in request + suffix]
    commands.extend([(36, mask << 12 | len(request)), (0, 0)])
    return dict(mask=mask, split=len(request), words=request + suffix,
                rejections=evidence, frames=[packet(op, arg).hex() for op, arg in commands])


def read(text):
    return [int(w, 16) for w in text.split()]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="training JSON with hexadecimal runs")
    config = json.loads(parser.parse_args().file.read_text())
    result = learn([read(s) for s in config["accept"]],
                   [read(s) for s in config["reject"]], read(config["reply"]))
    print(json.dumps(result, indent=2))
