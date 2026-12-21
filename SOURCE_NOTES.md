# MEGADUCT reconstruction source notes

The current models follow the 44 photographs supplied in `/Users/crave/Downloads/Megaduct images/` on 17 September 2026. These supersede the previous generated geometry and feeder assumptions. See `DESIGN_REBUILD.md` for the evidence map, reconstruction plan and dimensional limits.

## Current library

24 catalogue experiences, 43 assemblies: 23 product families plus one connected-system application sequence. Editable sources: `blender/products/`. Matching metre-scale GLBs and catalogue: `viewer/public/models/`. Review renders: `viewer/public/renders/`. Source-photo copies: `viewer/public/references/brochure/`. Original photographs are unchanged.

The connected-system sequence is matched to IMG20260917145253: a vertical plug-in riser, two installed tap-off units, one guided connection demonstration, outlet blocks and support spine. Its moving cyan pulses explain source-to-load distribution direction; they are not a simulation of AC electron motion, protection coordination, load flow or equipment ratings.

Recessed I-section enclosures, folded lips, spread plated terminals, thin epoxy coatings, continuous flatwise/edgewise fittings, tap-off variants, nine joint component types and four-coil spring supports follow the photographs. The brochure specifies double tap-off handles above 300 A. Documentary installation guidance is source material, not an instruction to operate equipment.

The brochure page 10 (IMG20260917144709) shows the L1-1, L1-2 and L1-3 sections below the feeder and plug-in busduct illustrations. The multi-pack models use a common 150 mm-wide housing, a shared intermediate profile between each pair of conductor packs, and a representative 183 mm pack pitch derived from the single-pack CAD. The multi-pack plug-in models show a conceptual outlet on the outermost pack; the exact tap-off routing and rating-specific section heights have not been established by the supplied factory CAD.

## December 2026 LINKK Busway presentation

The supplied `LINKK Busway.pptx` (54 slides) is additional evidence. Slides 10 and 14–15 describe conductor materials, sandwich configurations and Class H insulation. Slide 13 establishes the application topology. Slide 16 lists joint hardware and motion allowances, slide 17 enclosure options, slides 18–19 catalogue component dimensions and transposition mappings, and slide 20 tap-off dimensions and outlet counts. Relevant slide diagrams are retained as lightweight reference images. Catalogue specifications are shown separately from actual model dimensions. The family range of 400–6300 A comes from slide 14 (the sales FAQ elsewhere in the deck cites 630–6300 A).

Added a building distribution variant with transformer, switchboards, cable-fed end feed box, tee, risers, supports, joints, tap-offs and chiller. The paths animate distribution from the power source and the assembly has grouped equipment. Distances and hidden interfaces are representative. Separate 3000 mm plug-in models show four front or eight front/back outlets at the depicted spacing. The 500–800 A tap-off variant follows the catalogue body size and has two illustrative contact sets. These variants do not establish verified electrical contact design. The three phase transposition diagrams from slide 19 depict the documented input/output mapping; supplier exterior geometry is preserved and internal routing remains unspecified.

## Limits

The local factory CAD feeder uses the supplier `Feeder Assembly (3P4W+50%).STEP` from the `RD Assembly` folder. The STEP exports a fused solid; `tools/factory_feeder_parts.py` reconstructs 11 separable groups using measured planar interfaces, preserving the source volume and external geometry. Covers end at ±885 mm and their separating planes are ±75.5 mm from the centre. The four bar and earth-bar separation planes follow measured cross-section gaps. Terminal palms and guards remain grouped at each end. Internal seams and the split between insulation pads and covers are inferred for illustration. The original supplier file and generated factory assets are local-only.

The remaining twelve supplier files are mapped in `tools/factory_library_parts.py`. The ten STEP fittings and assemblies are re-tessellated, aligned to factory reference meshes, and split using measured section boundaries. The Plug-in Feeder and PTU STL connected bodies are kept as component meshes, with localized closure repairs to the plug-in STL and the expansion STEP tessellation seam. Phase identity, insulation boundaries, fastener grouping, and material appearance are illustrative. Tee junctions, compound bend, expansion enclosure halves and bellows retain grouped geometry where the fused export does not establish individually removable internals. The original assembly dimensions are checked before export. Factory-derived local GLBs and the generated verification report reside under `viewer/public/cad/`, excluded from Git and production builds.

These are presentation models, not manufacturing CAD. Unlabelled gauges, radii, fasteners, box dimensions and tolerances are estimated. The representative 150 mm-wide section is not a rating-validated section. Copper/aluminium selection changes appearance only; it does not calculate capacity or conductor size. Five terminal blades do not establish phase order or PE sizing.

Hidden transposition routing, expansion links and breaker internals are omitted where not established by the images. Ordinary bend conductor routes and tap-off contacts are schematic. IP covers show the pictured arrangement, not certified sealing performance. Installation, thermal, short-circuit, support-load and clearance approval requires current manufacturer engineering documentation.

## Retired designs

Previous Blender files, GLBs, generator/viewer code and the old model ZIP are recoverable in `../retired-megaduct-20260917/`. Old factory/mall/animated environment entries are not part of this rebuilt product catalogue. Historical official reference images and research remain reference material, not the current model source of truth.

The December fastener re-audit of the older factory-derived split files found existing hole, seating, removal path, axis and staging failures. The 43 reconstructed GLBs (2,262 checked representative fixings) remain available as fallback presentation models. The local reference assemblies now use the original factory-derived geometry as described below. Supplier CAD assets remain private.

## Edgewise Elbow factory geometry update

The local interactive Edgewise Elbow now loads `viewer/public/cad/site/edgewise-elbow-step.glb`, freshly tessellated and separated from `RD Assembly/Edgewise Elbow Assembly.STEP`. The imported envelope is 370.2 × 183 × 370.2 mm. The nine selectable groups include five conductor assemblies, two folded covers and two formed side channels with their guards. Each conductor retains its curved transitions and plated ends throughout separation. The STEP solid incorporates some fixing geometry into the covers; those details retain their factory positions and move with the covers. Coating and plating boundaries are inferred. The private factory asset remains excluded from the production bundle.

## Factory reference assemblies

All 13 supplier-backed catalogue entries now use local STEP/STL-derived assemblies by default, generated by `tools/group_factory_assemblies.py` from the previously sectioned original factory exports. The tool retains the existing tessellation, groups the curved terminal transitions and plated palms with their corresponding bars, and preserves the inferred split boundaries. All 13 assembled bounding boxes agree with the local supplier reference meshes within 0.5 mm. Factory-fused tee junctions, flange internals, compound bends and expansion components retain grouped regions. The plug-in STL has separate conductor ends and does not establish the hidden outlet span, so the previous illustrative connecting spans are excluded from this factory view. Supplied STL fastener bodies are selectable and use staged illustrative removal. Fused STEP hardware remains part of its factory cover. Other catalogue variants are still the documented representative reconstructions. Raw and derived supplier CAD are local-only and remain excluded from production builds.
