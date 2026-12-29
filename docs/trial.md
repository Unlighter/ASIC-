# A test of the released chip

Can a new program generate a wire format picked after release? This page fixes the test before the public draw. [Weave 2 v2.0.0](https://github.com/Unlighter/ASIC-/releases/tag/v2.0.0) at `4dfcbe14845bfae83ba1cf052544f3cdc612f21f` is the hardware baseline. The archived functional netlist, RTL, physical inputs, host command set and station assembler must stay unchanged.

## Draw

Use the default drand network, [round 6771776](https://api.drand.sh/public/6771776), scheduled for **29 December 2026 at 22:45 UTC**. The ten candidates have logic-input decoders in the local sigrok installation. None has a dedicated wire transmitter in the released Weave 2 examples. The existing assembler, loader and simulator are available to every candidate.

| Decoder | Minimum transaction and use of the three draw bytes A, B, C |
|---|---|
| ps2 | Send A as a device byte with odd parity and stop |
| dali | Send a forward frame with an individual address from A and a light level from B |
| ir_nec | Send address A and command B with complements, demodulated envelope |
| ir_rc5 | Send a 5-bit address from A and a 6-bit command from B, demodulated envelope |
| rgb_led_ws281x | Send one pixel with green A, red B and blue C |
| dmx512 | Send a break, mark, null start code and three slots A, B, C |
| qi | Send one framed 8-bit signal strength value A with checksum |
| cec | Send a broadcast Vendor Command with operands A and B |
| mdio | Send a clause 22 write carrying the 16-bit word AB |
| i2s | Send a stereo pair containing A and B as the high bytes |

[The draw function](../bench/draw.py) ranks each candidate by SHA-256 of the raw randomness followed by its ASCII decoder ID, smallest first. The first four must run. Bytes 8 through 10 of the same digest supply the data, indexed from zero. No redraws or substitute protocols. If the round cannot be obtained, the result is pending.

## Evaluation

Load programs using normal host SPI commands. Generate the transaction using the stations, with no host intervention after launch. State the system clock for each test, up to 50 MHz. Capture the output values, enable masks and markers every clock on the portable RTL and released functional gates. Require the two traces to agree, check the waveform independently of the instruction sequence and require sigrok to recover the specified payload. Publish failures, including decoder limitations, alongside passes. A software-generated input trace alone earns no credit.

This tests transmit timing and programmability in digital simulation. It does not establish physical compliance, a complete stack, or an ability to handle arbitrary protocols. The round is public and the selection is replayable. A digest consistency check alone does not authenticate the beacon.
