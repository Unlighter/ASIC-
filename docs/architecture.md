# Programming Rivet

## System boundary

```mermaid
flowchart LR
  host["UI0–2 · SPI"] --> packet["32 bits + residue check"]
  packet --> A["Lane A · 2 × 32 words"]
  packet --> B["Lane B · 2 × 32 words"]
  packet --> W["Witness · 64 runs"]
  A <--> pinsA["UIO0–3"]
  B <--> pinsB["UIO4–7"]
  gate["UI7 · gate"] --> W
  data["UI3–6 · samples"] --> W
  A --> mux["Status / reply"]
  B --> mux
  W --> mux
  packet --> R["Relay · 8 byte registers"]
  W -->|64 instruction words| R
  A <-->|queues| R
  B <-->|queues| R
  R --> mux
  packet --> L["USB or Ethernet"]
  data --> L
  W -->|Ethernet frame words| L
  L --> mux
  mux --> out["UO1–4"]
  packet --> miso["UO0 · pipelined read"]
```

[Relay](relay.md) turns the recorder store into a third program memory.
It drives UO1–4 and issues one push or pop at a time on the lane request
bus. A valid host commit takes priority. The stalled operation retries at
the next available clock. Fetch, computation and direct pad writes can
continue during host traffic. Release the lease before recording.

The [digital link engines](links.md) can replace the waveform output.
Both lanes remain available. Ethernet takes a read-only lease on the
recorder RAM while active. USB leaves the RAM accessible. Stop replay
before selecting a link to avoid having a hidden reply in progress.

The lanes and [Witness](witness.md) advance on the same clock. They
have separate memories. A host command can address exactly one unit.
The lanes never drive each other's pads. Witness never changes UIO
enables. It borrows four status outputs for its response. Losing the
instantaneous status view is the cost of a four-bit replay port.
The host can always poll the lanes. UO5–7 retain their fault functions.

## Transaction model

A lane owns four adjacent pads. A can only drive UIO[3:0], B can only
drive UIO[7:4]. Every pin passes through two sampling registers. All
execution, SPI sampling, queues and bank writes share the rising system
clock. The system never clocks logic from an external pin.

```mermaid
flowchart LR
  H[SPI host] --> C[Length and CRC]
  C --> S[Staging bank]
  C --> T[4 × 8 TX]
  S <-->|at boundary| A[Active bank]
  A --> D[Decode and timer]
  T --> X[Output shift]
  D --> X
  X --> P[Registered data and OE]
  D --> P
  I[Pin samples] --> W[Wait, check, width]
  W --> D
  I --> Y[Input shift]
  Y --> ALU[Byte operations]
  ALU --> X
  ALU --> Y
  Y --> S[Saved byte]
  S --> ALU
  Y -->|publish| R[4 × 16 RX]
  R --> H
```

The diagram shows one lane. Each bank contains 32 words of 16 bits.
Four banks cost 2,048 storage bits plus write selection and read muxes.
Inferred registers permit single-cycle issue, concurrent fetch and upload,
and a portable RTL implementation. Capacity is the tradeoff. The I²C
images fill a bank. There is no external instruction fetch or hidden RAM.

At reset queues and control registers clear. Neither program nor FIFO
storage needs initialization. An empty FIFO cannot be read and execution
starts only after a full image. Do not rely on state across deselection.
Reset assertion clamps output enables even without clocks. After reset,
allow eight clocks with CS high before sending commands. Hold ena stable
during operation.

### A frame in four steps

1. **Stage.** BEGIN discards the previous partial upload. APPEND writes
   consecutive words of the inactive bank. SEAL requires exactly 32 words
   and also supplies the next open-drain mask. Pending banks are immutable.
2. **Exchange.** When stopped or at PC 0, a pending image wins over a new
   admission. Swap clears the datapath and fault, increments the epoch and
   releases pins for one clock. It preserves both queues. The next clock
   issues the new gate. A request accepted on the same edge as an admission
   may wait for that last old frame. An old-image fault can be cleared by
   the pending exchange, so poll before staging if its record matters.
