# MEGADUCT reference reconstruction viewer

Private local viewer for 23 rebuilt product families plus one connected-system explainer / 43 assemblies, based on the September 2026 brochure photos, supplier CAD and December LINKK presentation. No public deployment has been performed.

## Run

With Node 22+ installed, run `npm install`, then `npm run dev` in this folder. Open `http://127.0.0.1:4180/`. `npm run build` creates the production bundle locally. The build intentionally omits full-resolution review PNG/JPEG files because the website uses their WebP derivatives.

## Features and limits

Source-photo comparison with enlarged view; assembly variants; assembled/exploded view; named part selection; enclosure X-ray; end view; orbit/zoom; copper/aluminium appearance; assembled GLB download. Native Blender sources are in `../blender/products/`.

Dimensions not explicitly established by the photos are estimated. Material selection is visual only. No current-rating selector implies validated engineering geometry. Read `../DESIGN_REBUILD.md` and `../SOURCE_NOTES.md` before using these presentation models.

## Regeneration and checks

From the project root, run Blender in background mode with `--python tools/build_realistic_products.py -- --render`. Optional `--only slug,slug` rebuilds selected assets. This produces native sources, GLBs, renders and the catalogue.

Then run `python tools/fastener_staging.py viewer/public/models/*.glb` (needs numpy, trimesh and rtree). It records the disassembly order the viewer plays when exploding: screws, washers and nuts back straight out of their holes first, anything in their way comes off before them, and the panels separate last. A builder can order that last separation with a `stage` extra (0, 1, …): the joint assemblies take off their covers, then fan the joint stack open, each run bar riding on the joint bar its plated palm is clamped to, so the conductors stay continuous from the run into the joint. Explode distances are set so that no two parts that move differently touch or sit inside one another at full separation, without leaving any part stranded far from its neighbours. `--check` re-verifies every fixing (hole, seat, axis, path, order) without writing; it exits non-zero on any failure.

After that, run `python tools/link_conductors.py viewer/public/models/*.glb viewer/public/cad/site/*.glb` (same packages, plus scipy). It also rewrites only JSON extras, so it is safe to re-run after any rebuild. Each terminal guard takes the delta of the formed side channel it touches (`movesWith`), so the folded end and its channel explode as one piece. A conductor that ends in a fused block (tee junction, compound bend, flange, expansion housing) or meets the other leg of the same bar gets `links`. The viewer then bends that bar smoothly between the anchor and its own exploded position, so every bar stays one connected piece instead of breaking off. Where the factory file stops a bar short of the block it enters (the combination elbow omits up to 34 mm), `extend` stretches the bar end to the block face. Those bars carry a representative note in their description.

The right-hand panel's **What's inside** groups the components (fixings are anything with `hardwareRole` or `illustrativeHardware`); tapping a group isolates it in 3D. The one-line product descriptions are in `ABOUT` in `main.js`. The panel states each model's source in one line (factory 3D files, or reconstructed from brochure photos) and whether its size matches the factory drawing.

After changing renders or reference photos, run `python tools/optimize_web_assets.py` with Pillow available. The viewer uses these small WebP thumbnails and reference derivatives while retaining the originals for review and packaging.

From this folder, `node check-export.mjs` validates all GLBs, finite coordinates, dimensions, component counts and required source files. It does not regenerate geometry. From the project root, `node tools/check_browser.mjs` tests all catalogue variants against the running local server, interactions and download, and saves review screenshots. Its Chrome/runtime paths are configured for this workstation.

The LINKK Busway presentation (slides 10 and 13–20) adds a building distribution animation, 3 m plug-in variants with four or eight outlets, the 500–800 A double-outlet tap-off, a selectable phase transposition diagram, and expandable catalogue specifications. The building layout and newly reconstructed outlet internals are illustrative. The supplier STL does not reveal the internal transposition crossing geometry.

The 13 supplier-backed reference assemblies use the original factory-derived local models by default. Other variants use the checked separable reconstructions. For models with a local supplier STEP/STL export, **LINKK original file** displays the exact fused factory mesh for comparison. The December audit of the older factory-derived split files found existing hole, seating, removal-axis and staging issues; those files remain in the private CAD directory for further reconstruction. The 43 fallback GLBs and 2,262 representative fixings passed the earlier export and fixing audits. Run `python tools/group_factory_assemblies.py` from the project root (numpy, trimesh, scipy and rtree required) to regroup the local supplier meshes into the current reference assemblies. The script checks each assembly envelope against the original aligned factory export. Fused internals and any inferred removal paths require factory confirmation.
