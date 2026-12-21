"""Order the exploded view as a disassembly, and check every fixing.

The viewer (viewer/main.js, place()) moves each component in its own step.
Screws, washers and nuts first back straight out along their own axis while
the parts they hold stay put; a part in a fixing's way comes off before that
fixing (after its own fixings); every remaining part separates in the last
step, each fixing riding along with the panel it belongs to. Assembly plays
the same path backwards, so panels close before fixings return to their holes.

A fixing's panel is the part named before it ('<panel> · Hex screw'), or else
the touching part whose motion differs from the fixing's only along its axis.
Only glTF JSON extras are rewritten (hostDelta, hostPart, hostStep,
explodeStep); meshes are untouched. Run after every model export:

    python tools/fastener_staging.py viewer/public/models/*.glb            # write
    python tools/fastener_staging.py --check viewer/public/models/*.glb    # verify

Checks per fixing (exit status 1 when any fails):
  hole     the shank passes through an opening in its own panel when assembled
  axis     the removal stroke is along the fixing axis
  seat     heads, washers and nuts rest on surfaces, not inside material
  path     nothing solid is entered on the way out, neither parts still in
           place nor parts already moved (at their exploded position)
  stale    the stored extras match what this tool computes
  order    on each side of a joint the outer piece travels at least as far as
           the inner one, so heads never pass through their washers
Needs numpy, trimesh and rtree.
"""
import argparse
import collections
import json
import struct
import sys
from pathlib import Path

import numpy as np
import trimesh

STAGE_TOLERANCE_DEG = 1.0
CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}
EXPLODE_SCALE = 1.4  # viewer/main.js


def role_of(name, extras):
    role = extras.get('hardwareRole')
    if role:
        return role
    if 'fixing hardware' in name.lower():
        return 'Supplier fixing'
    last = name.lower().split('·')[-1]
    if 'washer' in last:
        return 'Washer'
    if 'nut' in last.split():
        return 'Hex nut'
    if any(w in last for w in ('screw', 'bolt', 'fixing')):
        return 'Hex screw'
    return None


def is_shank(role):
    return role != 'Supplier fixing' and any(w in role.lower() for w in ('screw', 'bolt', 'fixing'))


def node_matrix(n):
    if 'matrix' in n:
        return np.array(n['matrix'], float).reshape(4, 4).T
    x, y, z, w = n.get('rotation', [0, 0, 0, 1])
    m = np.eye(4)
    m[:3, :3] = np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
                          [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
                          [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]]) * np.array(n.get('scale', [1, 1, 1]))
    m[:3, 3] = n.get('translation', [0, 0, 0])
    return m


def read_glb(path):
    data = Path(path).read_bytes()
    n = struct.unpack('<I', data[12:16])[0]
    doc = json.loads(data[20:20 + n])
    rest = data[20 + n:]
    blen = struct.unpack('<I', rest[:4])[0]
    return doc, rest, rest[8:8 + blen]


def write_glb(path, doc, rest):
    body = json.dumps(doc, separators=(',', ':'), ensure_ascii=False).encode()
    body += b' ' * (-len(body) % 4)
    head = struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(body) + len(rest)) + struct.pack('<II', len(body), 0x4E4F534A)
    Path(path).write_bytes(head + body + rest)


def to_view(d):   # Blender Z-up extras -> viewer Y-up, as viewer/main.js does
    return np.array([d[0], d[2], -d[1]], float)


def to_extras(v):
    return [round(float(v[0]), 6), round(float(-v[2]), 6), round(float(v[1]), 6)]


