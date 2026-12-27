## How it works

Rivet can run three programs concurrently. A owns UIO 0–3 and B owns UIO 4–7.
Each lane has two 32-word instruction banks. A complete upload exchanges
banks between frames. The program can shift bits, wait on pins, qualify
pulse widths, loop, branch and publish a byte tagged with its image epoch.
Each lane has a saved byte, a polynomial step and separate four-entry queues. Faults release that lane. A third engine records up to 64 four-bit runs
at one sample per clock. It can replay a capture or compare a new
request and answer on an exact match. The other lanes keep running.

Relay uses the 64-word store as program memory. It can pop either lane's
receive queue, compute on eight byte registers, and push either transmit
queue without host intervention. Its dedicated inputs are UI3–7 and its
four push-pull outputs are UO1–4. Use external buffers when needed.

An alternate mode selects a low-speed USB HID device at 24 MHz or a
10 Mbit/s Manchester frame matcher at 40 MHz. The former handles control
reads, addressing and endpoint retries. The latter checks a frame and
serializes a stored reply with a fresh FCS.

## How to test

Supply 40 MHz (25 MHz for the original serial presets), hold CS high and reset low for at least eight clocks.
Release reset and wait eight clocks. Send four zero bytes in SPI mode 0
at 1 MHz on UI0 MOSI, UI1 SCK, UI2 CS active low. Read UO0 MISO.
The first two returned bytes are 52 49 hex. Use the repository host
tools to upload a program after each selection or power cycle. For
Witness use UI3–6 as data, UI7 as the sample window. Arm with UI7 low.
In replay and match modes UO1–4 carry the waveform in place of status.

SPI opcode 30 hex takes argument 1 for USB, 2 for Ethernet or 3 for Relay. Use 0
to release the link. Ethernet requires 30 to 64 preloaded Witness words.
UI3 and UI4 sense D− and D+ or Manchester RX and carrier. UO1 and UO2
supply D− and D+ or Ethernet data and enable. UO3 enables the USB driver.
Relay requires a complete 64-word image loaded through the idle recorder.
Use 38 hex for status and 39 with a register number for readback.
See docs/links.md and docs/relay.md for example host code and limits.

## External hardware

Use 3.3 V logic, common ground and a dedicated host MISO input.
Use external pull-ups on open-drain SDA and SCL. Check bus rise time
before selecting a speed. Other voltage domains need level translators.
Use suitable external transceivers. Never connect digital pins directly
to a USB cable or Ethernet pair.
