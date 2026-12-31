<p align="center"><img src="docs/img/cover.png" alt="Jewel Maker Studio: jewellery CAD for Blender" width="100%"></p>

[Русский](README.md) · **English**

# Jewel Maker Studio (JMStudio)

Parametric jewelry CAD inside Blender. [Visit the project's website](https://azamatzaseev.ru/jewelmakerstudio). Change the size, the width or the stone, and the rows, prongs, seats and weight are worked out again for you. Free, no sign-up, open source.

**[Download the add-on 1.0.1](docs/download/jewelmaker_studio-1.0.1.zip)** · [Guide](jewelmaker_studio/README.en.md) · [What has been tested](jewelmaker_studio/STATUS.en.md) · [Changelog](jewelmaker_studio/CHANGELOG.en.md)

> Tested in Blender 5.3.1 on Windows 11: build 0.14.0 passed the self-test in full, 29 stages of 29. The prong fix in 1.0.1 has so far been checked by automated tests only. The add-on has not been tested on macOS or Linux yet.

<img src="docs/img/stages.webp" alt="One ring: drawing, wax, casting, finished with stones" width="100%">

## What it does

- **39 generators and 147 presets:** rings, earrings, pendants, chains, bracelets, clasps, flowers, filigree, knots, text and engraving.
- **Stones:** 22 cuts and 33 gemstones, weight in carats, a layout map, a stone list.
- **Settings:** prongs, paired and shared, bezel, pavé, channel. A track of stones fits any ring or bangle, even a twisted one.
- **Hand edits that keep the parameters:** remove a single stone, prong or bezel, move the clasp, and restore everything if you change your mind.
- **A finished model** as one even, watertight mesh with soft transitions at the prongs.
- **Production:** checks for thickness, casting and cutter access, shrinkage, allowance, sprues, STL and height maps for ArtCAM, export to STL, 3MF, OBJ and FBX.
- **A render studio** and a **technical passport** for every piece.
- **English and Russian interface**, switched without restarting Blender.

<img src="docs/img/pieces.webp" alt="Pieces built by the add-on's generators" width="100%">

The pieces in the picture were built by the add-on's generators and drawn for the website outside Blender. The full catalogue, 155 pieces and parts, is on the website.

### 22 cuts

<img src="docs/img/cuts.webp" alt="22 gem cuts" width="100%">

### 33 gemstones

<img src="docs/img/gemstones.webp" alt="33 gemstones from the add-on library" width="100%">

## Install

1. Download [jewelmaker_studio-1.0.1.zip](docs/download/jewelmaker_studio-1.0.1.zip) and do not unpack it.
2. In Blender 5.0 or newer: Edit → Preferences → Add-ons → arrow at the top right → **Install from Disk**.
3. In the 3D Viewport press **N**, open the **Jewelmaker** tab and follow the buttons of the “Getting started” panel.

No other add-ons or internet connection are needed. Change the language with the “Язык / Language” field in the same panel.

> Do not use Code → Download ZIP for installing: Blender needs the add-on archive from the link above.

## What is in the repository

| Folder | Contents |
|---|---|
| [`jewelmaker_studio/`](jewelmaker_studio) | add-on source code, guide, changelog |
| [`tests/`](tests) | automated tests that run without Blender |

Running the tests takes Python 3.13 and numpy.

```
cd tests
python -m unittest
```

## Found a bug

Run the self-test (Jewelmaker tab → “Settings”) and attach the report to a new issue. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[GPL-3.0-or-later](LICENSE). The license covers the add-on's code; the models you make are yours. The Fira Sans typeface on the website is distributed under the [OFL](docs/fonts/OFL.txt).

Blender is a trademark of the Blender Foundation. This project is not affiliated with it.

## From the Author

Thank you for using my jewelry generator. Visit my website [azamatzaseev.ru](https://azamatzaseev.ru) — there you'll find information about my other projects. 
With love, az_zase
