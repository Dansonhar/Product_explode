# MEGADUCT reconstruction source notes

The current models follow the 44 photographs supplied in `/Users/crave/Downloads/Megaduct images/` on 17 September 2026. These supersede the previous generated geometry and feeder assumptions. See `DESIGN_REBUILD.md` for the evidence map, reconstruction plan and dimensional limits.

## Current library

24 catalogue experiences, 37 assemblies: 23 product families plus one connected-system application sequence. Editable sources: `blender/products/`. Matching metre-scale GLBs and catalogue: `viewer/public/models/`. Review renders: `viewer/public/renders/`. Source-photo copies: `viewer/public/references/brochure/`. Original photographs are unchanged.

The connected-system sequence is matched to IMG20260917145253: a vertical plug-in riser, two installed tap-off units, one guided connection demonstration, outlet blocks and support spine. Its moving cyan pulses explain source-to-load distribution direction; they are not a simulation of AC electron motion, protection coordination, load flow or equipment ratings.

Recessed I-section enclosures, folded lips, spread plated terminals, thin epoxy coatings, continuous flatwise/edgewise fittings, tap-off variants, nine joint component types and four-coil spring supports follow the photographs. The brochure specifies double tap-off handles above 300 A. Documentary installation guidance is source material, not an instruction to operate equipment.

## Limits

The local factory CAD feeder uses the supplier `Feeder Assembly (3P4W+50%).STEP` from the `RD Assembly` folder. The STEP exports a fused solid; `tools/factory_feeder_parts.py` reconstructs 11 separable groups using measured planar interfaces, preserving the source volume and external geometry. Covers end at ±885 mm and their separating planes are ±75.5 mm from the centre. The four bar and earth-bar separation planes follow measured cross-section gaps. Terminal palms and guards remain grouped at each end. Internal seams and the split between insulation pads and covers are inferred for illustration. The original supplier file and generated factory assets are local-only.

The remaining twelve supplier files are mapped in `tools/factory_library_parts.py`. The ten STEP fittings and assemblies are re-tessellated, aligned to factory reference meshes, and split using measured section boundaries. The Plug-in Feeder and PTU STL connected bodies are kept as component meshes, with localized closure repairs to the plug-in STL and the expansion STEP tessellation seam. Phase identity, insulation boundaries, fastener grouping, and material appearance are illustrative. Tee junctions, compound bend, expansion enclosure halves and bellows retain grouped geometry where the fused export does not establish individually removable internals. The original assembly dimensions are checked before export. Factory-derived local GLBs and the generated verification report reside under `viewer/public/cad/`, excluded from Git and production builds.

These are presentation models, not manufacturing CAD. Unlabelled gauges, radii, fasteners, box dimensions and tolerances are estimated. The representative 150 mm-wide section is not a rating-validated section. Copper/aluminium selection changes appearance only; it does not calculate capacity or conductor size. Five terminal blades do not establish phase order or PE sizing.

Hidden transposition routing, expansion links and breaker internals are omitted where not established by the images. Ordinary bend conductor routes and tap-off contacts are schematic. IP covers show the pictured arrangement, not certified sealing performance. Installation, thermal, short-circuit, support-load and clearance approval requires current manufacturer engineering documentation.

## Retired designs

Previous Blender files, GLBs, generator/viewer code and the old model ZIP are recoverable in `../retired-megaduct-20260917/`. Old factory/mall/animated environment entries are not part of this rebuilt product catalogue. Historical official reference images and research remain reference material, not the current model source of truth.
