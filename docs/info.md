## How it works

Rivet runs two programs concurrently. A owns UIO 0–3 and B owns UIO 4–7.
Each lane has two 32-word instruction banks. A complete upload exchanges
banks between frames. The program can shift bits, wait on pins, qualify
pulse widths, loop, branch and publish a byte tagged with its image epoch.
Each lane has separate four-entry queues. Faults release that lane. A third engine records up to 64 four-bit runs
at one sample per clock. It can replay a capture or compare a new
request and answer on an exact match. The other lanes keep running.

## How to test

Supply 40 MHz (25 MHz for the original serial presets), hold CS high and reset low for at least eight clocks.
Release reset and wait eight clocks. Send four zero bytes in SPI mode 0
at 1 MHz on UI0 MOSI, UI1 SCK, UI2 CS active low. Read UO0 MISO.
The first two returned bytes are 52 49 hex. Use the repository host
tools to upload a program after each selection or power cycle. For
Witness use UI3–6 as data, UI7 as the sample window. Arm with UI7 low.
In replay and match modes UO1–4 carry the waveform in place of status.

## External hardware

Use 3.3 V logic, common ground and a dedicated host MISO input.
Use external pull-ups on open-drain SDA and SCL. Check bus rise time
before selecting a speed. Other voltage domains need level translators.
