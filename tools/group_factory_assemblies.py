"""Prepare local-only interactive models from the already sectioned supplier exports.

The underlying tessellation is kept intact. Group rigid fragments of a single
conductor or formed side channel; fused junctions remain as supplied.
"""
import argparse
import json
from pathlib import Path
import re

import numpy as np
import trimesh
from link_conductors import EXTEND_NOTE, process, read_glb, write_glb

ROOT = Path(__file__).resolve().parents[1]
CAD = ROOT / 'viewer/public/cad'
STL = {'plug-in-feeder', 'transposition'}
BAR = re.compile(r'((?:Conductor \d+|Earth bar \(50%\)))(?: · coated body| · plated palm| transition(?: conductor)?| plated palm)?$')


def prepare(slug, source, destination):
    doc, binary = read_glb(source)
    nodes = doc['nodes']
    # The previous STL plug-in study inserted straight spans through the
    # undocumented outlet. Leave those out of the supplier geometry view.
    omitted = {i for i, n in enumerate(nodes) if n.get('extras', {}).get('component')
               and not n['extras'].get('factoryDerived')}
    for collection in [*doc['scenes'], *nodes]:
        key = 'nodes' if 'nodes' in collection else 'children'
        if key in collection:
            collection[key] = [i for i in collection[key] if i not in omitted]
    for i in omitted:
        nodes[i].pop('extras', None)
    write_glb(destination, doc, binary)
    # Resolve the guard/channel contact using actual measured surfaces.
    # Do not extend source geometry to bridge missing internal spans.
    process(destination, False)
    doc, binary = read_glb(destination)
    nodes = doc['nodes']
    active = {i: n for i, n in enumerate(nodes) if n.get('extras', {}).get('component')}
    by_name = {n['name']: i for i, n in active.items()}
    groups = {}
    for i, node in active.items():
        name, extras = node['name'], node['extras']
        extras.pop('links', None)
        extras.pop('extend', None)
        extras['description'] = extras.get('description', '').replace(EXTEND_NOTE, '').strip()
        extras.pop('explodeStep', None)
        extras.pop('hostDelta', None)
        extras.pop('hostStep', None)
        extras.pop('hostPart', None)
        if extras.get('movesWith') in by_name:
            key = extras['movesWith']
        elif extras['kind'] == 'conductor':
            match = BAR.search(name)
            # Match only a body with the same physical conductor identity and
            # movement. Prefixes distinguish run, branch and entry/exit.
            key = name
            if match:
                candidates = [n for n in active.values()
                              if n['extras']['kind'] == 'conductor'
                              and (n['name'] == match[1] or n['name'].endswith(' · ' + match[1]))
                              and np.allclose(n['extras']['delta'], extras['delta'], atol=1e-6)
                              and (n['name'] in name or name.endswith(n['name'] + ' · coated body'))]
                if candidates:
                    key = max(candidates, key=lambda n: len(n['name']))['name']
                elif name.endswith((' · coated body', ' · plated palm')):
                    key = name.rsplit(' · ', 1)[0]
        else:
            key = name
        groups.setdefault(key, []).append(i)

    containers = [*doc['scenes'], *nodes]
    parents = {}
    for container in containers:
        key = 'nodes' if 'nodes' in container else 'children'
        for i in container.get(key, []):
            parents[i] = (container, key)
    for name, children in groups.items():
        if len(children) < 2:
            continue
        leader = next((i for i in children if nodes[i]['name'] == name), children[0])
        extras = nodes[leader]['extras'].copy()
        if extras['kind'] == 'conductor':
            extras['description'] = 'Factory-derived conductor and plated terminal geometry. Material boundaries inferred.'
            extras['material'] = 'Epoxy-coated conductor with plated contacts' if 'Earth bar' not in name else 'Plated earth bar'
        else:
            extras['description'] = 'Formed factory enclosure and its connected terminal guards.'
        container, array = parents[leader]
        for i in children:
            parent, key = parents[i]
            # The sectioned factory export has one common, untransformed root.
            if parent is not container or key != array:
                raise ValueError(f'Cannot group across transformed parents: {name}')
            parent[key].remove(i)
            nodes[i].pop('extras', None)
        container[array].append(len(nodes))
        nodes.append(dict(name=name+' assembly', children=children, extras=extras))

    # Keep the supplier STL fixing bodies selectable. Their geometry may
    # include hinge or fastener subassemblies, so retain original group
    # motion unless their removal axis is established by the factory mesh.
    for n in nodes:
        ex = n.get('extras', {})
        if not ex.get('component'):
            continue
        if slug == 'edgewise-offset' and (ex['kind'] == 'conductor' or 'side channel' in n['name'].lower()):
            # The Z-shaped offset turns across X as well as Z. Moving
            # diagonally opens the middle transverse leg and both end legs.
            x, y, z = ex['delta']
            ex['delta'] = [float(-y * .70), float(y * .70), z]
        if 'fixing hardware' in n['name'].lower():
            ex['hardwareRole'] = 'Supplier fixing'
            ex['description'] = 'Original supplier STL fixing geometry; removal direction is illustrative.'
            side = 'Upper' if n['name'].startswith('Upper') else 'Lower'
            cover = next((o for o in nodes if o['name'] == side+' folded cover' and o.get('extras', {}).get('component')), None)
            if cover:
                ex['explodeStep'] = 0
                ex['hostStep'] = 1
                ex['hostDelta'] = cover['extras']['delta'].copy()
                ex['hostPart'] = cover['name']
        elif slug in STL:
            ex['explodeStep'] = 1
        if re.search(r'junction assembly|compound bend assembly|expansion enclosure|bellows assembly', n['name'], re.I):
            ex['description'] = 'Factory-fused region retained as supplied; concealed conductor routing is unspecified.'

    write_glb(destination, doc, binary)
    actual = trimesh.load(destination, force='scene')
    reference = trimesh.load(CAD/(slug+'.glb'), force='scene')
    if not np.allclose(actual.bounds, reference.bounds, atol=.0005):
        raise ValueError(f'{slug}: bounding box differs from supplier')
    return dict(components=sum(n.get('extras', {}).get('component', False) for n in nodes),
                meshes=len(actual.geometry), dimensionsMm=(actual.extents*1000).round(2).tolist(),
                source='STL' if slug in STL else 'STEP', inferred=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=CAD/'before-fasteners')
    parser.add_argument('--destination', type=Path, default=CAD/'site')
    args = parser.parse_args()
    args.destination.mkdir(parents=True, exist_ok=True)
    report = {}
    for source in sorted(args.source.glob('*.glb')):
        slug = source.stem
        # Use the original STL hardware bodies already split from the same
        # factory meshes, before any illustrative STEP hardware was added.
        if slug in STL and (CAD/'hardware-separation-review'/source.name).exists():
            source = CAD/'hardware-separation-review'/source.name
        dest = args.destination/(slug+'-factory.glb')
        report[slug] = prepare(slug, source, dest)
        print(slug, report[slug], flush=True)
    (args.destination/'factory-interactive-review.json').write_text(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
