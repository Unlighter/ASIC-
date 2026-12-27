# Digital link engines

Choose a clock **before** releasing reset. The same clock drives the
host interface, both programmable lanes and the selected link. Use
24 MHz for USB low speed or 40 MHz for Manchester Ethernet. Either
engine can run alongside both lanes. Both share pins
with Relay and Witness. Enable only one output mode at a time.

| Pin | USB device, 24 MHz | Ethernet, 40 MHz |
|---|---|---|
| UI3 | D− sense | Manchester RX |
| UI4 | D+ sense | RX carrier, active high |
| UO1 | D− drive data | Manchester TX |
| UO2 | D+ drive data | TX enable |
| UO3 | External line driver enable | Reply queued |
| UO4 | Configured | Last verdict was a match |
| UIO0–7 | One-byte input report, bit 0 first | Available to the lanes |

UO0 carries MISO. UO5–7 keep their usual fault functions. The input
side uses two sampling registers. Outputs are digital logic levels.
Use a bench simulator or the appropriate isolated front end. **Never
wire these logic pins directly to a USB cable or an Ethernet pair.**
Keep external drivers disabled during reset, deselection and mode
changes. A board needs the correct electrical levels, termination and
attach or carrier circuitry. No analog PHY, electrical compliance or
interoperability with a commercial host has been established.

## A low-speed device with a changing report

Run the host without a board using the repository's cocotb tests.

```sh
make -C test COCOTB_TEST_FILTER=usb_enumeration
```

The host chooses a test VID and enables USB over SPI. All remaining
traffic uses the two digital line inputs. The device responds to the
initial short descriptor read at address zero. The host requests address
63 and deliberately withholds the status ACK. The device still answers
at zero. After retry and ACK, it responds at 63. Next come full device
and configuration descriptors, configuration, the report descriptor
and interrupt polling. The host changes the input during a lost ACK.
The retry must return the original byte with the same PID. Only the
following acknowledged transfer may change both byte and toggle.

```mermaid
sequenceDiagram
  participant H as Digital host
  participant R as Rivet
  H->>R: SETUP and SET_ADDRESS(63)
  R->>H: ACK
  H->>R: IN at address 0
  R->>H: DATA1 empty
  H->>R: Retry IN at address 0
  R->>H: DATA1 empty
  H->>R: ACK
  Note over R: Address becomes 63
  H->>R: GET_DESCRIPTOR at 63
  R->>H: ACK
  H->>R: IN
  R->>H: DATA1 first eight bytes
```

The receiver reacquires the bit center on J/K edges. Six consecutive
ones require a stuffed zero. SYNC, the accepted PID bytes, bit counts,
CRC5 token residue 06 or CRC16 data residue B001 and a two-SE0 plus J
end pattern qualify packets. CRC values here are in reflected order.
A continuous SE0 observed for 64 clocks clears protocol state. This is
a reset detector threshold. A real host supplies the full bus reset.
The transmitter generates SYNC, NRZI, stuffing, CRC16 and EOP.

Endpoint zero has a maximum packet size of eight. It serves device,
configuration, HID and report descriptors with truncation to the requested
length. No descriptor exceeds 34 bytes. No full descriptor has a length
divisible by eight. Address and configuration changes commit on the
status ACK. Supported requests include GET_CONFIGURATION, selected
GET_STATUS forms and HID GET_REPORT, SET_IDLE and GET_IDLE. The device
reports one vendor-defined byte on interrupt endpoint 81 hex. Leave
the lane pins released to use them as external inputs, or route the
appropriate pad readback into the report. Drive changes only between
transactions if a coherent multi-bit sample is required.

This is a bounded HID personality. The stored idle rate is readable,
but interrupt polls always return data. There is no idle scheduler,
interrupt OUT, string table, suspend/resume, full-speed mode or
general control-write data stage. Unsupported SETUP requests can be
acknowledged and then stalled. Invalid traffic and late handshakes
outside the exercised sequences are not a conformance test.

## A filtered Ethernet reply

```sh
make -C test COCOTB_TEST_FILTER=manchester_filter
```

Supply the complete seven-byte 55 preamble and D5 delimiter. Carrier
must rise with the first half-cell and fall at the end of FCS. At four
clocks per bit, a one is low-low-high-high. The receiver uses center
edges to recover phase, tracks intervening boundary transitions and
rejects missing centers. The tests include a shortened cell and a
lengthened cell. This model relies on a clean, externally delimited
signal. It does not recover an arbitrary truncated preamble.

The receiver checks a 64–1518 byte frame from destination address
through FCS. It compares bytes 12 and 13 with the configured type and
can also compare a masked big-endian word at another byte offset.
Offset zero is the first destination byte. A nonzero mask requires both
bytes to precede the FCS. The complete received frame including FCS
must yield reflected residue DEBB20E3. Only then is the reply queued.
The transmitter waits for 384 quiet clocks (96 bit times), serializes
the frame and generates its own preamble, delimiter and FCS. A second
match while occupied cannot overwrite the queued response.

```python
# port is a tools.host.Port connected to an isolated digital fixture.
from host import Link
link = Link(port)
header = bytes.fromhex("020000000001 020000000002 88b5")
link.ethernet(header + bytes(range(46)), kind=0x88b5,
              offset=14, value=0xa510, mask=0xfff0)
# Now send a frame with payload starting in A5 10 through A5 1F.
print(link.status())
link.release()
```

