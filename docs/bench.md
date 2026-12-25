# Bring-up and experiments

## Wiring

Use the Tiny Tapeout ETR board with the project selected. The examples
assume a 25 MHz system clock unless the table says otherwise. Connect a
3.3 V controller, tie grounds together and supply a clean clock. No pin is
5 V tolerant by assumption. Disconnect other Pmods that drive the same pins.

| Controller | Tiny Tapeout | Direction at the chip |
|---|---|---|
| MOSI | UI0 | in |
| SCK, idle low | UI1 | in |
| CS, idle high | UI2 | in |
| MISO, dedicated | UO0 | out |
| Scope channels | UO1–7 and UIO0–7 | observe |

Hold unused dedicated inputs low. For I²C connect SDA and SCL separately
to 3.3 V through external pull-ups. Start with 4.7 kΩ on a short,
low-capacitance bus and check rise time on a scope. At 400 kHz use
a measured rise time of at most 300 ns and verify sink current. 1-Wire
also requires a pull-up. UART is logic level, never direct RS-232.
For the USB example use a digital analyzer on an isolated fixture.
A real bus needs a suitable external transceiver, proper termination and
complete protocol firmware. The example is a waveform test only.

## First five minutes

1. Select the design. Assert reset with CS high and the clock running for
   eight or more clocks. Release reset, then wait another eight clocks.
   Check that all bidirectional outputs are released.
2. Send four zero bytes in mode 0 at 1 MHz. The first two receive bytes
   should be 0x52, 0x49. A second zero word reads status zero.
3. On a workstation assemble both examples.

```sh
python3 tools/rivet.py firmware/uart_tx.rv -o tx.bin
python3 tools/rivet.py firmware/uart_rx.rv -o rx.bin
```

4. Copy both binaries and `tools/host.py` to a MicroPython controller.
   Connect UIO0 to UIO4. The example below uses an external RP2040 SPI0
   connector with GP16 MISO, GP17 CS, GP18 SCK and GP19 MOSI. These are
   example **external controller** pins. Check your board's own pin map.

```python
from machine import Pin, SPI
from time import sleep_us
from host import Port

cs = Pin(17, Pin.OUT, value=1)
bus = SPI(0, baudrate=1_000_000, polarity=0, phase=0,
          sck=Pin(18), mosi=Pin(19), miso=Pin(16))
port = Port(bus, cs, sleep_us)
# After the initial ID transaction, talking to the port is pipeline-safe.
with open("tx.bin", "rb") as f:
    port.load(0, f.read(), fresh=True)
with open("rx.bin", "rb") as f:
    epoch = port.load(1, f.read(), fresh=True)
port.push(0, 0xA6)
sleep_us(200)
assert port.pop(1) == (epoch, 0xA6)
```

5. Scope the start bit. It should be 8.68 µs at 25 MHz. UO3 and UO4
   indicate buffered results. If UO5 or UO6 asserts, read
   `port.command(lane, 7)` before reloading. For a fresh start, issue
   STOP and upload again. Reload after every power cycle or deselection.

An image consists of one OD byte and 32 big-endian words. The host
driver checks every append index, then seals and waits for the epoch to
change. Use one caller at a time. Do not blindly retry a failed push or
pop since the peripheral may already have committed it.

## Firmware catalogue

P0–P3 mean the four local pins of either lane. A TX gate needs a byte,
even where only the act of sending it matters. Unused pins are released
except for the scratch output P3 noted below.

| Image | Setup and observable result | Boundary |
|---|---|---|
| uart_tx | P0, TX byte, 115207 baud nominal, 8N1 | Idle high |
| uart_rx | P0, returns validated 8N1 byte | Start glitch filter, bad stop halts, full queue misses arrivals |
| uart_ack | P0 input, P1 sends 06 after valid stop, result is input byte | Half duplex. Peer must wait |
| spi0 … spi3 | P3 CS active low, P2 MISO, P1 SCK, P0 MOSI. Push TX and pop RX | One 8-bit transfer, MSB first, SCK = clk/24, sample on the firmware cycle after selected edge |
| spi_target | Same mapping, mode 0, P2 output | Prequeue byte, assert CS after arming, allow 10 clocks of CS setup, 10–200 clocks per half period and return CS high promptly. The arm poll consumes watchdog budget |
| i2c100, i2c400 | P0 SDA, P1 SCL, OD. Supply address shifted left with write bit 0. Returns 0 ACK or 1 NACK | Address probes. Check released data bits while SCL high. A mismatch stops before the next SCL falling edge |
| i2c_read | Same pins. Push address shifted left plus 1, pop a byte | One controller read with final NACK and STOP. Exclusive idle bus required. Missing ACK faults |
| pulse_lock | P0 request, P1 reply after all three runs pass | Observed high 6–10, low 9–13, high 12–16 clocks. Fault on malformed width |
| edge_capture | P0 packs eight samples, oldest at bit 7 | 16 clocks apart within a burst, gap at boundary |
| gray | P1 and P0 continuous 00, 01, 11, 10 | 16 clocks per state in steady operation |
| jtag_shift | P3 TMS, P2 TDO, P1 TCK, P0 TDI | One byte in Shift-DR with TMS low. No TAP navigation |
| swd_shift | P0 output, P1 clock | Eight LSB-first data clocks, no turnaround or ACK handling |
| ps2_rx | P0 data, P1 clock at **4 MHz system clock** | Device-to-host, checks start and stop, skips parity |
| onewire_reset | P0 OD, push token, pop sampled presence level | 480 µs reset, requires release at end |
| onewire_write | P0 OD, P3 scratch | Eight LSB-first standard-speed write slots, 70 µs each |
| ws2812 | P0 envelope, P3 scratch | One MSB-first byte. Prequeue three bytes with STOP then PUSH ×3 then load with fresh=False for one pixel. Leave low for latch time |
| manchester | P0 line, P3 scratch | 500 kbit/s payload in bursts. One rises at center. No Ethernet framing |
| usb_ls_ack | **24 MHz system clock**, P0 D−, P1 D+, TX token | Pre-encoded low-speed sync, ACK PID, SE0 for two cells and J. No attach, decoding, clock recovery or enumeration |

The I²C presets target Standard and Fast timing. An SCL-high wait follows
release and tolerates up to 512 observations. At 25 MHz this is only
20.48 µs. On an ideal digital bus, the minimum data periods in the
controller programs are 252 and 63 cycles before pad/synchronizer delay.
Physical pull-ups, loading, competing controllers and threshold behavior
must be checked separately. This is a bench controller with contention
detection, not a complete multi-controller implementation.

## Reprogram with a measured example

Open [the bench](../lab/index.html) locally or use the CLI.

```sh
python3 tools/teach.py examples/knock.json > knock.rv
python3 tools/rivet.py knock.rv -o knock.bin
```

Measure positive and negative traces with an external logic analyzer.
Use whole clocks from the first observed high. Each column describes one
alternating run. The compiler takes column extrema, adds the selected
tolerance and converts run lengths to additional sample counts. It rejects
an unencodable interval and any negative example inside the resulting
box. The classifier accepts unseen combinations inside that box, so add
counterexamples for correlations that matter. The on-chip capture example
is too slow for these short pulses. Use the supplied CSV-like numeric rows
in the browser or arrays in JSON.

Load the new binary and apply high for 8 clocks, low for 11 and high for
14. End low. The expected reply is 16 clocks on P1. Shortening the middle
interval to seven must leave P1 low and release the lane. Inspect the
recorded PC with command 7. Keep the other lane running the quadrature
image to check independence on the scope.
