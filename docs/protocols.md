# What the examples actually implement

There are **116 executable images** across two instruction sets. A physical
protocol can span multiple images, and a utility image can serve several
protocols. Controller and target roles, wire encoders, one-field parsers
and complete exchanges have different coverage. The count includes all
four SPI modes. It excludes Witness captures, the fixed link engines and
the negative tests.

| Source | Images | How to modify one |
|---|---:|---|
| [Lane assembly](../firmware/) | 39 | Edit pin instructions in the [lane IDE](studio.md) or use `tools/rivet.py` |
| [Relay assembly](../relay/) | 33 | Edit the queue and pin instructions in [Relay](relay.md) |
| [Timed alphabets](../profiles/lines.json) | 30 | Define the levels and exact clock counts for two symbols, optional header and footer |
| [Record rules](../profiles/records.json) | 8 | Select covered bytes, checksum, field, predicate, output transform and direction |
| [Structured sources](../programs/) | 6 | Edit in the browser or use named bytes, branches, loops, arithmetic and blocking I/O |

Start with the [lane table](bench.md), [USB and Ethernet](links.md) or
[ten Witness experiments](witness.md). The remaining 77 programs are
available in the Relay picker. Select one and click **Run** to replay
its sample. Inspect the input fields, registers, pin transitions and TX
bytes. `make protocols` produces 128-byte files under `build/`. Some names
also have a lane version, distinguished by the 65-byte `.bin` format.

## Byte streams

A normally provides decoded bytes and B receives results. In hardware,
`recv a` pops the lane's RX queue. Sending a host PUSH to A puts a byte
in its **TX** queue. Use an actual receiving lane, such as
[UART RX](../firmware/uart40_rx.rv), or supply the test peer as in
[protocols.py](../test/protocols.py). Queue-level tests assume framing
and byte alignment at the stated boundary. They do not measure the
maximum line rate. Make sure the receiving lane and Relay can keep up.

| Program | Boundary and result |
|---|---|
| bridge, duplex | XOR-checked triples to sums, or bidirectional byte forwarding with a round-robin check |
| slip, cobs | Streaming unescape or zero reinsertion with delimiter counts. Bytes already emitted cannot be recalled on malformed input |
| hdlc | Asynchronous PPP flags, escaping and FCS-16. Emits the first two payload bytes after a valid frame |
| modbus_rtu | Eight aligned FC03 bytes, unit 1, quantity 1. Checks CRC16 and returns the register address. No silent-interval detection |
| lin | Protected identifier parity and enhanced checksum on a two-byte response |
| midi | Channel 1 Note On and Note Off, running status and interleaved real-time bytes |
| nmea, ubx | Uppercase NMEA checksum with CR/LF, or UBX class and ID after CK_A and CK_B. UBX payload ≤255 bytes |
| ant, crsf, msp, xbee | ANT serial XOR, CRSF address C8 and CRC-8/DVB-S2, MSP v1 request XOR, unescaped XBee API frame checksum |
| sbus | Aligned 25-byte input. Extracts part of channel 1. External inversion and serial framing required |
| tfmini, pms5003, ds18b20 | Distance, atmospheric PM2.5 or temperature bytes from a checked measurement record. The DS18B20 image takes a nine-byte scratchpad |

### Compile a new record format

```sh
python3 tools/record.py profiles/records.json ubus_delta > change.rr
python3 tools/relay.py change.rr -o change.relay
```

`ubus_delta` is a synthetic format to illustrate scale. A fixed D0 0D
prefix precedes 255 covered bytes and a CRC-8. Only field 201 with its
two high bits equal to 10 binary can update history. The result is the
difference of consecutive accepted six-bit values, modulo 256, initially
relative to zero. The 36-word program consumes a complete record even
on a bad prefix. Insertion or deletion of a byte requires realignment.

The other rules cover an SHT3x two-byte measurement, a five-byte
J1850 CRC example, particulate and gas sensor records (SDS011 and
MH-Z19), a five-byte SMBus PEC example, a synthetic accumulating XOR
record and a reverse B-to-A route. Supply an individual JSON file
without a name argument to compile your own. Length counts 1–255 bytes
between literal prefix and check byte. The suffix follows the check byte.
Field indices start at zero in the covered bytes. The checksum can be
`xor`, `sum`, `neg_sum` or unreflected `crc8`. See [the compiler](../tools/record.py)
and [381 reference cases](../test/records.py).

### Structured examples

| Program | What it does |
|---|---|
| xmodem | Accepts 128-byte checksum-mode blocks, detects a duplicate sequence, returns ACK or NAK and handles EOT. No file storage, initial negotiation or timeouts |
| ibus | Checks the 32-byte FlySky channel packet using a 16-bit subtractive checksum and returns the low byte of channel 1 |
| dallas_rom | Checks the zero residue of an eight-byte ROM code and returns the family |
| pelco_d | Extracts a pan-speed field from a checksum-valid address 3 record |
| dle | Streams bytes between DLE STX and DLE ETX, with literal doubled DLE |
| hysteresis | Emits one event at or above 192, rearms below 64 and displays a count on Q |