3. **Admit.** PC 0 drives the idle pattern on every visit. Its two flags
   independently request a TX byte and room for one RX result. The engine
   waits here until both conditions hold. Admission zeroes Y, loop count
   and age. X receives the oldest TX byte or zero. Only this lane can
   produce an RX item, so its room cannot disappear during the frame.
4. **Retire.** PUBLISH enqueues Y and an image tag. END discards Y. Both
   return to PC 0. The last pin state persists until the next edge. A full
   queue cannot insert a mid-frame stall. A missing host can still leave
   gaps between frames or cause external arrivals to be missed.

A pending exchange preserves **queued TX data**. Drain it before changing
the TX interpretation. RX tags wrap after 128 exchanges, epoch after 256.
Explicit STOP cancels a pending exchange, clears both queues, resets the
epoch and releases the pins. Simultaneous queue accesses use pre-edge
availability. A push against full or a pop against empty fails even if
the opposite transfer also occurs.

## Instruction encoding

PC is five bits, in words. Assembly uses decimal or prefixed integers
and whitespace, with labels ending in `:` and comments after `#`.
Pin numbers are local 0 through 3. Pins in a pattern are printed 3 to 0.
A 1 or 0 requests a driven level and z requests release. In an open-drain
position 1 also means release. Place `.od 3` before the gate for pins 0
and 1. Output data and enables are resolved in registers. Pad pull-ups
and synchronization affect readback.

Opcode is bits 15..12. Unless stated otherwise, p is 11..10, v or direction
is bit 9 (1 selects LSB first), d is 4..0, and unused bits encode zero.
A duration t includes the instruction clock. Other instructions cost one
clock, except for waits and widths.

| Hex | Source | Payload and effect |
|---|---|---|
| 0 | gate kind pattern | PC 0 only. RX reserve bit 9, TX consume bit 8. auto, tx, rx, duplex. OE 7..4 and levels 3..0 |
| 1 | drive pattern t | Whole port, t−1 in 11..8, 1..16 clocks |
| 2 | sleep t | t−1 in 11..0, 1..4096 |
| 3 | wait p v t | First match advances. t−1 in 8..0, 1..512 attempts including the last |
| 4 | check p v | Halt on mismatch immediately |
| 5 | out p msb/lsb t | Drive selected end of X, shift in zero, t−1 in 8..0 |
| 6 | in p msb/lsb t | Sample into Y, shift left for msb or right for lsb, t−1 in 8..0 |
| 7 | count n | Load 1..255 in 7..0 |
| 8 | loop label | Decrement, take d unless result zero. Underflow faults |
| 9 | if p v label | Bit 8 clear. Take d on match |
| 9 | save | 9100. Save Y for subsequent transactions |
| A | jump label | Unconditional d |
| B | publish | Commit one result and return to gate. Requires reservation |
| C | load n | C0nn. X gets byte 7..0 |
| C | xor n, add n, and n | C2nn, C4nn, C6nn. Update Y with an immediate byte, modulo 256 |
| C | reply n | C8nn. X gets Y XOR n, leaving Y available to publish |
| C | fold n | CAnn. Consume one MSB of X into CRC accumulator Y using polynomial n |
| C | sample | CC00. Shift Y left four places and append P3…P0 |
| C | recall n | CEnn. Y gets the saved byte XOR n |
| C | set p v t | Bit 8 set, update only p, t−1 in 7..0 |
| D | bit i v label, ybit i v label | Compare X[i] or Y[i] with v, i in 7..5. Bit 8 selects Y |
| E | width p v lo hi | Count 0..31 additional matching samples. lo in 8..5, hi in 4..0. Advance on a different level inside the inclusive interval |
| F | end | Return without a result |

A gate outside PC 0 faults. Raw images can jump or wrap back to PC 0
without publishing. The assembler forbids a branch to the gate or a
fall-through past the last instruction. Firmware must implement its own
protocol checks before PUBLISH. The hardware cannot infer a valid stop bit.

### State between transactions

Admission clears Y and initializes X from TX or zero. The saved byte
survives admission and retirement. Reset, STOP and a bank exchange
clear it. SAVE is immediate. A fault later in the same transaction
does not undo a save, so validate a request before updating state.

