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
| Recorder D0…D3 | UI3–6 | in |
| Recorder gate | UI7 | in |
| Scope channels | UO1–7 and UIO0–7 | observe |

Hold unused dedicated inputs low. Keep CS high when idle. For I²C connect SDA and SCL separately
to 3.3 V through external pull-ups. Start with 4.7 kΩ on a short,
low-capacitance bus and check rise time on a scope. At 400 kHz use
a measured rise time of at most 300 ns and verify sink current. 1-Wire
also requires a pull-up. UART is logic level, never direct RS-232.
For USB and Ethernet, use digital fixtures and an appropriate external
front end. See [link modes](links.md) for the independent hardware
engines, their pin assignments and electrical boundaries.

Relay uses UI3–7 for P0–4 and UO1–4 for Q0–3. See [the three-program
wiring example](relay.md#load-a-board) before enabling it. The same
digital pins have different functions in each mode.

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
   indicate buffered results when Witness is clear. If UO5 or UO6 asserts, read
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
| uart40_tx, uart40_rx | **40 MHz**, 8N1, P0, 115274 baud nominal | Same host procedure as the 25 MHz pair, 347 clocks per bit |
| i2c40_100, i2c40_400 | **40 MHz** address probes | Same interface as the 25 MHz probes |
| i2c_target | **40 MHz**, arm on idle bus with a write address byte. P0 SDA, P1 SCL, P3 scratch | One write, both ACKs and STOP check. Foreign address faults and releases. Reload to rearm. No reads or repeated START |
| i2c_write | **40 MHz**, address from TX, data 36 hex at PC 15, returns two ACK bits | Isolated bus. Sends second byte even on NACK. No stretching during STOP |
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
| counter_uart, counter_spi | 40 MHz. Serial exchange or 16 SPI clocks under one CS | Same [stateful service](studio.md), generated from JSON. No host work per request |
| spi0_write | P0 MOSI, P1 SCK, P3 active-low CS | Mode 0, 24 clocks per bit. No RX result. Use with an autonomous sender |
| uart_transform | 40 MHz. P0 RX, P1 TX, 115200 baud | Mask off bit 7, add one, log that byte and transmit it XOR A5. Drain results before the queue fills |
| spi_register | P3 CS, P2 MISO, P1 SCK, P0 MOSI | Mode 0. Simultaneously return prior register and sample command. Bit 7 clear writes, one reads. Drain logged commands |
| smbus_pec | TX byte stream, no wire activity | Running cumulative CRC-8. Feed address too. Start a new message with a fresh image |
| lin_pid | 25 MHz, P0 at 19.2 kbaud. Supply six ID bits | Emit protected ID field with both parity bits, no break, sync or checksum. Pop protected byte |
| quad_read | P3–0 inputs. Trigger with any TX byte | High nibble 8 clocks after admission, low nibble at 24. Fixed-phase sample pair |
| dmx_start, dmx_slot | 40 MHz. P0, 250 kbaud, 8N2 | First includes 100 µs break and 12 µs mark. Each takes one TX byte. External RS-485 interface required |
| apa102_pixel | 40 MHz. P0 with pad readback, P1 clock | Grayscale LED word, brightness 31. One TX byte, pop the copied intensity. Supply chain framing separately |
| usb_ls_ack | **24 MHz system clock**, P0 D−, P1 D+, TX token | Pre-encoded low-speed sync, ACK PID, SE0 for two cells and J. No attach, decoding, clock recovery or enumeration |

The I²C **probe** presets target Standard and Fast timing. An SCL-high wait follows
release and tolerates up to 512 observations. At 25 MHz this is only
20.48 µs. On an ideal digital bus, the minimum data periods in the
25 MHz probe programs are 252 and 63 cycles before pad/synchronizer delay.
The 40 MHz probes budget at least 400 and 100 clocks. At this rate
a 512-sample wait lasts 12.8 µs. The independent target tests use
symmetric half-phases of 54 and 200 clocks at 40 MHz. Arm only when the bus is
idle. The entire transaction, including polling for START, must fit
the 65,535-clock watchdog. The [three-pass experiment](witness.md)
connects the 40 MHz controller, target and recorder.
Physical pull-ups, loading, competing controllers and threshold behavior
must be checked separately. Contention detection covers the address probes. Use the other images on an exclusive bus.

## Reprogram with a measured example

Select **Pulse teacher** in [the offline bench](../lab/Rivet.html) or use the CLI.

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
counterexamples for correlations that matter. For on-chip measurements use Witness at the same 25 MHz.
The decimated edge_capture lane program misses short pulses. Use the supplied CSV-like numeric rows
in the browser or arrays in JSON.

Load the new binary and apply high for 8 clocks, low for 11 and high for
14. End low. The expected reply is 16 clocks on P1. Shortening the middle
interval to seven must leave P1 low and release the lane. Inspect the
recorded PC with command 7. Keep the other lane running the quadrature
image to check independence on the scope.