The [source guide](relay.md#write-a-higher-level-program) shows how to edit
and compile these programs. The [reference tests](../test/structured_check.py)
inject errors, duplicate blocks, backpressure and host arbitration.

## Independent wire programs

The extra P and Q pins are defined in the [Relay guide](relay.md). Clocks
below are for the examples. Read the selected source before connecting
a fixture. Unless stated otherwise the sample inputs are already
synchronized. Tests exercise specific peer schedules, without claiming a
worst-case asynchronous rate or electrical compliance.

| Program | Pins and scope |
|---|---|
| i2c_register | 40 MHz. External open-drain buffers on Q0 SDA and Q1 SCL with P0 and P1 feedback. Receive address byte and register, write them, repeated START, read one byte and NACK. Stretch-aware, single controller. A NACK at any address or write phase leads to STOP without a result. Stuck lines can block |
| can_monitor | P0 sample strobe, P1 data and P2 aligned frame gate. Classical CAN, standard ID, one data byte. Checks header, de-stuffing and CRC-15. The demonstration runs at 250 kbit/s. Requires external sampling and a complete frame. No arbitration, ACK generation or EOF check |
| ps2, swd_read | PS/2 device frame including odd parity and stop. SWD read data and parity after an external ACK indication |
| i2s | P0 bit clock, P1 WS, P2 serial data. Two 16-bit slots, with the one-clock WS lead |
| dht22 | 4 MHz, P0. Externally initiated response, pulse measurement and checksum |
| adc, hx711, ssi | MCP3008 channel zero and HX711 conversions at 4 MHz, or a 16-bit synchronous serial encoder. Fixed clock and data arrangements in source |
| jtag_id | TCK, TMS and TDI on Q0–2, TDO on P0. TAP reset, IDCODE scan, update and idle |
| uart9 | 40 MHz, Q0. 347 clocks per bit. Supply the byte followed by a ninth bit |
| lin_master | 19.2 MHz, Q0. 19200 baud, break, sync, PID 92 hex, two variable bytes and computed enhanced checksum |
| dmx_universe | 10 MHz, Q0. Break, mark, null start and four 250 kbaud 8N2 slots. Requires an external RS-485 interface |
| modbus_request | 38.4 MHz, Q0. Unit 1 FC03, one register. Supply two address bytes. Computes and transmits CRC16, then waits at least 1.75 ms |
| mdio_write | 40 MHz. Q0 data and Q1 clock. Clause 22 write with 32 preamble ones and four supplied bytes. No read turnaround |

The [receiver](../test/receivers.py) and [transmitter](../test/writers.py)
checks contain the exact peer transactions. External level conversion,
pull-ups, isolation, direction control and suitable bus transceivers
remain the board designer's responsibility.

## Compile a line alphabet

```sh
python3 tools/wavecode.py profiles/lines.json ws2812_pixel > pixel.rr
python3 tools/relay.py pixel.rr -o pixel.relay
python3 tools/frames.py ws2812_pixel 1 254 128
```

That RGB sample becomes FE 01 80 in GRB wire order. Supply these
bytes through A. All bytes are acquired before the first symbol, so
queue stalls at the beginning cannot stretch a symbol already in flight.
The compiler accounts for the bit test, shifts, carries and loop branches
on **both** paths. It rejects negative slack, an unrepresentable single
clock of slack, invalid levels or a program too large for Relay. The
host packs fields, including parity and checks where required. The
processor chooses the symbol from each live input bit. Frames hold up to
56 bits if the assembly fits. R7 counts symbols and R0–R6 hold payload. Use a common
clock for all three engines. Lower clock rates require slower host SPI.

| Profiles | Granularity |
|---|---|
| dshot300, wiegand26, dali | A 16-bit DShot command, a 26-bit Wiegand word with parity, a DALI forward word |
| necir, sirc12, rc5 | NEC, Sony 12-bit and RC5 envelopes. External carrier required for optical transmission |
| ws2812_pixel, sk6812_rgbw, apa102_word, p9813_word | One RGB, RGBW or clocked pixel. Allow latch/reset time and add chain framing where applicable |
| max7219, mcp4921, hc595, microwire_write | One register, DAC, shift/latch or 93xx six-bit-address write waveform. No write-enable sequence or busy polling |
| dmx_start, dmx_slot, lin_header | Break plus start code, individual DMX slot or protected LIN header |
| ps2_device, onewire_write | One device frame or eight write slots. Open-drain conversion required |
| cec_poll | HDMI-CEC header poll, EOM and released ACK slot. Open-drain conversion required. No arbitration or ACK sampling |
| rc6_mode0 | RC6 mode 0, toggle fixed low, address and command. Requires an external IR carrier |
| sd_cmd | Six-byte SD SPI command including CRC7. No initialization clocks, response or data transfer |
| tlc5620, adns_write, st7735_cmd | Four-channel DAC word with load, mouse sensor register write or display command with D/C low. No initialization sequence |
| rgb_spi, step_burst | 24-bit RGB word or eight STEP pulses at 1 kHz with a direction bit per step |
| midi_wire, rs485, sdi12 | A three-byte note message, one byte with driver enable, or a break and one inverted 7E1 character |

Use [the field packers](../tools/frames.py) for argument order and
[the waveform reference](../test/lines.py) for known inputs and timing.
The JSON file specifies the required clock in Hz. Changing a clock
label does not rescale durations.
