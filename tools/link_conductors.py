"""Keep conductors and terminal guards connected in the exploded view.

Only glTF JSON extras are rewritten; geometry is untouched, so the step is
safe to re-run after any rebuild (run it after fastener_staging.py).

guards      A terminal guard is the folded end of the formed side channel it
            touches. It gets that channel's delta and explodeStep
            (``movesWith``), and fixings hosted on it follow.
links       A conductor whose end face meets a part that moves differently
            (a fused junction/bend block, the flange, or the other leg of the
            same bar) records the contact patch. The viewer bends the bar
            between that anchor and its own exploded position, so the bar stays
            one continuous piece. Two legs of one bar meet halfway.
coats       An epoxy coat takes the bend and stretch of its bar.
extend      Where the factory file stops a bar short of the fused block it
            enters (the hidden span is omitted from the STL), the viewer
            stretches the bar end to the block face. Marked representative.

Usage: python tools/link_conductors.py [--dry-run] file.glb ...
"""

import argparse
import json
import re
import struct
from pathlib import Path

import numpy as np
import trimesh
from scipy.spatial import cKDTree

TOUCH = .0008       # surface gap counted as contact (m)
GUARD_TOUCH = .003  # guards sit a sheet thickness from their channel
MAX_GAP = .04       # longest omitted span that is bridged (m)
NECK = .12          # length of the jog a tee branch bar makes onto its run bar (m)
EXTEND_NOTE = 'Inner end extended to the fused block it enters; the factory file omits this hidden span, so it is representative.'
# Fused supplier blocks a bar may end in; covers, channels and walls are not.
TERMINAL = re.compile(r'transition|plated palm|earth palm|terminal', re.I)
ANCHOR = re.compile(r'junction assembly|bend assembly|expansion enclosure|bellows|mounting flange|drilled lug', re.I)


def read_glb(path):
    data = path.read_bytes()
    n = struct.unpack('<I', data[12:16])[0]
    return json.loads(data[20:20 + n]), data[20 + n:]


def write_glb(path, gltf, rest):
    js = json.dumps(gltf, separators=(',', ':')).encode()
    js += b' ' * (-len(js) % 4)
    body = struct.pack('<I', len(js)) + b'JSON' + js + rest
    path.write_bytes(b'glTF' + struct.pack('<II', 2, 12 + len(body)) + body)


def components(path, gltf):
    scene = trimesh.load(path, force='scene')
    names = {n['name'] for n in gltf['nodes'] if n.get('extras', {}).get('component')}
    meshes = {}
    for node in scene.graph.nodes_geometry:
        matrix, geometry = scene.graph[node]
        mesh = scene.geometry[geometry].copy()
        mesh.apply_transform(matrix)
        owner = node
        while owner not in names and owner is not None:
            owner = scene.graph.transforms.parents.get(owner)
        if owner is not None:
            meshes.setdefault(owner, []).append(mesh)
    return {k: trimesh.util.concatenate(v) for k, v in meshes.items()}


class Surface:
    def __init__(self, mesh, step=.0012):
        n = int(min(150000, max(3000, mesh.area / step ** 2)))
        pts, _ = trimesh.sample.sample_surface(mesh, n, seed=1)
        self.points = np.vstack([pts, mesh.vertices])
        self.tree = cKDTree(self.points)
        self.mesh = mesh


def near(bounds_a, bounds_b, pad):
    return not ((bounds_a[0] > bounds_b[1] + pad).any() or (bounds_b[0] > bounds_a[1] + pad).any())


def contact(a, b, gap=TOUCH):
    d, _ = b.tree.query(a.points, distance_upper_bound=gap)
    return a.points[np.isfinite(d)]


def bar_label(name):
    m = re.search(r'(Conductor \d+|Earth bar|Neutral|Phase [A-Z0-9]+|\bL\d\b|\bPE\b)', name)
    return m.group(1) if m else None


def end_of(mesh, patch):
    """Return (axis, sign) if patch is a whole end face of a bar.

    The patch is flat across the bar's run direction, sits at the bar's
    extreme along it and spans most of the cross-section. The thinnest bar
    dimension is the plate thickness, never the run direction.
    """
    ext = np.ptp(mesh.vertices, axis=0)
    flat = np.ptp(patch, axis=0)
    axis = int(np.argmin(flat))
    if flat[axis] > .003 or axis == int(np.argmin(ext)):
        return None
    cross = [i for i in range(3) if i != axis]
    if any(flat[i] < .5 * ext[i] for i in cross):
        return None
    at = patch[:, axis].mean()
    if abs(at - mesh.bounds[0, axis]) < .002:
        return axis, -1
    if abs(at - mesh.bounds[1, axis]) < .002:
        return axis, 1
    return None