def components(doc, binary):
    def accessor(i):
        a = doc['accessors'][i]
        view = doc['bufferViews'][a['bufferView']]
        dt = np.dtype(CT[a['componentType']])
        k = NC[a['type']]
        start = view.get('byteOffset', 0) + a.get('byteOffset', 0)
        stride = view.get('byteStride', 0) or dt.itemsize * k
        raw = np.frombuffer(binary, np.uint8, count=stride * (a['count'] - 1) + dt.itemsize * k, offset=start)
        idx = np.arange(a['count'])[:, None] * stride + np.arange(dt.itemsize * k)[None, :]
        return raw[idx].copy().view(dt).reshape(a['count'], k)

    nodes = doc['nodes']
    meshes = collections.defaultdict(list)

    def walk(i, matrix, comp):
        node = nodes[i]
        matrix = matrix @ node_matrix(node)
        if node.get('extras', {}).get('component'):
            comp = i
        if 'mesh' in node and comp is not None:
            for prim in doc['meshes'][node['mesh']]['primitives']:
                v = accessor(prim['attributes']['POSITION']).astype(float)
                f = accessor(prim['indices']).reshape(-1, 3) if 'indices' in prim else np.arange(len(v)).reshape(-1, 3)
                meshes[comp].append(trimesh.Trimesh(v @ matrix[:3, :3].T + matrix[:3, 3], f, process=False))
        for c in node.get('children', []):
            walk(c, matrix, comp)

    for root in doc['scenes'][doc.get('scene', 0)]['nodes']:
        walk(root, np.eye(4), None)
    out = []
    for i, parts in meshes.items():
        extras = nodes[i]['extras']
        name = nodes[i].get('name', '')
        out.append(dict(node=i, name=name, extras=extras, role=role_of(name, extras),
                        delta=to_view(extras.get('delta', [0, 0, 0])), mesh=trimesh.util.concatenate(parts)))
    return out


def frame(mesh, role):
    """Axis through the fixing (pointing out of the joint for shanks: tip -> head)."""
    v = mesh.vertices
    c = v.mean(0)
    w, vec = np.linalg.eigh(np.cov((v - c).T))
    lone = int(np.argmax([abs(w[i] - w[(i+1) % 3]) + abs(w[i] - w[(i+2) % 3]) for i in range(3)]))
    a = vec[:, lone]
    t = (v - c) @ a
    r = np.linalg.norm((v - c) - np.outer(t, a), axis=1)
    edges = np.linspace(t.min(), t.max(), 13)
    prof = np.array([r[(t >= lo) & (t <= hi)].max() if ((t >= lo) & (t <= hi)).any() else 0 for lo, hi in zip(edges, edges[1:])])
    if is_shank(role) and prof[0] > prof[-1]:
        a, t, prof = -a, -t, prof[::-1]
    shank = prof[prof > 0].min() if is_shank(role) else None
    if shank is not None:   # head: the wide end of a shank fixing
        wide = edges[1:][prof > .8 * prof.max()]
        seat = ((shank + r.max()) / 2, wide.min() - (edges[1] - edges[0]), t.max())
    else:                   # washer / nut / supplier piece: its annulus
        seat = ((r.min() + r.max()) / 2, t.min(), t.max())
    u = np.cross(a, [1, 0, 0])
    if np.linalg.norm(u) < .1:
        u = np.cross(a, [0, 1, 0])
    u /= np.linalg.norm(u)
    return dict(c=c, a=a, u=u, w=np.cross(a, u), lo=t.min(), hi=t.max(), rmax=r.max(), rmin=r.min(), shank=shank, seat=seat)