The reply consists of 30–64 Witness words, high byte first. Preload
an even 60–128 bytes including any padding. Ethernet leases the memory
and locks out Witness commands. Release the link before replacing it.
There is one preloaded reply and one pending slot. This engine does
not implement address learning, collision handling, auto-negotiation,
link pulses, IP, UDP or a general network stack. The received field can
be read during a frame and is meaningful only after checking the verdict.
Poll the host bus with the input pins held independently of SPI.

## SPI register reference

Use the [host framing](architecture.md#host-wire-format). Register
numbers and success responses below are hexadecimal. Write registers
31–36 only while mode is zero. Successful writes return 5A followed
by their opcode. A rejected operation returns E030. Read values use
the full 16 bits, so interpret them according to the active mode.

| Opcode | Operation |
|---|---|
| 30 | 0 releases the port, 1 selects USB, 2 selects Ethernet, 3 selects [Relay](relay.md). Release before switching. Ethernet requires idle Witness storage with at least 30 rows and no overflow |
| 31, 32 | USB vendor and product IDs. Default FFFF and 0001 are lab placeholders. Use only identifiers you are authorized to use |
| 33 | Ethernet type, default 88B5 |
| 34 | Offset of the high byte of the optional field, low 11 bits, default 14 |
| 35, 36 | Field value and mask. Mask zero disables the field check |
| 37 | Queue a manual transmission while Ethernet is idle and the slot is empty |
| 38 | USB, Ethernet or Relay status. Zero in mode zero |
| 39 | Ethernet field, high byte first, or Relay register selected by argument bits 2–0 |
| 3A | Selected frame size in bytes in bits 9–2 and mode in bits 1–0 |

USB status has the rejected packet count modulo 16 in bits 15–12,
stage in 11–9, configured in 8, drive enable in 7 and address in 6–0.
Stages 0–4 mean waiting, reading, write status, read status and stall.
Ethernet status has accepted reply count modulo 256 in 15–8, verdict
in 7–4, then carrier, queued, transmitting and quiet interval active.
Verdicts 0–6 mean reset, match, line or preamble error, length or
alignment error, FCS error, filter miss and busy.

The [extended checks](../test/test.py) also exercise ±1.25% average
USB symbol drift, nonzero idle value, wrong endpoint, bad data length,
unconfigured polling, duplicate status, lost ACK, Ethernet field bounds
and a second frame before the quiet interval expires. Run `make campaign`
to include these cases. The standard nine-test gate replay uses the
shorter host sequences.

## Two clock-aligned exchanges

The fixed link engines above handle live data. For a repeatable bench
experiment, [burst.py](../tools/burst.py) compiles a complete packet and
response to the same Witness memory used for captured protocols. This
works with a scripted tester or digital front end that supplies aligned
samples and an exact external window. Use **Witness** in the offline
bench to rebuild the response, inspect the gate and change one input.
The command-line example arms repeat mode. The browser exports one shot.

```sh
python3 tools/burst.py usb > usb-fs.hex
python3 tools/burst.py rmii > rmii.hex
make bursts
```

From reset, send one line per SPI transaction. Check the pipelined
response of each write. UI3 and UI4 carry bits zero and one. Hold UI7
high for the request samples only. UO1 and UO2 are output bits zero
and one. UO3 is the external enable. Repeat mode rearms after success.
A mismatch stops the comparison. Read the diagnostics and rearm as in
[Witness](witness.md). The clock counts below start at physical pins
and include the two sampling registers. The browser starts at the
synchronized boundary and includes the programmed idle prefix in its
reply display.

| Experiment | Input | First active output | Store |
|---|---|---|---:|
| USB full speed, 36 MHz | 108 samples of an IN token for address 63 endpoint 1, D− on UI3 and D+ on UI4 | Six idle clocks after the window, then 135 clocks of DATA0 carrying FF with stuffing and CRC16 | 45 rows |
| RMII, 50 MHz | 288 dibits from preamble through FCS, low dibit first | 48 idle clocks, then 288 dibits of the response with TX enable | 63 rows |

The Ethernet example uses experimental EtherType 88B5, locally
administered addresses ending 01 and 02, and a padded one-byte payload.
A response swaps the addresses and changes the payload from 01 to 02.
The compiler calculates both FCS values. Every dibit must match, including
the incoming FCS. Other valid packets are ignored. Supply an RX-valid
window that includes preamble and excludes any trailing carrier toggles.

[The independent peer](../test/bursts.py) checks both replies twice and
changes the first, middle and two late samples separately. None of the
four damaged inputs may trigger a reply. Both experiments passed with
[delays from the selected routed netlist](https://github.com/Unlighter/ASIC-/actions/runs/51987658873)
at all three corners. The separate OpenSTA experiment checks register
paths with a 20 ns clock and nominal SPEF.

| Replay excerpt | Internal max-path slack | Internal min-path slack |
|---|---:|---:|
| [Slow](../evidence/logs/bursts-slow.txt) | +7.32 ns | +0.90 ns |
| [Typical](../evidence/logs/bursts-typ.txt) | +12.07 ns | +0.56 ns |
| [Fast](../evidence/logs/bursts-fast.txt) | +14.82 ns | +0.38 ns |

50 MHz is experimental. The [Tiny Tapeout target](physical.md) remains
40 MHz. The replay omits external I/O delay, analog behavior, clock
tolerance and setup/hold checks in the simulator. It cannot establish
board operation at 50 MHz. Full-speed USB here has no packet recovery,
descriptor service or ACK tracking. RMII has no elastic buffering or
arbitrary frame parser. For dynamic matching use the 10 Mbit/s engine.