def at_end(mesh, patch, tol=.025):
    """(axis, sign) if a flat contact patch sits at (or within tol of) one end
    of the part, measured across the patch. A plate's thickness is not an end."""
    ext = np.ptp(mesh.vertices, axis=0)
    flat = np.ptp(patch, axis=0)
    order = np.sort(ext)
    axes = [i for i in range(3) if not (order[0] < .25 * order[1] and i == int(np.argmin(ext)))]
    axis = min(axes, key=lambda i: flat[i])
    if flat[axis] > .02:
        return None
    at = patch[:, axis].mean()
    if abs(at - mesh.bounds[0, axis]) < tol:
        return axis, -1
    if abs(at - mesh.bounds[1, axis]) < tol:
        return axis, 1
    return None


def thin(points, count=24):
    if len(points) <= count:
        return points
    # Spread picks over the patch: farthest-point sampling.
    picks = [0]
    dist = np.linalg.norm(points - points[0], axis=1)
    for _ in range(count - 1):
        i = int(dist.argmax())
        picks.append(i)
        dist = np.minimum(dist, np.linalg.norm(points - points[i], axis=1))
    return points[picks]


def rnd(v):
    return [round(float(x), 5) for x in v]


def process(path, dry):
    gltf, rest = read_glb(path)
    nodes = {n['name']: n for n in gltf['nodes'] if n.get('extras', {}).get('component')}
    meshes = components(path, gltf)
    ex = {k: nodes[k]['extras'] for k in meshes}
    delta = {k: np.asarray(ex[k].get('delta', [0, 0, 0]), float) for k in meshes}
    step = {k: int(ex[k].get('explodeStep', 0)) for k in meshes}
    hardware = {k for k in meshes if ex[k].get('hardwareRole') or ex[k].get('illustrativeHardware') or ex[k].get('kind') == 'connection'}
    cache = {}

    def surf(k):
        if k not in cache:
            cache[k] = Surface(meshes[k])
        return cache[k]

    report = {'guards': [], 'links': [], 'extend': []}

    # Guards follow their formed side channel.
    channels = [k for k in meshes if ex[k].get('kind') == 'enclosure' and 'side channel' in k.lower()]
    for g in [k for k in meshes if ex[k].get('kind') == 'enclosure' and re.search(r'guard$', k, re.I)]:
        best = None
        for c in channels:
            if not near(meshes[g].bounds, meshes[c].bounds, GUARD_TOUCH):
                continue
            n = len(contact(surf(g), surf(c), GUARD_TOUCH))
            if n >= 10 and (best is None or n > best[1]):
                best = (c, n)
        if best is None:
            continue
        c = best[0]
        # Copy the channel's delta exactly: a rounded copy would move a few
        # microns differently and count as a separate part in clash checks.
        exact = [float(x) for x in ex[c].get('delta', [0, 0, 0])]
        if [float(x) for x in ex[g].get('delta', [0, 0, 0])] == exact and step[g] == step[c]:
            ex[g]['movesWith'] = c
            continue
        report['guards'].append((g, c, rnd(delta[g]), rnd(delta[c])))
        ex[g].update(delta=exact, explodeStep=step[c], movesWith=c)
        if not step[c]:
            ex[g].pop('explodeStep')
        delta[g], step[g] = delta[c], step[c]
        for k, e in ex.items():
            if e.get('hostPart') == g:
                own = np.asarray(e['delta'], float) - np.asarray(e['hostDelta'], float)
                e.update(hostDelta=exact, delta=[float(x) for x in own + delta[c]], hostStep=step[c])

    # Conductor links.
    conductors = [k for k in meshes if ex[k].get('kind') == 'conductor']
    for k in conductors:
        ex[k].pop('links', None)
        ex[k].pop('extend', None)
    links = {k: [] for k in conductors}

    def link(k, q, target, s, pts, reach=None):
        item = {'with': q, 'd': rnd(target), 's': s, 'p': [rnd(p) for p in thin(pts)]}
        if reach:
            item['r'] = reach
        links[k].append(item)

    for k in conductors:
        touched = set()
        for q in meshes:
            if q == k or q in hardware or not near(meshes[k].bounds, meshes[q].bounds, .002):
                continue
            kind_q = ex[q].get('kind')
            same_bar = kind_q == 'conductor' and bar_label(k) and bar_label(k) == bar_label(q)
            anchor = kind_q != 'conductor' and bool(ANCHOR.search(q))
            if not (anchor or kind_q == 'conductor'):
                continue
            patch = contact(surf(k), surf(q))
            if len(patch) < 10:
                continue
            moves = np.linalg.norm(delta[k] - delta[q]) > 1e-4 or step[k] != step[q]
            if anchor:
                end = end_of(meshes[k], patch)
                if end:
                    touched.add(end)
                    if moves:
                        link(k, q, delta[q], step[q], patch)
                continue
            end = at_end(meshes[k], patch)
            if end is None:
                continue
            # Only the bar's own terminal piece or its other leg claims an end;
            # reconstructed branch bars may cross other phases' run bars.
            if same_bar or TERMINAL.search(q):
                touched.add(end)
            if not (same_bar and moves):
                continue
            if at_end(meshes[q], patch):
                # Two legs of one bar meet at their ends: both bend halfway.
                link(k, q, (delta[k] + delta[q]) / 2, step[k], patch)
            else:
                # This leg ends on a bar that runs through (a tee branch):
                # jog onto that bar over a short neck so the leg stays straight
                # and parallel to its neighbours instead of skewing its whole
                # length across them.
                link(k, q, delta[q], step[q], patch, NECK)
        # Bridge a short gap between a free bar end (opposite its terminal)
        # and the fused block or same-phase bar it runs into. Terminal pieces
        # move with their bar and are never anchored.
        if links[k] or re.search(r'transition|plated palm', k, re.I):
            continue
        mesh = meshes[k]
        for axis, sign in sorted({(a, -g) for a, g in touched} - touched):
            face = mesh.bounds[1 if sign > 0 else 0, axis]
            centre = mesh.bounds.mean(axis=0)
            centre[axis] = face
            cross = [i for i in range(3) if i != axis]
            best = None
            for q in meshes:
                if q == k or q in hardware:
                    continue
                lo, hi = meshes[q].bounds
                if ex[q].get('kind') == 'conductor' and bar_label(k) and bar_label(q) == bar_label(k):
                    # Only a bar this end already overlaps, or one met side-on
                    # (a tee's through run). Two lengths meeting end to end
                    # are bridged by a joint pack instead.
                    inside = lo[axis] - .001 <= face <= hi[axis] + .001
                    if not inside and hi[axis] - lo[axis] > .02:
                        continue
                elif not ANCHOR.search(q):
                    continue
                if np.linalg.norm(delta[q] - delta[k]) < 1e-4:
                    continue
                # Fused blocks are open shells (bars enter through a sleeve
                # or mouth), so measure to the outer boundary.
                if any(centre[i] < lo[i] or centre[i] > hi[i] for i in cross):
                    continue
                if lo[axis] - .001 <= face <= hi[axis] + .001:
                    dist = 0.0
                else:
                    dist = float((lo[axis] if sign > 0 else hi[axis]) - face) * sign
                    if dist < 0:
                        continue
                if dist <= MAX_GAP and (best is None or dist < best[1]):
                    best = (q, dist)
            if best is None:
                continue
            q, dist = best
            # The (stretched) end face becomes the anchor patch.
            pts = mesh.vertices[np.abs(mesh.vertices[:, axis] - face) < .0003].copy()
            pts[:, axis] = face + sign * dist
            # Onto a bar that runs through (a tee branch): a short neck, as above.
            link(k, q, delta[q], step[q], pts, NECK if ex[q].get('kind') == 'conductor' else None)
            if dist > .0005:
                ex[k]['extend'] = {'axis': axis, 'from': round(float(face), 5), 'to': round(float(face + sign * dist), 5)}
                report['extend'].append((k, q, round(dist * 1000, 1)))
                if EXTEND_NOTE not in ex[k].get('description', ''):
                    ex[k]['description'] = (ex[k].get('description', '') + ' ' + EXTEND_NOTE).strip()
            break
    for k, items in links.items():
        if items:
            ex[k]['links'] = items
            report['links'].extend((k, i['with']) for i in items)

    # An epoxy coat is a separate part wrapped round its bar. It takes the
    # bar's bend and stretch, otherwise the core bends out of a straight coat
    # and the two show as overlapping black and grey bars.
    report['coats'] = []
    for c in [k for k in meshes if re.search(r'epoxy coating \d+', k, re.I)]:
        ex[c].pop('links', None)
        ex[c].pop('extend', None)
        bar = re.sub(r'Epoxy coating (\d+)', r'Conductor \1', c)
        if bar not in meshes or np.linalg.norm(delta[bar] - delta[c]) > 1e-6 or step[bar] != step[c]:
            continue
        copied = [key for key in ('links', 'extend') if key in ex[bar]]
        for key in copied:
            ex[c][key] = ex[bar][key]
        if copied:
            report['coats'].append((c, bar))
    if not dry:
        write_glb(path, gltf, rest)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('files', nargs='+', type=Path)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    for path in args.files:
        r = process(path, args.dry_run)
        print(f'== {path.name}: {len(r["guards"])} guards, {len(r["links"])} links, {len(r["extend"])} extended, {len(r["coats"])} coats', flush=True)
        for g, c, old, new in r['guards']:
            print(f'   guard  {g}  ->  moves with {c}  {old} -> {new}')
        for k, q in r['links']:
            print(f'   link   {k}  ->  {q}')
        for k, q, mm in r['extend']:
            print(f'   extend {k}  ->  {q}  {mm} mm')
