# Relay programming guide

A device can listen on one bus, reject a damaged packet and generate a different transaction on another bus without a host interrupt. Lane A and lane B handle individual bits. Relay reads their queues, keeps up to eight bytes of state and can drive four more outputs directly. All three programs run together.

![The bridge rejects the middle record and sends 43 and B2 over SPI](bridge.png)

## Try the bridge

Open [the offline lab](../lab/Rivet.html) and select **Relay**. The default program is [13 words](../relay/bridge.rr). It reads three bytes from A, tests the XOR of the first two against the third and sends the sum modulo 256 to B if they agree. All numbers below are hexadecimal.

| UART bytes | Check | SPI result |
|---|---|---|
| 31 12 23 | 31 XOR 12 = 23 | 43 |
| 03 81 83 | 03 XOR 81 = 82 | No transfer |
| 70 42 32 | 70 XOR 42 = 32 | B2 |

Select **First SPI frame**. Count eight rising edges while CS is low.
The two output counters are R3 = 02 and R4 = 01. Correct the middle
check byte to 82 and run again. The SPI stream becomes 43 84 B2.
For the RTL recording, use **Pin traces → Relay · silent host**. The
host SCK line stays low across the exchange.

### Load a board

Use the [reset and SPI wiring](bench.md) at 40 MHz. Connect the 3.3 V UART
source to UIO0 at 115200 baud, 8N1, idle high. B drives UIO4 MOSI, UIO5
SCK and UIO7 active-low CS. UIO6 samples MISO. Tie it high through a
suitable pull-up if there is no slave. Mode 0 shifts MSB first with
24 system clocks per bit. UO1–4 show the low nibble of the accept count.

```sh
python3 tools/rivet.py firmware/uart40_rx.rv -o a.bin
python3 tools/rivet.py firmware/spi0_write.rv -o b.bin
python3 tools/relay.py relay/bridge.rr -o bridge.relay
```

Copy the three binaries and [host.py](../tools/host.py) to the controller.
With `port` initialized as in the board guide, run the following from reset.

```python
from host import Link
port.load(0, open("a.bin", "rb").read(), fresh=True)
port.load(1, open("b.bin", "rb").read(), fresh=True)
link = Link(port)
link.relay(open("bridge.relay", "rb").read())
# Apply the UART records now, with the host idle.
# After the final SPI transfer, inspect counters and release.
print(link.status(), link.register(3), link.register(4))
link.release()
```

The bench default and the nine-test gate suite use full-duplex
[spi0](../firmware/spi0.rv). That program stores a received byte for every
transfer. Drain B with `port.pop(1)` before the fifth transfer. The board
example uses [spi0_write](../firmware/spi0_write.rv) so there is no RX
queue to drain. **UART → write-only SPI** selects it in the browser.
For a sustained test, select **hysteresis**. In [the RTL run](../test/sustained.py)
80 back-to-back UART bytes produce 20 SPI writes, with no host activity
during the stream. The browser UART fixture inserts 300 idle clocks after
each group of three bytes.

**SPI upload** saves a sequence of individual 32-bit frames. Start from
reset, keep RX idle, release CS between frames and check the preceding
command's response on each transfer. UART modes include both lane images.
Queue mode exports only Relay. Load compatible lane programs separately.
The queue peer supplies bytes whenever requested and accepts writes
immediately. Its probe schedule is a recording, so it does not change
when an edited controller changes the timing. **Build** resets the model.
**Run** advances the displayed clock budget. Select **Save VCD** for all
samples, including transitions hidden by the display resolution.

## Ownership and control

The same 64 × 16 store holds a waveform, an Ethernet reply or the Relay
program. Start with mode zero and stop Witness. Clear with 20 hex, then
append 64 big-endian words with 21. Append returns the zero-based index.
The assembler fills unused addresses with HALT. The hardware checks
occupancy, idle state and overflow. It cannot tell code from captured
data. Never execute an untrusted recording. A valid host command takes
priority over queue traffic on its commit edge, including a status read.

| SPI opcode, hex | Data | Effect or readback |
|---|---|---|
| 30 | 3 | Enter mode 3 and start at PC 0. Success 5A30, refused E030 |
| 30 | 0 | Release shared port and reset Relay. Both lanes keep their queues |
| 38 | 0 | Halted [15], execute [14], blocked [13], delay [12], opcode [11:8], PC [5:0] |
| 39 | 0–7 | Selected register in the low byte |
| 3A | 0 | Mode in bits 1:0 |

