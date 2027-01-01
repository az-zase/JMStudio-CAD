# Actual state of the functions, version 1.0.3

[Русский](STATUS.md) · **English**

How to read it:

- **Tested in Blender**: the function passed the self-test of one of the versions 0.9.2 to 0.14.0 in Blender 5.3.1 on Windows 11. Since 0.14.0 the labels, the prong layout (1.0.1) and the manifest (1.0.2) have changed, and 1.0.3 brings the new name. Version 1.0.1 has been opened in Blender 5.3.1: screenshots show the panels, a bangle with a stone track, the cuts and the render studio working. The full self-test of the 1.0 versions has not been run yet.
- **Core only**: the calculation is checked by automated tests outside Blender.

| Function | State | Checked by | Limits |
|---|---|---|---|
| Install, registration, handlers | tested in Blender | self-test | disabling and enabling again: simulator only |
| Interface, 16 sections | done | screenshots of every section of 1.0.1 in Blender 5.3.1 | comfort of use not reviewed |
| **English interface, switching on the fly** | done | the Blender 5.3.1 report was made in Russian; automated tests: every string in the code is translated; simulator: no Russian words left in panels, messages, reports and files, pieces survive the switch | internal failure messages of the self-test stay in Russian |
| Parameters and live preview | tested in Blender | 290 changes without duplicates | smoothness while dragging a slider not measured |
| Rings: band, signet, solitaire, pavé, woven, openwork | tested in Blender | presets, parameters and Final | 4 to 5 strands need the height adjusted |
| **Finished model as one mesh** | tested in Blender | all pieces and presets are closed; volume, edges and flats compared with references | very large openwork pieces use a larger cell |
| Soft transition at prongs and beads | tested in Blender | no crease at the joint | up to 0.6 mm wide |
| Seat cutting while building | tested in Blender | 246.5 to 225.7 mm³ | made by Blender's solver, small unevenness around cuts; the finished model has none |
| Own stones: 22 cuts, 33 gemstones | tested in Blender | meshes, sizes, carats | typical proportions; set the height for a particular stone |
| Stone materials: refraction, dispersion | tested in Blender | nodes are built, the test frame is not empty | judge the realism by eye |
| Stone map, list, selection | done | map data in Blender | drawing over the viewport not checked |
| Settings: prong, paired, bezel, pavé, channel, seats | tested in Blender | the setting follows the stone | channel: one row |
| Prong parameters, seats, shared prongs, auto fit | tested in Blender | tip shapes; the seat removed 0.16 mm³ | norms are workshop practice, not a standard |
| CNC preparation: shrinkage, allowance, marks, files | tested in Blender | version 0.10.1; the mesh was rebuilt in 0.11 and is covered by automated tests | not a CAM: no toolpaths |
| Unrolled ring and relief, 16-bit TIFF | tested in Blender | heights and sizes compared with references | opening in ArtCAM not checked; under a head only the upper surface is visible |
| Render studio | tested in Blender | the scene is built, a test frame, settings return | judge the lighting by eye |
| Technical passport, model journal | tested in Blender | self-test | none |
| My elements (library) | tested in Blender | saving, inserting, removing | stores the parametric piece, not the finished mesh |
| Sprues | tested in Blender | mesh | casting modes are not calculated |
| Earrings, pendants, locket | tested in Blender | presets, parameters and Final | clasp tension is not calculated |
| Chains: cable, curb, rolo, diamond, decorative | tested in Blender | all presets; linking of links: core | none |
| Bismark, snake, cord | limited | tested in Blender | cast imitations |
| Bangles without stones | tested in Blender | new loops and clasp box: automated tests | the spring catch is finished by a jeweler |
| **Stones on rigid and twisted bangles** | tested in Blender | gaps, closed mesh, stones on the surface of the twist | blind holes under stones on a twisted bangle; through holes are a separate option |
| **Hinges in the stone bracelet** | tested in Blender | links and pins do not touch | wear and pin soldering are not modeled; find the gap for your printer by a test |
| **Track of stones on any piece** | tested in Blender | band and signet; woven, openwork and foreign meshes: automated tests | on openwork stones land only on metal, check the layout by eye |
| **Layouts on a surface, exact radius** | tested in Blender | radius, shift, setting follows the number of stones | dropped along the Z axis of the layout |
| **Removing and shifting single prongs, heads, stones, seats** | tested in Blender | 2 stones and 4 prongs of 40 removed, one moved, everything restored | after the number of stones changes, the nearest place stays removed; the main body cannot be removed |
| **Clasp and hinge position** | tested in Blender | clasp at 90, 45 and 180 degrees; parts do not touch in any position | at least 35 degrees between clasp and hinge |
| **Findings on the surface of a piece** | tested in Blender | moves around the piece; simulator: angle, size change, detaching | check the fit on uneven surfaces by eye |
| **Exact number of stones** | tested in Blender | exactly 21 stones; number, centering, a warning when they do not fit | none |
| Clasps and findings | limited | tested in Blender | spring forces are not calculated |
| Filigree, bands, knots, flowers, branches | tested in Blender | Preview | joining: see “Finished model” |
| Text and engraving | tested in Blender | letters are closed, engraving is cut | whole name pendant: core only |
| Relief from an image | done | core only | import SVG into Blender as a curve |
| Profile along a curve | tested in Blender | Bezier; NURBS: core only | none |
| Editing control points | not done | | use Blender's edit mode |
| Distribution without a surface | tested in Blender | circle; other layouts: core only | collisions by bounding circles |
| Modifier tools | tested in Blender | 15 of 16 | bend along a curve not checked |
| Checks: geometry, thickness, casting | tested in Blender | reference bodies | sprues are not calculated |
| CNC access check | limited | tested in Blender and on a reference groove | access, not toolpaths |
| Mass and alloys | tested in Blender | the two methods differ by less than 1 % | reference densities |
| Export STL, 3MF, OBJ, FBX | tested in Blender | STL is compared with the model | shrinkage is not applied to FBX |
| Export BLEND | done | not checked | none |
| Parameters in JSON, rollback | tested in Blender | self-test | none |

## Test results

- Self-test 0.12.0 in Blender 5.3.1, Windows 11 (December 29, 2026): 27 stages of 27 without errors or warnings.
- Self-test 0.14.0 in Blender 5.3.1, Windows 11 (December 30, 2026): 29 stages of 29 without errors or warnings.
- Version 1.0.0 differs from 0.14.0 in the number, the documents, the absence of notes in the code and one label (the gemstone “Emerald”). Otherwise the parsed code of both versions is identical.
- 1.0.1 changes only the layout of prongs around the stone (`generators/settings.py`). It is checked by automated tests and on a simulator.
- 1.0.2 changes the manifest and the note at the self-test and removes unused variables. A separate automated test checks the manifest rules; the archive has not been checked with `blender --command extension validate` yet.
- 1.0.3 changes only the name: Jewel Maker Studio CAD. Pieces are built exactly as before.
- Automated tests 1.0.3: 134 of 134.
- Not checked by hand: the look of the panels, dragging sliders, the stone map over the viewport, importing the set into ArtCAM, export to BLEND, macOS and Linux.
