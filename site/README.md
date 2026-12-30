# Project site

Run `make site` from the repository root. Use Python 3.11 with gdstk 1.0.3, NumPy, Pillow and Playwright 1.55.0. Install Icarus, sigrok-cli and Chromium or Google Chrome on PATH. The [workflow](../.github/workflows/pages.yml) contains the exact steps. The self-contained output is in `build/pages`. For a local server run `python3 -m http.server --directory build/pages`.

The builder checks trace digests and reads the layout data extracted from the v2.0.0 archive. The overview uses seven density projections, with vertical spacing for legibility. The full viewer uses the actual drawing coordinates. The experimental portrait is separate from the released layout. Replace `site/logo.svg` to change the project mark.

[The live site](https://unlighter.github.io/ASIC-/) is served from the root of the gh-pages branch. A relevant push to main builds and tests a Pages artifact. To publish a checked build with the current source setting, copy the contents of build/pages into a clean checkout of gh-pages, commit the changes and push. If the repository switches its source to GitHub Actions, the workflow deploys the artifact directly. The offline ZIP needs no hosted scripts or analytics. The external repository, viewer and release downloads still require a connection.
