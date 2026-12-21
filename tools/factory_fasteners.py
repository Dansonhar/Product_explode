"""Add representative fixing hardware at measured supplier mounting holes.

The STEP solids omit screws. Match circular cover openings to their backing
channel, or use the visible counterbore. Leave free mounting/connection holes
available. Existing STL hardware is retained and individually selectable.
Input and output directories are local-only factory GLBs.
"""
import argparse
import json
from pathlib import Path

import manifold3d as mf
import networkx as nx
import numpy as np
import trimesh

from compact_factory_packs import component_meshes
from factory_library_parts import Parts, save_parts, solid_from, take


def circular_holes(mesh):
    for facet, boundary in zip(mesh.facets, mesh.facets_boundary):
        if mesh.area_faces[facet].sum() < .00035:
            continue
        normal = mesh.face_normals[facet[0]]
        graph = nx.Graph()
        graph.add_edges_from(boundary)
        for loop in nx.cycle_basis(graph):
            if len(loop) < 8:
                continue
            points = mesh.vertices[loop]
            mean = points.mean(axis=0)
            vector = points - mean
            _, _, basis = np.linalg.svd(vector, full_matrices=False)
            basis = basis[:2]
            xy = vector @ basis.T
            fit = np.linalg.lstsq(np.column_stack((2 * xy, np.ones(len(xy)))), (xy**2).sum(axis=1), rcond=None)[0]
            radius = np.sqrt(max(0, fit[2] + (fit[:2]**2).sum()))
            if not .0015 < radius < .009:
                continue
            if np.max(np.abs(np.linalg.norm(xy - fit[:2], axis=1) - radius)) > .00015:
                continue
            yield mean + fit[:2] @ basis, normal, radius


def same_axis(point, normal, other, other_normal):
    offset = point - other
    return abs(normal @ other_normal) > .995 and np.linalg.norm(offset - normal * (normal @ offset)) < .0004


def cylinder(height, radius, z, segments=24):
    return mf.Manifold.cylinder(height, radius, quality=segments).translate((0, 0, z))


def add_fixing(parts, name, point, normal, radius, delta, backing_face=None, backing_delta=None):
    # Hex head and shaft, plus a separate captive washer. The dimensions are
    # proportional to the measured hole; factory thread specifications unknown.
    shaft = min(radius * .83, .0048)
    head_radius = max(radius * 1.30, shaft * 1.55)
    washer_height = .0009
    head_height = max(.0024, shaft * .83)
    plate_depth = .009 if backing_face is None else max(.004, float(normal @ (point-backing_face))+.005)
    screw = cylinder(plate_depth+washer_height, shaft, -plate_depth) + cylinder(head_height, head_radius, washer_height, 6)
    washer = cylinder(washer_height, head_radius * 1.10, 0) - cylinder(washer_height + .0004, shaft * 1.03, -.0002)
    axis = np.array([1., 0., 0.]) if abs(normal[0]) < .8 else np.array([0., 1., 0.])
    u = np.cross(normal, axis);u /= np.linalg.norm(u)
    v = np.cross(normal, u)
    matrix = np.column_stack((u, v, normal, point)).tolist()
    movement = tuple(delta + normal * .068)
    parts.add(name + ' · hex screw', screw.transform(matrix), 'connection', movement, 'gold')
    parts.items[-1][2].update(factoryDerived=False, illustrativeHardware=True, hardwareRole='Hex screw', material='Passivated metal fixing', description='Representative screw sized to the measured factory fixing hole.')
    parts.add(name + ' · washer', washer.transform(matrix), 'connection', tuple(delta + normal * .030), 'silver')
    parts.items[-1][2].update(factoryDerived=False, illustrativeHardware=True, hardwareRole='Washer', material='Metal washer', description='Representative captive washer at the factory fixing hole.')
    if backing_face is not None:
        z=float(normal @ (backing_face-point))
        rear = cylinder(washer_height, head_radius*1.1, z-washer_height)-cylinder(washer_height+.0004,shaft*1.03,z-washer_height-.0002)
        nut_height=min(.004,shaft*1.25)
        nut=cylinder(nut_height,head_radius,z-washer_height-nut_height,6)-cylinder(nut_height+.0004,shaft*1.03,z-washer_height-nut_height-.0002)
        parts.add(name+' · rear washer',rear.transform(matrix),'connection',tuple(backing_delta-normal*.035),'silver')
        parts.items[-1][2].update(factoryDerived=False,illustrativeHardware=True,hardwareRole='Rear washer',material='Metal washer',description='Representative backing washer seated on the measured channel.')
        parts.add(name+' · hex nut',nut.transform(matrix),'connection',tuple(backing_delta-normal*.068),'gold')
        parts.items[-1][2].update(factoryDerived=False,illustrativeHardware=True,hardwareRole='Hex nut',material='Metal nut',description='Representative nut on the back of the measured through-fixing.')


