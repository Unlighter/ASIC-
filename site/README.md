# Project site

## Edit the website

| Page | HTML | CSS | JavaScript |
|---|---|---|---|
| Homepage | [index.html](index.html) | [screen.css](screen.css) | [explore.js](explore.js) |
| Layer explorer | [stack.html](stack.html) | [stack.css](stack.css) | [stack.js](stack.js) |

Edit the files in this directory. The [builder](build.py) copies them into `build/pages` and supplies the measurements in `data.js`. Rebuilding replaces edits made directly in the output directory. The README navigation on GitHub lives in [the root README](../README.md).

## Build and publish

Run `make site` from the repository root. Use Python 3.11 with gdstk 1.0.3, NumPy, Pillow and Playwright 1.55.0. Install Icarus, sigrok-cli and Chromium or Google Chrome on PATH. The [workflow](../.github/workflows/pages.yml) contains the exact steps. The self-contained output is in `build/pages`. For a local server run `python3 -m http.server --directory build/pages`.

The builder checks trace digests and reads the current four-memory 65 MHz layout, the 50 MHz release and both 60 and 65 MHz artwork archives. The 65 MHz layer explorer has 13 visibility controls. The original layout inspectors remain available. Each artwork viewer opens directly on the Metal2 portrait. The 50 MHz viewer starts at the supply trunks. The experimental portrait is separate from the released layout. The Pages version of the studio appends 60 and 65 MHz four-transmitter demos to the 20 original presets. The released studio remains independently reproducible. Replace `site/logo.svg` to change the project mark.

[The live site](https://unlighter.github.io/Signum/) is served from the root of the gh-pages branch. A relevant push to main builds and tests a Pages artifact. To publish a checked build with the current source setting, copy the contents of build/pages into a clean checkout of gh-pages, commit the changes and push. If the repository switches its source to GitHub Actions, the workflow deploys the artifact directly. The offline ZIP needs no hosted scripts or analytics. The external repository, viewer and release downloads still require a connection.

## Rebuild the illustrations

Run these commands from the repository root after installing the site dependencies. The first two commands rebuild the 65 MHz geometry. The remaining commands build the site and optional local previews. The README uses separate [KLayout exports](../docs/laptop.md#export-the-four-pictures).

```sh
python3 tools/layout.py --plain65
python3 test/layout_check.py --plain65
make site
python3 site/preview.py
```

The [geometry builder](stack.py) checks the GDS hash for build #28. It uses the seven verified metal and via drawings, plus active, gate poly, contacts, instance boundaries and top-level pins. The 36 full-height Metal4 supply rails are split out for independent visibility. The preview uses coverage images. At 12× zoom the full viewer fetches compressed rectangles with integer nanometre coordinates. Vertical spacing is adjustable for inspection and has no physical scale. The compact view on the homepage uses the overview images.

The full die opens with every layer visible. The [Metal 2 preset](https://unlighter.github.io/Signum/stack.html#wiring) isolates the second metal level. The [logic preset](https://unlighter.github.io/Signum/stack.html#logic) centers the view on the same XOR gate as the KLayout instructions. SRAM labels are optional.

The archived build #23 [cell drawing](cells.py) crops a group of placed cells and enlarges the same inverter instance on the right. Its input and output positions come from the pin labels in the IHP cell. The optional local WebP in `build/` uses the same projection and layer ordering as the viewer. Chromium versions, fonts and image codecs can affect preview pixels.

## Check the figures before rebuilding

Run `make figures` from the repository root with Python 3.11. The check reads the [Surfer presets](../tools/scope.py) and VCD files to compare the visible edges with the six annotated plots. It also checks each square in the UART chart against [the recorded sweep](../evidence/margin.json).

The three bridge views share a recording. For example, the byte received on MISO in the [SPI view](../docs/traces/spi.svg) leaves on UIO5 in the [UART view](../docs/traces/uart.svg). The [laptop guide](../docs/laptop.md#match-the-two-time-scales) shows how to line up their cycle numbers with the picosecond axis in Surfer.

## Regenerate the waveform plots

```sh
python3 signum/v2/gates.py
python3 site/waveforms.py --check
```

The first command runs functional simulation using the original 50 MHz layout and the clocks specified by each example. It needs network access for the pinned IHP cell models unless they are cached. The second checks each plotted capture against the recorded SHA-256 hash and compares the regenerated SVG and VCD bundle with the checked-in copies. Omit `--check` to write the files. Each VCD starts at cycle zero, with the sampling clock rounded to the nearest picosecond at each timestamp. The bridge file includes resolved pad values and the active-high SPI select. USB idle levels are supplied while the output drivers are released.
