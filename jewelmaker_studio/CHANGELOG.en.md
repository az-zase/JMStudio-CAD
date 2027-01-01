# Changelog

[Русский](CHANGELOG.md) · **English**

## 1.0.3 – January 1, 2027

- **New name: Jewel Maker Studio CAD, JMStudio CAD for short.** It appears in the extensions list, the panel, the passport, the self-test report and in STL, OBJ and 3MF files.
- The tab is still called Jewelmaker. The update installs over the old version; your pieces, presets and settings stay where they are.

## 1.0.2 – December 31, 2026

- A note under the “Self-test” button says that the test may take a while and should be left to finish.
- The manifest follows the Blender Extensions rules: the tagline and the reason for file access are within 64 characters, the author, website and year are given, the obsolete `bl_info` block is gone.
- Unused variables and imports removed from the code. Pieces are built exactly as before.

## 1.0.1 – December 30, 2026

- **Prongs on hearts and pears are symmetrical.** With 5 prongs, the number the add-on itself suggests for these cuts, one side of the stone got two prongs and the other got one. Now one prong holds the tip and the rest stand in pairs on the left and right. On a heart with 5 prongs none falls into the cleft any more.
- The same applies to ovals with 3, 5 and 7 prongs, and to trillions, triangles, shields, princess cuts and hexagons where the layout was lopsided.
- Even prong counts on ovals, pears and marquises, and all built-in presets, are unchanged.
- An existing piece takes the new layout when you change any of its parameters. If you removed or moved single prongs, check those edits: neighbouring prongs may have shifted.

## 1.0.0 – December 30, 2026

The first version without the “beta” label. Build 0.14.0 passed all 29 self-test stages in Blender 5.3.1 on Windows 11 without errors or warnings: 173 pieces and presets, 670 extreme values, 345 parameter changes, stones on bangles, editing single parts, clasp position, the studio, CNC preparation, the passport and export.

- The functions are the same as in 0.14.0. One fix: in the English interface the gemstone “Emerald” was labelled “Emerald cut”.
- The source code in the archive is lighter: working notes have been removed.
- The guide, the status table and the website with a catalogue of pieces, cuts and gemstones are updated.

## 0.14.0 – December 29, 2026

- **English interface.** All labels, tooltips, messages, warnings, reports, the technical passport, the machine sheet and preset names are translated: more than 2100 strings.
- **Language choice** “Язык / Language” in the “Getting started” and “Settings” panels and in the add-on preferences. It switches without a restart; pieces and parameters do not change. “Auto” follows the language of Blender and the system.
- Names of cut modifiers, service collections and studio materials no longer depend on the language. In files from earlier versions they are renamed on opening.
- The guide, the changelog and the status table in two languages.

## 0.13.0 – December 29, 2026

Version 0.12.0 passed all 27 self-test stages in Blender 5.3.1. Requested changes: remove single prongs and bezels, move the clasp and hinge, set the number of stones.

- **Removal by parts.** For a stone you can remove the whole place, only the stone, only its prongs and head, or only the seat. Pressing X on a stone is remembered too.
- **“Edit parts separately”**: every pavé bead, prong, head, link, hinge loop and clasp part becomes its own object. Box-select, delete and move them, then put them back together.
- **Edits survive** changes of size, width and number of stones, and are part of Final, export and machine preparation. Everything removed can be restored.
- **The clasp and the hinge move around** the bangle. The clasp box now sits with its middle at its angle, so the distance to the stones is equal on both sides. New preset “Stones on top, clasp on the side”.
- **“Place on a piece”**: any clasp, pendant or stone sits on the surface, moves by angle and travels with the surface when the size changes.
- **An exact number of stones** for the bangle, the hinged bracelet, the track ring, the track on a piece, the circle and the curve.
- **Speed.** The track on a piece took very long to rebuild: the setting was first built from positions that were not ready, all seats fell into one point, and the exact solver worked through their intersections. Positions are now right from the start, and separate seats are cut by the fast solver.
- A copy of a piece (Shift+D) gets its own stones and no longer takes them from the original.
- Self-test: new stages “Separate parts” and “Position of findings”, and a measurement of the cutting time. 29 stages in total.

## 0.12.0 – December 29, 2026

- **Stones on a bangle**: plain, twisted, open and hinged. Arc, rows, shift, all cuts, six kinds of setting. Stones go around the clasp, the hinge and the end balls.
- **Stones along the twist** on one or several faces.
- **A stone bracelet on hinges**: tongue, fork, pin, room for a clasp, a single link for casting, bend calculation. The older rigid bars remain as an option.
- **A hinged bangle** with real loops and a clasp box.
- **“Stone track on a piece”**: stones, setting and cuts in one step on any ring, bangle or mesh.
- **Layouts land on the surface**: circle, radial circles, spiral, grid. Stones follow the normal.
- **Radius**: the outer circle is always exactly at the radius you set; an inner radius and a stone in the center are added.
- **The setting follows the whole layout** when the number of stones changes.
- “Apply size” and “Replace cut” on a stone of a layout change the whole layout.
- Pavé in several rows: shared beads between three and four stones.
- Joining long pieces is faster, and parts with nearly matching edges no longer produce narrow faces.
- Self-test: 27 stages.

## 0.11.0 – December 28, 2026

- **The finished model is built in a new way.** Final no longer uses Blender's booleans. The surface is assembled anew from even cells, points lie on the original smooth shape, and hole edges lie exactly on the line of intersection.
- **A soft transition** where a prong, bead or head leaves the body. The width is adjustable, 0 gives a sharp joint.
- The ring, heads, prongs, beads, engraving and layouts become one part. “Return to building” or any parameter change brings the separate parts back.
- Three mesh densities: draft, normal, fine.
- Export, render, checks, passport and machine preparation use this same mesh.
- Self-test: 25 stages.

## 0.10.1 – December 28, 2026

- Step 2 of “Getting started” opens the list of all rings with presets instead of always creating the same ring.
- “Start from scratch” clears the scene of Jewelmaker pieces and restores the initial settings.

## 0.10.0 – December 28, 2026

JewelCraft is no longer needed.

- **Stones.** The add-on builds 22 cuts and 33 gemstones itself: facets, density, weight in carats, a material with refraction and dispersion.
- **A stone map** over the model, a stone list, selection by feature.
- **Prongs** with section, thickness, overlap, height, four tip shapes, tilt, rails and a seat for the girdle. “Fit to the stone” sets sizes by workshop norms.
- **Cutters** with hole shape, azure, flare, depth and a negative gap.
- **CNC and ArtCAM preparation**: a mesh for wax or metal, shrinkage, allowance, marks instead of holes, the ring unrolled and relief in 16-bit TIFF.
- **Studio**: light, backdrop, camera, materials and render settings in one click.
- **Technical passport** in the .blend file, in HTML and JSON on export, and a journal of all models.
- **My elements** and **sprues**.

## 0.9.0 to 0.9.3 – December 27 and 28, 2026

The first builds: the geometry core, 38 generators, settings, distribution, checks, mass, export and the self-test. Fixes based on self-test reports from Blender 5.3.1.