class Scene:
    def __init__(self, path):
        self.path = path
        self.doc, self.rest, binary = read_glb(path)
        comps = components(self.doc, binary)
        self.fixings = [c for c in comps if c['role']]
        self.solids = [c for c in comps if not c['role']]
        for f in self.fixings:
            f.update(frame(f['mesh'], f['role']))
        if self.solids:
            big = trimesh.util.concatenate([s['mesh'] for s in self.solids])
            self.owner = np.concatenate([[k] * len(s['mesh'].faces) for k, s in enumerate(self.solids)])
            self.normals = big.face_normals
            self.rays = trimesh.ray.ray_triangle.RayMeshIntersector(big)
        else:
            self.rays = None

    def cast(self, origins, dirs):
        origins, dirs = np.atleast_2d(origins), np.atleast_2d(dirs)
        if self.rays is None or not len(origins):
            return []
        loc, ray, tri = self.rays.intersects_location(origins, dirs, multiple_hits=True)
        return [(int(r), float((p - origins[r]) @ dirs[r]), int(self.owner[t]), self.normals[t] @ dirs[r]) for p, r, t in zip(loc, ray, tri)]

    def touching(self, f):
        """Solids met by rays running along the fixing just outside its outline."""
        ring = f['rmax'] * 1.15
        reach = 3 * (f['hi'] - f['lo']) + .01
        o, d = [], []
        for ang in np.linspace(0, 2 * np.pi, 12, endpoint=False):
            p = f['c'] + ring * (np.cos(ang) * f['u'] + np.sin(ang) * f['w'])
            o += [p, p]
            d += [f['a'], -f['a']]
        near = collections.Counter(k for _, dist, k, _ in self.cast(o, d) if dist < reach)
        lo, hi = f['mesh'].bounds - .004, f['mesh'].bounds + .004
        for k, s in enumerate(self.solids):   # overlap fallback for blind fixings
            b = s['mesh'].bounds
            if k not in near and np.all(b[0] <= hi[1]) and np.all(b[1] >= lo[0]):
                near[k] += 0
        return near

    def host(self, f):
        # The fixing's own panel comes first: builders name fixings
        # '<panel> · <role>' (factory: '<panel> · fixing NN · <role>').
        names = {s['name']: k for k, s in enumerate(self.solids)}
        # An explicit 'fixedTo' (builder extras) names the panel directly.
        k = names.get(f['extras'].get('fixedTo'))
        if k is not None:
            rel = f['delta'] - self.solids[k]['delta']
            n = np.linalg.norm(rel)
            if n > 1e-7 and np.degrees(np.arccos(min(1, abs(rel @ f['a']) / n))) <= STAGE_TOLERANCE_DEG:
                return ((False, 0, 0), k, 0.0)
        parts = f['name'].split(' · ')
        for i in range(len(parts) - 1, 0, -1):
            k = names.get(' · '.join(parts[:i]))
            if k is None:
                continue
            rel = f['delta'] - self.solids[k]['delta']
            n = np.linalg.norm(rel)
            if n > 1e-7 and np.degrees(np.arccos(min(1, abs(rel @ f['a']) / n))) <= STAGE_TOLERANCE_DEG:
                return ((False, 0, 0), k, 0.0)
        best = None
        for k, hits in self.touching(f).items():
            rel = f['delta'] - self.solids[k]['delta']
            n = np.linalg.norm(rel)
            if n < 1e-7:
                continue
            ang = np.degrees(np.arccos(min(1, abs(rel @ f['a']) / n)))
            key = (ang > STAGE_TOLERANCE_DEG, -hits, ang)
            if best is None or key < best[0]:
                best = (key, k, ang)
        return best


def stroke(sc, f):
    return (f['delta'] - sc.solids[f['host']]['delta']) * EXPLODE_SCALE


def path_entries(sc, f, shift=0):
    """Solids the piece's outline enters while it backs out (panels in place;
    `shift` offsets the piece to test against parts displaced by -shift)."""
    move = stroke(sc, f)
    length = np.linalg.norm(move)
    v = f['mesh'].vertices + shift
    pick = v[np.linspace(0, len(v) - 1, min(len(v), 160)).astype(int)]
    return [h for r, d, h, cosine in sc.cast(pick, np.repeat((move / length)[None], len(pick), 0)) if 2e-4 < d < length and cosine < -1e-3]


def pinned_parts(sc, f):
    """Parts held by the fixing: its panel plus every plate its shank passes through."""
    pins = {f['host']}
    if f['shank'] is not None:
        o0 = f['c'] + f['a'] * (f['lo'] - .0005)
        ring = [o0 + 1.3 * f['shank'] * (np.cos(q) * f['u'] + np.sin(q) * f['w']) for q in np.linspace(0, 2 * np.pi, 8, endpoint=False)]
        pins |= {h for r, d, h, _ in sc.cast(ring, [f['a']] * 8) if 0 < d < f['hi'] - f['lo']}
    return pins


