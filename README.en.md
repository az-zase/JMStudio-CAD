<p align="center"><img src="docs/img/cover-en.webp" alt="Jewel Maker Studio CAD: jewelry CAD for Blender" width="100%"></p>

[Русский](README.md) · **English**

# Jewel Maker Studio CAD (JMStudio CAD)

Parametric jewelry CAD inside Blender. Change the size, the width or the stone, and the rows, prongs, seats and weight are worked out again for you. Free, no sign-up, open source.

**[Download the add-on 1.0.3](downloads/jewelmaker_studio-1.0.3.zip)** · **[Add-on website](https://azamatzaseev.ru/jewelmakerstudio/en/)** · [Guide](jewelmaker_studio/README.en.md) · [What has been tested](jewelmaker_studio/STATUS.en.md) · [Changelog](jewelmaker_studio/CHANGELOG.en.md)

> On the [add-on website](https://azamatzaseev.ru/jewelmakerstudio/en/) you can turn and rebuild a ring right in the browser, and browse a catalogue of 155 pieces and gemstones in 3D. Please visit the developer's website too: **[azamatzaseev.ru](https://azamatzaseev.ru/)**.

## What it does

- **39 generators and 147 presets:** rings, earrings, pendants, chains, bracelets, clasps, flowers, filigree, knots, text and engraving.
- **Stones:** 22 cuts and 33 gemstones, weight in carats, a layout map, a stone list.
- **Settings:** prongs, paired and shared, bezel, pavé, channel. A track of stones fits any ring or bangle, even a twisted one.
- **Hand edits that keep the parameters:** remove a single stone, prong or bezel, move the clasp, and restore everything if you change your mind.
- **A finished model** as one even closed mesh with smooth transitions at the prongs.
- **Production:** checks of thickness, casting and tool access, shrinkage, allowance, sprues, STL and height maps for ArtCAM, export to STL, 3MF, OBJ and FBX.
- **A render studio** and a **technical passport** for every piece.
- **English and Russian interface**, switched without restarting Blender.

<img src="docs/img/pieces-en.webp" alt="Rings, earrings, pendants, chains and bracelets built by the add-on" width="100%">

<sub>The pieces in this picture are built by the add-on's generators and drawn outside Blender. The screenshots below are taken in Blender itself.</sub>

## In Blender

<table>
<tr>
<td valign="top" width="33%"><b>Stone seats</b><br>A twisted bangle from a built-in preset. The seats and beads are already cut and follow the twist; the stones come next.<br><br><img src="docs/img/screens/work-seats.webp" alt="Stone seats" width="100%"></td>
<td valign="top" width="33%"><b>Stone track</b><br>The stones sit on the surface and turn with the twist. Pick the setting from one list: prongs, bezel, pavé, channel, shared prongs or seats only.<br><br><img src="docs/img/screens/work-track.webp" alt="Stone track" width="100%"></td>
<td valign="top" width="33%"><b>Final shot</b><br>Studio and render sets up the lights, camera and backdrop with one button. This is the bangle right in the Blender viewport, before the image is saved.<br><br><img src="docs/img/screens/work-studio.webp" alt="Final shot" width="100%"></td>
</tr>
</table>

<details>
<summary><b>Every section of the panel: 15 screenshots</b></summary>

Taken in Blender 5.3 with the English interface.

<table>
<tr>
<td valign="top" width="33%"><b>The Jewelmaker tab</b><br>The whole add-on lives on one sidebar tab. The sections follow the work from the first step to export.<br><br><img src="docs/img/screens/list.webp" alt="The Jewelmaker tab" width="100%"></td>
<td valign="top" width="33%"><b>Getting started</b><br>Eight steps from an empty scene to a file for the machine. The buttons unlock as the model progresses.<br><br><img src="docs/img/screens/start.webp" alt="Getting started" width="100%"></td>
<td valign="top" width="33%"><b>Rings, earrings, pendants</b><br>The plus adds a piece; the icon on the right opens its presets.<br><br><img src="docs/img/screens/catalog.webp" alt="Rings, earrings, pendants" width="100%"></td>
</tr>
<tr>
<td valign="top" width="33%"><b>Chains and bracelets</b><br>A chain, a bangle, a stone bracelet and eight kinds of clasps and findings. A clasp or hinge can be placed on a piece and moved around it.<br><br><img src="docs/img/screens/chains.webp" alt="Chains and bracelets" width="100%"></td>
<td valign="top" width="33%"><b>Stones</b><br>Cut, gemstone and size, a stone track on a piece, a layout map, a stone list and a gap check.<br><br><img src="docs/img/screens/stones.webp" alt="Stones" width="100%"></td>
<td valign="top" width="33%"><b>Stone settings</b><br>Prongs, paired and shared prongs, bezel, pavé, channel or seats only. The sizes are fitted to the stone.<br><br><img src="docs/img/screens/settings.webp" alt="Stone settings" width="100%"></td>
</tr>
<tr>
<td valign="top" width="33%"><b>Distribution and elements</b><br>Layouts on a piece, in a circle, spiral or grid, along a curve, or random with limits. Your own parts are kept in My elements.<br><br><img src="docs/img/screens/layout.webp" alt="Distribution and elements" width="100%"></td>
<td valign="top" width="33%"><b>Flowers, ornaments, text</b><br>A flower, leaf, branch, free form and a profile along your own curve. Below: relief, borders, filigree, knots and engraving.<br><br><img src="docs/img/screens/art.webp" alt="Flowers, ornaments, text" width="100%"></td>
<td valign="top" width="33%"><b>Geometry</b><br>Booleans, bevels and fillets, thickness, smoothing, arrays, hollowing and mesh repair.<br><br><img src="docs/img/screens/geometry.webp" alt="Geometry" width="100%"></td>
</tr>
<tr>
<td valign="top" width="33%"><b>Materials and mass</b><br>An alloy with its density and price, your own alloys, and the mass worked out from the model volume.<br><br><img src="docs/img/screens/materials.webp" alt="Materials and mass" width="100%"></td>
<td valign="top" width="33%"><b>Production</b><br>Checks of the mesh, wall thickness, casting and tool access. Sprues are added here too.<br><br><img src="docs/img/screens/production.webp" alt="Production" width="100%"></td>
<td valign="top" width="33%"><b>CNC and ArtCAM preparation</b><br>A separate mesh for the machine: wax or metal, shrinkage, allowance, stone marks and TIFF height maps. ArtCAM itself calculates the tool paths.<br><br><img src="docs/img/screens/cnc.webp" alt="CNC and ArtCAM preparation" width="100%"></td>
</tr>
<tr>
<td valign="top" width="33%"><b>Studio and render</b><br>Backdrop, angle, metal finish, frame and quality, with a transparent background and a 360° turntable.<br><br><img src="docs/img/screens/studio.webp" alt="Studio and render" width="100%"></td>
<td valign="top" width="33%"><b>Export and passport</b><br>STL and other formats, a check before saving and shrinkage compensation. A technical passport is saved next to the model.<br><br><img src="docs/img/screens/export.webp" alt="Export and passport" width="100%"></td>
<td valign="top" width="33%"><b>Settings</b><br>Language, millimeters, hints, saving parameters to a file and the self-test.<br><br><img src="docs/img/screens/prefs.webp" alt="Settings" width="100%"></td>
</tr>
</table>

</details>

## Gemstones

<img src="docs/img/stones-en.webp" alt="22 cuts and 33 gemstones" width="100%">

## Production

<img src="docs/img/production-en.webp" alt="A close-up of the even mesh and height maps for the machine" width="100%">

## Install

1. Download [jewelmaker_studio-1.0.3.zip](downloads/jewelmaker_studio-1.0.3.zip) and do not unpack it.
2. In Blender 5.0 or newer: Edit → Preferences → Add-ons → arrow at the top right → **Install from Disk**.
3. In the 3D Viewport press **N**, open the **Jewelmaker** tab and follow the buttons of the “Getting started” panel.

No other add-ons and no internet connection are needed. The language is set in the “Язык / Language” field on the same panel.

> Do not use Code → Download ZIP to install: Blender needs the add-on archive from the link above.

**Tested:** Blender 5.3.1, Windows 11. Build 0.14.0 passed the self-test in full, 29 stages of 29; the changes in the 1.0 versions are covered by automated tests. The add-on has not been tested on macOS or Linux yet.

## What is in the repository

| Folder | Contents |
|---|---|
| [`downloads/`](downloads) | the archive to install |
| [`jewelmaker_studio/`](jewelmaker_studio) | add-on source code, guide, changelog |
| [`tests/`](tests) | automated tests that run without Blender |
| [`docs/`](docs) | pictures for this page |

To run the tests you need Python 3.13 and numpy.

```
cd tests
python -m unittest
```

## Found a bug

Run the self-test (Jewelmaker tab → “Settings”) and wait until it finishes, which may take several minutes. Attach the report to a new issue. More in [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[GPL-3.0-or-later](LICENSE). The license covers the add-on code; the models you make belong to you.

Blender is a trademark of the Blender Foundation. This project is not affiliated with it.

---

Author: Azamat Zaseev. Developer's website: **[azamatzaseev.ru](https://azamatzaseev.ru/)** · Add-on website: **[azamatzaseev.ru/jewelmakerstudio](https://azamatzaseev.ru/jewelmakerstudio/en/)**
