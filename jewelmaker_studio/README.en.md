# Jewel Maker Studio CAD (JMStudio CAD) 1.0.3

[Русский](README.md) · **English**

Parametric jewelry CAD for Blender: from a stone and a prong to a render and a file for the machine. Works without other add-ons.

**Add-on website:** [azamatzaseev.ru/jewelmakerstudio](https://azamatzaseev.ru/jewelmakerstudio/en/): a catalogue of pieces, 22 cuts and 33 gemstones in 3D.

**Please visit the developer's website too:** [azamatzaseev.ru](https://azamatzaseev.ru/).

**Testing.** Everything in version 1.0 passed the self-test in Blender 5.3.1 on Windows 11: 29 stages of 29, no errors or warnings (report of build 0.14.0, December 30, 2026; the prong layout and some labels have changed since, checked by automated tests outside Blender). The add-on has not been tested on macOS or Linux. The state of every function is listed in [STATUS.en.md](STATUS.en.md).

## Install

1. Blender 5.0 or newer; the add-on is made for 5.3.
2. Edit → Preferences → Add-ons → arrow at the top right → **Install from Disk** → choose `jewelmaker_studio-1.0.3.zip`. Do not unpack the archive.
3. JewelCraft is not needed. If you have it, you can remove it: stones in old files will stay.
4. In the 3D Viewport press **N** and open the **Jewelmaker** tab.
5. In the “Jewel Maker Studio CAD” panel press **Set up the scene in millimeters**.

## Language

Jewelmaker tab → “Getting started” or “Settings” → the **“Язык / Language”** field: “Авто / Auto”, “Русский”, “English”. The same field is in Edit → Preferences → Add-ons → Jewel Maker Studio CAD.

Labels change at once, there is no need to restart Blender, and pieces keep their parameters. “Auto” takes the language of Blender or, if that is not set or is English, the language of the system. Messages, reports, the passport, the machine sheet and the names of new objects follow the chosen language too. Objects that already exist keep their names.

## First run: the self-test

Jewelmaker tab → **Settings** → **Self-test**. The add-on creates a temporary scene, checks every generator, parameter changes, seat cutting, stones, a test render and export, then removes everything it made. Blender does not respond meanwhile; this can take several minutes.

The report appears in the main panel and is saved to `selftest_report.txt` (the message shows the path). Lines marked `[X]` are errors: attach the file to a new issue, you do not need to fix any code.

From the command line:

```
blender -b --python-expr "import bpy; bpy.ops.jms.selftest()"
```

## Your first piece: the “Getting started” panel

It is the second panel from the top in the Jewelmaker tab. Press the buttons in order:

1. “Set up” switches the scene to millimeters.
2. “Choose a piece”: rings and bracelets with presets. For stones take “Track and pave”, “Solitaire / cocktail” or “Stone bracelet”. Your own presets are saved in the “Builder” and appear in the same list.
3. “Place stones”. For a plain ring or bangle there is “Add stones with a setting” instead: choose the cut, the size and the type of setting.
4. Size, width, stone: the ring changes right away.
5. “Assemble Final”: the body, prongs and seats become one even mesh.
6. “Check” and “Mass”.
7. “Set up studio”: lights, backdrop and camera are ready.
8. A file for printing or a set for ArtCAM.

“Start from scratch” removes every Jewelmaker piece from the scene and restores the initial settings. The add-on does not remember the last ring: new pieces always start from the chosen preset.

If nothing is selected, the buttons go gray and step 2 offers to select the piece again.

## One stone on a plain ring

1. **Rings** → “Band / wedding ring”.
2. Keep it selected: **Stones** → cut, gemstone, size → “Add a stone”. It lands on top of the ring.
3. **Stone settings** → “Prongs” (the stone stays selected). The seat is cut into the ring by itself.

## Stones on a bangle

1. **Chains and bracelets** → “Bangle”. To start with stones: the list icon to the right of the button → “With a stone track”, “Pave in three rows” or “Channel all the way round”, then **Stones** → “Place stones in seats”.
2. If you already have a bangle: select it → **Builder** → the “Stones” group → tick “Stones on the bracelet” → **Stones** → “Place stones in seats”. The same in one step: **Stones** → “Stone track on a piece” → type of setting.
3. In the “Stones” group: size, gap, “Fill arc” (180 is the upper half, 360 the full circle), “Rows”, “Sideways shift”. The number of stones is recalculated by itself.
4. Hinge and clasp: the “Construction” group → “Hinge and clasp”. Stones go around the clasp and the hinge.
5. If you have a fixed number of stones: “How many stones” → “Exact number” → “Number of stones”. They are centered with the gap you set. The “Track and pave” ring, the stone bracelet and the track on a piece have the same option.

## Removing extras: stones, prongs, bezels, seats

Removing parts does not break the parameters: you can still change the size and restore what was removed.

**A stone and what holds it**

1. Select one or several stones; press B for a box.
2. **Builder** → “The whole stone”, “Stone only”, “Prongs and head only” or “Seat only”.
3. Prongs shared with a neighbor stay, because they hold the neighbor. The X key removes only the stone.

**A single prong, a bezel, a clasp part**

1. Select the piece → **Builder** → “Edit parts separately”. Every prong becomes its own object.
2. Click a part or box several. “Select similar” takes all parts with the same name.
3. Remove: “Delete selected” or X. Move: G.
4. “Show seats” adds wireframes of the seats; they can be removed too.
5. “Done, put the parts back together”. “Assemble Final” does this by itself.

A setting made with a button in “Stone settings” or with “Stone track on a piece” is a separate piece: select its prongs, not the ring.

**Restoring:** “Restore removed parts” in the “Builder” brings back everything, or only stones, prongs, seats or shifts.

An edit remembers the place of the part. If the number of stones changes, the nearest place stays empty. The shank, the halves of a bangle and other main bodies cannot be removed this way.

## Moving a clasp, a hinge or a pendant

- **Hinged bangle:** **Builder** → the “Construction” group → “Clasp position” and “Hinge position”. 0 is the top, 90 the side, 180 the bottom. Stones go around the clasp evenly on both sides. A ready example is the preset “Stones on top, clasp on the side”.
- **Open bangle:** “Opening position” in the same group.
- **Stone bracelet:** “Room for clasp” and “Clasp position” in the “Joints” group.
- **Any other part** (something from “Clasps and findings”, a pendant, a head, a stone): select the piece, then Shift-select the part → **Chains and bracelets** → “Place on a piece”. The “Builder” then shows the angle around the piece, the sideways shift, the height and the rotation. When the size changes, the part travels with the surface.

## Stones on a twisted bangle

1. **Chains and bracelets** → the list next to “Bangle” → “Twisted, stones follow the twist” → **Stones** → “Place stones in seats”.
2. For your own bangle: “Section” → “Twisted”, then tick “Stones on the bracelet”. “Follow the twist” leads the stones along a face of the twist.
3. “Faces with stones” sets how many faces to fill, from one to four. “Turns” is how tightly the bangle is twisted. “Reach around the sides” is how far the stones go toward the wrist; 180 wraps all the way.
4. If a stone does not fit the face, make the bangle wider and thicker or the stone smaller. The add-on tells you the width available.

## A stone bracelet with hinges

1. **Chains and bracelets** → “Stone bracelet”. Links come joined by hinges: tongue, fork, pin.
2. **Builder** → the “Joints” group: pin diameter, hinge gap, “Room for clasp”. “Link joint” switches between hinges and the older rigid bars.
3. To look at a hinge, zoom in or turn on “One link only”.
4. For casting: “One link only”, with pins as a separate part. The calculated data show how many links you need and how far the bracelet bends toward the wrist and away from it.
5. In the finished model links and pins stay separate and the gaps are not filled.

## A track of stones on any ring

1. Select a ring or a bangle; your own mesh works too.
2. **Stones** → cut and size → “Stone track on a piece” → type of setting. Stones, the setting and the cuts appear.
3. Select any stone of the track: the “Builder” shows the arc, rows, gap and shift. “Own turns around the piece” wraps the track around even a plain ring.
4. Change the ring size and the stones, setting and cuts rebuild. To resize all stones, select one of them and press “Apply size to selected”.

## Stones in a circle on a surface: where the radius is

1. Place a stone: select the piece → **Stones** → “Add a stone”.
2. Select the piece, then Shift-select the stone → **Distribution** → “In a circle” or “Radial circles”. The stones land on the surface.
3. **“Circle radius”** is in the “Builder” and in “Distribution”. It shows when the layout or any of its stones is selected. The arms of the cross in the middle of the layout reach exactly to that circle.
4. “Radial circles”: “Circle radius” is the outer circle, “Inner radius” the smallest one, “Rows / circles” is how many there are, “Stone in the center” is optional.
5. To move or rotate the whole pattern, select the layout (the cross) and move it; the stones drop onto the surface again.
6. Setting: select the layout or its stones → **Stone settings** → the type you need. The setting follows the number of stones.

## Key ideas

- **Preview and Final.** Preview is for building: a quick mesh with separate parts. Final is the finished model as one mesh. Export, render and machine preparation assemble Final by themselves. Any parameter change returns to building.
- **“Lock in” and “Revert changes”.** The first remembers the parameters, the second returns to them.
- **Cutters** are a hidden wireframe object subtracted by a modifier. Beads and channel walls are a separate part, so the cut does not take them away.
- **Units.** 1 Blender unit is 1 mm, as is usual for jewelry add-ons in Blender.
- **Convert to a plain mesh** detaches the parameters; from then on you edit the object by hand.

## Functions

39 generators and 147 presets:

- **Rings:** band (13 profiles, 14 reliefs, gap, sets), signet, solitaire and cocktail with a halo, track and pavé, woven, openwork.
- **Earrings:** stud, hoops, drop with up to 6 tiers, cuff, matching pair.
- **Pendants:** 17 shapes, frame, honeycomb, pavé, stone, hinged locket, tiered, name pendant.
- **Chains and bracelets:** 9 styles; rigid, twisted, open and hinged bangles with or without stones; a stone bracelet on hinges.
- **Clasps:** lobster, spring ring, toggle, hinge, box clasp, thread, spring, rings and bails.
- **Stones:** 22 cuts, 33 gemstones, weight in carats, a map and a stone list.
- **Stone settings:** prongs (7 sections, 4 tip shapes), paired, shared, bezel, pavé, channel, seats.
- **Art forms:** flower, leaf, branch and wreath, organic bodies, profile along a curve.
- **Ornament:** 7 kinds of filigree, bands, knots and weaves, relief from an image, text.
- **Distribution:** 9 layouts for any objects and collections, on rings, bangles and other meshes.
- **Geometry:** 16 modifier-based tools, hollowing, mesh repair.
- **Production:** topology, thickness, stones, casting, cutter access, mass, sprues, a mesh and height maps for CNC, export with a read-back check, passport.
- **Studio:** 5 lighting styles, 5 angles, turntable.

## The finished model

Final does not cut the mesh with Blender's booleans. It builds the surface anew: even cells over the whole piece, exact edges at the holes, a soft transition at prongs, beads and heads. This is why the face around them does not crease or break up.

- **Mesh:** “Draft” 0.10 mm, “Normal” 0.06 mm, “Fine” 0.04 mm. For large pieces the cell grows by itself so that the mesh does not become too heavy.
- **Fillet:** the width of the rounding at the joints, usually 0.12 mm. 0 gives a sharp joint. Small beads and letters get a narrower one automatically.
- **Time:** a ring takes about 5 to 20 seconds, a large bangle up to a minute. Blender does not respond meanwhile; the cursor shows a counter.
- **Moving parts** (links, ear wires, clasps) stay separate: only parts that intersect are joined.
- **Gaps narrower than a mesh cell** inside one joined part are filled. Gaps between separate parts, such as in hinges, are kept.
- To go on editing, press “Return to building” or change any parameter. The parametric parts are never lost.
- If the piece contains a foreign mesh that is not closed, the add-on warns you and assembles the model the older way.

The mesh and fillet settings are under the Preview and Final buttons in the main panel.

## Prongs

“Fit to the stone” in the “Builder” sets the usual sizes. After that you can change:

- **Prongs:** number, diameter, section (round, claw, flat, square, drop, corner, your own curve), thickness to width, overlap on the stone, height above the girdle, allowance for setting, rotation.
- **Prong shape:** tip (dome, low dome, flat cut, sharp claw), size at the tip and at the base, tilt, taper of the head, pinch, rails.
- **Seat in the prong:** none, a 0.1 mm mark or a finished seat for the girdle.

The guidance comes from Stuller's CAD/CAM norms, the method of J. T. Teague (Santa Fe Symposium, 2007) and Diatech's table for shared prongs; sizes for stones over 7 mm continue the same relation. This is workshop practice, not a standard: your setter decides.

## Preparing for ArtCAM

The “CNC and ArtCAM preparation” panel:

1. Choose “Wax for casting” or “Metal directly”. For wax the model is enlarged by shrinkage and allowance; for metal it stays true to size. The mesh is built the same way as the finished model, and the allowance is added before the parts are joined, so the transitions stay clean.
2. “Stone seats”: center marks, full seats or a smooth surface.
3. “Prepare and show” puts the machine mesh on screen and reports on watertightness, thickness and cutter access. “Bring the piece back” returns the model.
4. “Save a set for ArtCAM”: STL, 16-bit TIFF height maps (the ring unrolled outside and inside, or views from the top and the bottom), a sheet with sizes and import steps, and the passport.

Toolpaths and G-code are calculated by ArtCAM or another CAM program. Confirm the shrinkage with a test cast of your own.

## Render

“Studio and render” → style, angle, finish → “Set up studio”. The viewport shows the camera frame, “Frame / model” returns to work, “Render to file” calculates the picture, “Remove studio” restores the previous scene settings. Cycles calculates the play of light in the stone properly; EEVEE is faster but simplifies refraction.

In the finished model sharp edges are marked exactly, so there is no angle to tune. “Sharp edge from” in “Settings” works while you are building. “Faceted” shows the real mesh without smoothing.

## Files

- Presets, alloys, your own elements and the model journal are stored in the add-on's user folder in Blender; “Folder with the model journal” opens it.
- The passport is stored as a text block in the .blend file and next to every export (HTML for printing, JSON for restoring the parameters).
- “Save parameters to a file” writes JSON with a format version. Links to curves and stones are kept only in the .blend file.

## Dependencies

Blender and the numpy that comes with it. No other add-ons, external packages or internet connection.

## About production

The checks find geometric problems and violations of the limits you set. They do not guarantee that a piece will cast or mill. Alloy densities are reference values: confirm them with your supplier. The add-on does not calculate toolpaths.

License: GPL-3.0-or-later.