def annotate(path, write=True):
    """Find each fixing's panel and a removal order, and store them as extras.

    explodeStep (every component): the step in which it moves. Fixings back
    out before the panels they pin; a part in a fixing's way moves before that
    fixing (after its own fixings are out); all remaining parts separate in the
    last step. hostStep/hostDelta (fixings): when and how far the fixing then
    rides along with its panel.
    """
    sc = Scene(Path(path))
    problems, staged = [], 0
    nodes = sc.doc['nodes']
    before = {f['node']: json.dumps(nodes[f['node']]['extras'], sort_keys=True) for f in sc.fixings + sc.solids}
    for f in sc.fixings:
        found = sc.host(f)
        if found is None or found[2] > STAGE_TOLERANCE_DEG:
            if np.linalg.norm(f['delta']) > 1e-7:
                problems.append(dict(part=f['name'], check='axis', issue='no panel found that this fixing leaves along its axis'))
            continue
        f['host'] = found[1]
        staged += 1
    hosted = [f for f in sc.fixings if f.get('host') is not None]
    for f in hosted:
        f['blockers'] = set(path_entries(sc, f)) - {f['host']}
        f['pins'] = pinned_parts(sc, f)
    blocking = set().union(*(f['blockers'] for f in hosted)) if hosted else set()
    fix_step = {id(f): 0 for f in hosted}
    part_step = {k: 0 for k in blocking}
    for _ in range(len(hosted) + len(blocking) + 2):
        changed = False
        for k in blocking:
            step = 1 + max((fix_step[id(f)] for f in hosted if k in f['pins']), default=-1)
            changed |= step != part_step[k]
            part_step[k] = step
        for f in hosted:
            step = 1 + max((part_step[k] for k in f['blockers']), default=-1)
            changed |= step != fix_step[id(f)]
            fix_step[id(f)] = step
        if not changed:
            break
    else:
        problems.append(dict(part=sc.path.name, check='order', issue='removal order has a cycle (a part blocks the fixing that pins it)'))
    final = 1 + max([*fix_step.values(), *part_step.values()], default=-1) if hosted else 0
    sc.steps = {}
    staged_parts = any(s_['extras'].get('stage') for s_ in sc.solids)
    # Builders may order the last separation with a 'stage' extra (0, 1, ...):
    # e.g. covers come off, then run sections slide apart, then a joint stack
    # fans open. Parts that must come off before a fixing keep their step.
    for k, s_ in enumerate(sc.solids):
        sc.steps[('s', k)] = part_step.get(k, final + int(s_['extras'].get('stage', 0)))
    for f in sc.fixings:
        extras = nodes[f['node']]['extras']
        for key in ('hostDelta', 'hostPart', 'hostStep', 'explodeStep'):
            extras.pop(key, None)
        if f.get('host') is None:
            sc.steps[('f', f['node'])] = final
            if hosted or staged_parts:
                extras['explodeStep'] = final
            continue
        k = f['host']
        sc.steps[('f', f['node'])] = fix_step[id(f)]
        extras.update(hostDelta=to_extras(sc.solids[k]['delta']), hostPart=sc.solids[k]['name'], explodeStep=fix_step[id(f)], hostStep=sc.steps[('s', k)])
    for k, s_ in enumerate(sc.solids):
        extras = nodes[s_['node']]['extras']
        extras.pop('explodeStep', None)
        if hosted or staged_parts:
            extras['explodeStep'] = sc.steps[('s', k)]
    stale = [n for n, old in before.items() if json.dumps(nodes[n]['extras'], sort_keys=True) != old]
    if not write and stale:
        problems.append(dict(part=sc.path.name, check='stale', issue=f'{len(stale)} components lack current staging extras; rerun without --check'))
    if write:
        write_glb(path, sc.doc, sc.rest)
    return sc, staged, problems


