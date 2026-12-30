# Center artwork trial

This branch tests a pinless drawing at (773.28, 223.02) µm, centered on the tile. The LEF excludes placement and Metal1/Metal2 routing from its 177.60 × 264.60 µm footprint. Only Metal2 carries the drawing. The top two routing layers remain available across the macro. There are no pins or electrical signals in the artwork.

The mask is a monochrome interpretation of the supplied character illustration, made with image generation. It is separate from the release design. Rights in the depicted character remain with the respective rights holders. Use an original or cleared design for distribution or fabrication.

To regenerate the physical abstracts, install gdstk 1.0.3 and run `python3 art/mask.py` from the repository root. The 160 × 240 text grid is the source for this experiment. A new 2:3 stencil can replace it using Pillow and `--stencil file.png`. Any change needs a fresh route, timing review, DRC, precheck and gate tests. A standalone macro does not demonstrate a passing die.