def decorate(source, destination):
    parts = Parts()
    components = list(component_meshes(source))
    backing = []
    candidates = []
    existing = 0
    for name, mesh, props in components:
        d = props['delta']; delta = np.array([d[0], d[2], -d[1]])
        material = mesh.visual.material.name
        if not mesh.is_watertight:
            trimesh.repair.fill_holes(mesh)
        if 'fixing hardware' in name.lower():
            # Preserve supplier hardware, including small hinge components.
            for i, body in enumerate(mesh.split(only_watertight=False, repair=False)):
                label = f'{name} · {i+1:02d}'
                parts.add_mesh(label, body, props['kind'], delta, material)
                parts.items[-1][2].update(props, material='Supplier fixing hardware', hardwareRole='Supplier fixing')
                existing += 1
            continue
        parts.add_mesh(name, mesh, props['kind'], delta, material)
        parts.items[-1][2].update(props)
        if props['kind'] != 'enclosure' or source.stem in ('plug-in-feeder', 'transposition'):
            continue
        lower = name.lower()
        if 'side channel' in lower:
            backing.extend((q,n,r,delta) for q,n,r in circular_holes(mesh))
            continue
        if any(word in lower for word in ('folded cover', 'junction assembly', 'compound bend assembly', 'expansion enclosure', 'bellows assembly', 'mounting flange')):
            candidates.append((name, delta, list(circular_holes(mesh))))
    count = 0
    placed = []
    for name, delta, holes in candidates:
        for point, normal, radius in holes:
            # Use the exterior face of the actual plate. For a typical folded
            # cover its exploded movement points toward the exterior.
            if 'bellows assembly' in name.lower():
                # The corrugated centre is a fused mechanism with internal
                # grooves at the apparent holes; keep its hardware integral.
                continue
            if 'expansion enclosure' in name.lower() and abs(normal[0]) > .9:
                continue
            if 'mounting flange' in name.lower() and normal[1] < .9:
                continue
            if np.linalg.norm(delta) > .02 and normal @ delta < .02:
                continue
            pairs = [(q, n, r) for q,n,r in holes if same_axis(point,normal,q,n) and normal @ n < -.99 and .0007 < normal @ (point-q) < .009]
            if not pairs:
                continue
            aligned = any(same_axis(point,normal,q,n) and .0005 < normal @ (point-q) < .009 for q,n,r,back_delta in backing)
            counterbore = any(radius-r > .0003 for q,n,r in pairs)
            special = 'expansion enclosure' in name.lower() or 'bellows assembly' in name.lower() or 'mounting flange' in name.lower()
            if not (aligned or counterbore or special):
                continue
            if any(same_axis(point,normal,q,n) and normal @ n > .99 and abs(normal @ (point-q)) < .018 for q,n in placed):
                continue
            # If a fused envelope has multiple stacked opening faces, use
            # the outermost face along this axis.
            if any(same_axis(point,normal,q,n) and normal @ n > .99 and .0005 < normal @ (q-point) < .012 for q,n,r in holes):
                continue
            count += 1
            # A paired backing-channel through hole establishes the rear
            # mounting face; blind or unsupported holes use a screw only.
            rear_faces=[(q,back_delta) for q,n,r,back_delta in backing if same_axis(point,normal,q,n) and normal@n<-.99 and .0018<normal@(point-q)<.0045]
            # Mounting plate through-holes are also equipped with a nut.
            if 'mounting flange' in name.lower() and not rear_faces:
                rear_faces=[(q,delta) for q,n,r in pairs]
            rear=max(rear_faces,key=lambda entry:normal@(point-entry[0])) if rear_faces else (None,None)
            add_fixing(parts, f'{name} · fixing {count:02d}', point, normal, radius, delta,*rear)
            placed.append((point,normal))
    if count == 0 and existing == 0:
        raise ValueError(f'No hardware identified in {source.stem}')
    base = trimesh.util.concatenate([m for _,m,_ in components])
    merged = trimesh.util.concatenate([m for _,m,_,_ in parts.items])
    if np.any(merged.bounds[0]<base.bounds[0]-.01) or np.any(merged.bounds[1]>base.bounds[1]+.01):
        raise ValueError('Fastener exceeds expected housing envelope')
    report = {'representativeFixings': count, 'supplierHardwarePieces': existing, 'bareHousingBoundsMm': (base.bounds*1000).round(3).tolist()}
    return save_parts(source.stem, parts, destination, merged, report)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    results = {p.stem:decorate(p,args.destination) for p in sorted(args.source.glob('*.glb'))}
    (args.destination/'fastener-review.json').write_text(json.dumps(results,indent=2))