FOLD uses the pre-edge XOR of the two high bits. X shifts left by one,
Y shifts left by one, and a one in the feedback position selects an XOR
with the immediate polynomial. Eight folds with 07 hex implement a
byte step for SMBus PEC. The [running example](../firmware/smbus_pec.rv)
saves the accumulator after each byte. RECALL 0 restores it when the
next byte arrives. For a command-dependent reply over two different
transports see the [counter compiler](studio.md).

### Timing example

For the UART transmitter at 25 MHz, COUNT costs one clock. Start and stop
each cost 217. Every data cell costs 216 for OUT plus one for LOOP.
END costs one. Total after admission is 2,172 clocks. For the receiver,
relative to the low start observation, the glitch check runs at 108, the
eight samples at 325 + 217k and the stop check at 2061. The next cycle is
the first possible publication. There is no oversampling vote.

For WIDTH, the preceding IF or WIDTH has already seen the first sample.
A detected run of N clocks therefore needs bounds on N−1. A high that
begins during the three-instruction idle loop can lose up to two samples
before detection. The learned windows apply at the observation point.
A reject stops the lane until another exchange or STOP and reload. The
watchdog counts from admission, including delays and polling loops. At
most 65,535 execution clocks are available, then the next non-gate edge
faults. At 25 MHz that budget is about 2.62 ms. It does not cover time
waiting at the gate.

## Host wire format

Use a dedicated four-wire SPI mode 0 link. Each CS assertion transfers
one 32-bit word, MSB first. Keep CS and each SCK half-phase stable at
least five system clocks. Use 1 MHz or less at 25 MHz, with 2 µs guards
on CS. For lane frames, MOSI bits 31..24 hold lane in bit 7 and opcode in bits 6..0, then
16 bits of argument. The last byte is CRC-8 polynomial 0x07, initial zero,
MSB first, no reflection or final XOR over the first three bytes. Incorrect
length or residue produces E0FF without issuing a request. This detects
transport errors but does not authenticate images or detect every dropped
or duplicated frame. Check the append index on every write.

Command bytes 20–2F hex select [Witness](witness.md#on-the-wire) instead.
MISO returns the previous response in bits 31..16 followed by zeros.
Send a status command to retrieve a pending response. MISO remains driven
when deselected. First response is 5249 hex. UO[7] indicates a malformed
last host frame. Unless Witness, Relay or a link owns UO[4:1], UO[6:5] are B,A fault, [4:3] B,A RX nonempty, [2:1] B,A
running (including waiting at gate), [0] MISO.

| Op | Request | 16-bit response, hex unless stated |
|---|---|---|
| 0 | STATUS | 15 running, 14 pending, 13 active bank, 12 staging, 11..8 fault, 7..4 RX used, 3..0 TX used |
| 1 | BEGIN | 5A01 or E002 when pending |
| 2 | APPEND word | Zero-based index or E003 |
| 3 | SEAL low nibble OD | 5A03 or E004 |
| 4 | STOP | 5A04 |
| 5 | PUSH low byte | 5A05 or E005 full |
| 6 | POP | Epoch modulo 128 in 14..8, data in 7..0, or E006 empty |
| 7 | FAULT | PC in 12..8, pin sample 7..4, reason 3..0 |
| 8 | DURATION | Last retired execution clocks or completed clocks preceding a fault |
| 9 | POSITION | Epoch 15..8 and PC 4..0 |
| 10 | AGE | Current wait or width counter 8..0 |
| 11 | PADS | OE 7..4 and output data 3..0 |
| 12 | BYTES | Saved byte in 15..8 and Y in 7..0 |
| other | Reserved | E001 except [Witness](witness.md) at 20–2A hex and [links](links.md) at 30–3A hex |

Fault codes are 1 bad gate, 2 budget expired, 3 wait timeout, 4 check
mismatch, 5 loop underflow, 6 invalid publication and 7 pulse outside
bounds. On a fault the lane clears its enables and stops. The peer is
independent. A swap clears diagnostics. No error path rolls back a
consumed TX byte or an already driven edge.
