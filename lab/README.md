# Run the bridge offline

Download [Signum-Map.zip](Signum-Map.zip), extract it and open **Signum-Map.html** in Chromium. Select **Run the bridge** and inspect station D after the third transfer. Two writes succeeded and one address was rejected, so R5 reads `02` and R6 reads `01`.

To follow a single reply, compare the [SPI and UART traces](../docs/laptop.md#match-the-two-time-scales). Look for `0xC2` on MISO first, then on UIO5. The UART sends the least significant bit first.

Choose **Back to map** to trace the wires. Drag to pan, scroll or pinch to zoom and press **0** to reset the view. The ZIP includes five SVG diagrams for printing or opening separately.

[Signum.html](Signum.html) is the stand-alone program editor. Download the raw file before opening it. For the two clock presets added after the original release, use the [online editor](https://unlighter.github.io/Signum/studio.html#21). The [layout explorer](https://unlighter.github.io/Signum/stack.html) shows the physical wiring.