Readback is pipelined. Each register is a separate moving snapshot. A
poll can itself block a queue operation. Commands to the recorder during
the lease return E030. HALT clears Q and freezes the processor, retaining
its lease. Release before changing the image or selecting USB, Ethernet
or Witness. Loading code overwrites the previous store contents.

## Instruction reference

Eight unsigned registers R0–R7, a six-bit PC, a free-running 16-bit
tick counter and a four-bit output register start at zero. Arithmetic
wraps modulo 256. Fetch and execute take one clock each. At 40 MHz that
is at most 20 million ordinary instructions per second. An instruction
at address 63 falls through to 0. Labels resolve to absolute word addresses.

| Opcode [15:12] | Assembly | Effect |
|---|---|---|
| 0 | `halt`, `delay n` | Zero stops. Otherwise [11:0] holds n−2 extra clocks, 3 ≤ n ≤ 4097 |
| 1–4 | `li d k`, `addi d k`, `xori d k`, `andi d k` | Immediate k in [7:0] |
| 5 | See table below | Function in [3:0], second operand in [7:5] |
| 6 | `read d source` | Sources 0–5 are probe, pins, flags, ticklo, tickhi, pads |
| 7 | `out d mask`, `set value mask` | Update Q on mask bits [3:0]. Bit 8 selects literal [7:4] |
| 8–B | `jz d label`, `jnz d label`, `djnz d label`, `bit d n label` | Zero, nonzero, decrement then nonzero, test bit [8:6]. Target [5:0]. `jump label` sets bit 8 of JZ |
| C–D | `recv d a`, `send d b` | Either lane, bit 8 selects B. Pop RX data without tag or push TX data |
| E | `wait pin level` | Block until P[11:9] equals bit 8. Pin numbers 0–4 |
| F | `msb d pin`, `lsb d pin` | Shift left and append, or shift right and insert at bit 7. Pin [2:0] |

Destination d occupies [11:9]. ALU functions replace d.

| Function, hex | Mnemonics in order | Result |
|---|---|---|
| 0–5 | mov add sub xor and or | Copy source or combine destination and source |
| 6–8 | shl shr swap | Logical shift by one or exchange nibbles |
| 9–A | lt eq | Unsigned comparison returning 0 or 1 |
| B–C | rol ror | Rotate one position |
| D | fold | Shift left, then XOR source if the old high bit was set |
| E–F | reverse not | Reverse bit order or complement |

P0–4 are synchronized UI3–7, Q0–3 are push-pull UO1–4. `pins` reads
synchronized UIO7–0. Flags [1:0], [3:2], [5:4] respectively report
running, RX available and fault, A in the lower position of each pair.
The tick counter runs during stalls and delays. Two byte reads can straddle
a rollover. Read high, low and high again if a coherent time matters.

An empty receive, a full send or a wait can block indefinitely. Relay has
no lane watchdog. Pins retain their last value while blocked. Choose safe
idle levels before blocking and use an external driver enable for buses
that require high impedance. A slow consumer can miss later UART data.
The three programs have no shared data RAM. Use packet boundaries when
changing lane programs because Relay discards RX epoch tags.

## Write a higher-level program

[structured.py](../tools/structured.py) parses a small Python syntax subset
without executing it. Names assigned anywhere are persistent bytes, initially
zero. Each consumes one register. Nested expressions may need temporaries.
The compiler refuses excess pressure, unknown operations and programs over
64 words. It emits the register map on the first line of the assembly.

```sh
python3 tools/structured.py programs/hysteresis.rpy > sensor.rr
python3 tools/relay.py sensor.rr -o sensor.relay
```

```python
while True:
    sample = recv_a()
    if sample < 64:
        armed = 1
    if armed:
        if 191 < sample:
            send_b(sample)
            armed = 0
```

Statements include assignment, augmented arithmetic, if/else, while, break
and continue. Use byte literals, +, −, &, |, ^, ~, ==, < and constant shifts
0–7. Reads include `recv_a()`, `recv_b()` and the six source names as
zero-argument calls. Use `reverse`, `swap`, `rol`, `ror` and `fold` in
expressions. Actions are `send_a(value)`, `send_b(value)`, `drive(value,mask)`,
`wait(pin,level)`, `delay(clocks)` and `halt()`. Branches consume clocks.
Inspect the generated listing when a deadline matters. Open any of the six structured examples in **Relay** to edit and
compile directly with the [browser compiler](../lab/structured.js).
For portability use ASCII identifiers, spaces for indentation and one
statement per line. Write nested `if` inside `else` instead of `elif`.
The two parsers have different syntax limits. Use **Save assembly** in
**Instructions & breakpoints** to see the generated register allocation.

See the [protocol catalogue](protocols.md) and [proof boundaries](verification.md).