def check(sc):
    problems = []
    for f in sc.fixings:
        k = f.get('host')
        if k is None:
            continue
        # hole: the shank must run through an opening in its own panel
        if f['shank'] is not None:
            o0 = f['c'] + f['a'] * f['lo']
            probes = [o0] + [o0 + .75 * f['shank'] * (np.cos(q) * f['u'] + np.sin(q) * f['w']) for q in np.linspace(0, 2 * np.pi, 8, endpoint=False)]
            span = (f['hi'] - f['lo']) * .8
            blocked = {sc.solids[h]['name'] for r, d, h, _ in sc.cast(probes, [f['a']] * len(probes)) if 1e-4 < d < span and h == k}
            if blocked:
                problems.append(dict(part=f['name'], check='hole', issue='shank runs through solid metal of its own panel (no hole there)'))
        # seat: washers, nuts and screw heads must sit on surfaces, not inside them
        rho, t0, t1 = f['seat']
        pad = max(.02 * (t1 - t0), 5e-5)
        if t1 - t0 > 2 * pad:
            o0 = f['c'] + f['a'] * (t0 - .002)
            probes = [o0 + rho * (np.cos(q) * f['u'] + np.sin(q) * f['w']) for q in np.linspace(0, 2 * np.pi, 8, endpoint=False)]
            inside = collections.Counter(sc.solids[h]['name'] for r, d, h, _ in sc.cast(probes, [f['a']] * 8) if .002 + pad < d < .002 + (t1 - t0) - pad)
            if inside:
                problems.append(dict(part=f['name'], check='seat', issue='is buried in ' + ', '.join(inside)))
        # path: parts still in place when this piece backs out must not be
        # entered, nor parts that already moved, at their exploded position
        mine = sc.steps[('f', f['node'])]
        hits = [h for h in path_entries(sc, f) if sc.steps[('s', h)] >= mine]
        moved = collections.defaultdict(set)
        for k, s_ in enumerate(sc.solids):
            if sc.steps[('s', k)] < mine:
                moved[tuple(np.round(s_['delta'] * EXPLODE_SCALE, 9))].add(k)
        for shift, group in moved.items():
            hits += [h for h in path_entries(sc, f, -np.array(shift)) if h in group]
        if hits:
            names = collections.Counter(sc.solids[h]['name'] for h in hits)
            problems.append(dict(part=f['name'], check='path', issue='runs into ' + ', '.join(n for n, _ in names.most_common(2)) + ' while backing out'))
    # order: within one joint axis, outer pieces travel at least as far as inner ones
    groups = []
    for f in sc.fixings:
        if f.get('host') is None:
            continue
        for g in groups:
            o = f['c'] - g[0]['c']
            a = g[0]['a']
            pf, pg = f['mesh'].vertices @ a, g[0]['mesh'].vertices @ a
            gap = max(pf.min() - pg.max(), pg.min() - pf.max())
            if abs(f['a'] @ a) > .99 and np.linalg.norm(o - a * (o @ a)) < .3 * max(f['rmax'], g[0]['rmax']) and gap < .01:
                g.append(f)
                break
        else:
            groups.append([f])
    for g in groups:
        a = g[0]['a']
        for sign in (1, -1):
            side = []
            for f in g:
                s = (f['delta'] - sc.solids[f['host']]['delta']) @ (sign * a)
                if s > 1e-7:
                    side.append(((f['mesh'].vertices @ (sign * a)).max(), s, f))
            side.sort(key=lambda x: x[0])
            for (p1, s1, f1), (p2, s2, f2) in zip(side, side[1:]):
                # a piece narrower than the other's bore (a sleeve through a
                # disc) may pass through it
                if p2 - p1 > 1e-5 and s1 > s2 + 1e-7 and f1['rmax'] >= f2['rmin'] * .999:
                    problems.append(dict(part=f2['name'], check='order', issue=f'is overtaken by {f1["name"]} while backing out'))
    return problems


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('glb', nargs='+', type=Path)
    ap.add_argument('--check', action='store_true', help='verify only; do not rewrite files')
    ap.add_argument('--json', type=Path, help='write the full report here')
    args = ap.parse_args()
    report, bad = [], 0
    for path in args.glb:
        sc, staged, problems = annotate(path, write=not args.check)
        problems += check(sc)
        bad += len(problems)
        kinds = collections.Counter(p['check'] for p in problems)
        print(f'{str(path):60s} {len(sc.fixings):4d} fixings  {staged:4d} staged  ' + (' '.join(f'{k}:{n}' for k, n in sorted(kinds.items())) or 'ok'))
        report.append(dict(file=str(path), fixings=len(sc.fixings), staged=staged, problems=problems))
    if args.json:
        args.json.write_text(json.dumps(report, indent=1))
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
