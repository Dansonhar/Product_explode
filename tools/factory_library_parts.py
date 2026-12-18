"""Create separable, local-only presentation models from the LINKK CAD library.

STEP exports fuse parts together. For those models the section boundaries are
inferred from the measured factory mesh; the exterior is retained. STL exports
retain their connected mesh bodies and are grouped by the physical component.
All coordinates are metres in the viewer's aligned XYZ coordinate system.
"""

import argparse
import itertools
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import cascadio
import manifold3d as mf
import networkx as nx
import numpy as np
import trimesh
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[1]
CAD = ROOT / 'viewer/public/cad'
FILES = {
    'combination-elbow': 'Combination Assembly.STEP',
    'edgewise-elbow': 'Edgewise Elbow Assembly.STEP',
    'edgewise-offset': 'Edgewise Offset Assembly.STEP',
    'edgewise-tee': 'EWT Assembly.STEP',
    'expansion': 'Expansion Box Assembly.STEP',
    'flange-end': 'FE Assembly.STEP',
    'flatwise-elbow': 'FW Assembly.STEP',
    'flatwise-offset': 'FWO Assembly.STEP',
    'flatwise-tee': 'FWT Assembly.STEP',
    'reducer': 'RD Assembly.STEP',
    'plug-in-feeder': 'Plug-in Feeder.STL',
    'transposition': 'PTU .STL',
}


def read_source(source, reference):
    """Re-tessellate the delivered file, orienting it against existing aligned CAD."""
    with TemporaryDirectory() as folder:
        if source.suffix.lower() == '.step':
            path = Path(folder) / 'source.glb'
            cascadio.step_to_glb(str(source), str(path), tol_linear=0.1, tol_angular=0.3)
            mesh = trimesh.load(path, force='mesh')
        else:
            mesh = trimesh.load(source, force='mesh')
    if mesh.extents.max() > 50:
        mesh.apply_scale(0.001)
    ref = trimesh.load(reference, force='mesh')
    points = mesh.vertices - mesh.bounds.mean(axis=0)
    tree = cKDTree(ref.vertices)
    best = None
    for permutation in itertools.permutations(range(3)):
        for signs in itertools.product((-1, 1), repeat=3):
            rotation = np.eye(3)[list(permutation)] * np.array(signs)[:, None]
            if np.linalg.det(rotation) < 0.5:
                continue
            vertices = points @ rotation.T + ref.bounds.mean(axis=0)
            if not np.allclose(np.ptp(vertices, axis=0), ref.extents, atol=0.001):
                continue
            distance = tree.query(vertices[::max(1, len(vertices)//25000)])[0].mean()
            if best is None or distance < best[0]:
                best = (distance, vertices)
    if best is None or best[0] > 0.0005:
        raise ValueError(f'Cannot align source {source.name} with the factory reference')
    mesh.vertices = best[1]
    mesh.merge_vertices(digits_vertex=8, merge_tex=True, merge_norm=True)
    mesh.update_faces(mesh.unique_faces() & mesh.nondegenerate_faces())
    mesh.remove_unreferenced_vertices()
    print(f'  Source alignment {best[0]*1000:.5f} mm', flush=True)
    return mesh


def close_expansion_seam(mesh):
    # The supplier BREP tessellation leaves two tiny planar gaps in a bore.
    # Close only those boundary loops, keeping the remaining triangles intact.
    edges = mesh.edges_unique[np.bincount(mesh.edges_unique_inverse) == 1]
    graph = nx.Graph()
    graph.add_edges_from(edges)
    boundary = {tuple(edge) for edge in edges}
    directed = {tuple(edge) for edge in mesh.edges if tuple(sorted(edge)) in boundary}
    faces = []
    for loop in nx.cycle_basis(graph):
        points = mesh.vertices[loop]
        if not np.allclose(points[:, 0], 0.3167, atol=0.00005) or np.ptp(points, axis=0).max() > 0.01:
            raise ValueError('Unexpected expansion mesh opening')
        if (loop[0], loop[1]) in directed:
            loop.reverse()
        faces.extend([[loop[0], loop[i], loop[i+1]] for i in range(1, len(loop)-1)])
    mesh.faces = np.vstack([mesh.faces, faces])
    print(f'  Closed {len(faces)} faces at supplier tessellation seam')


def solid_from(mesh):
    result = mf.Manifold(mf.Mesh(mesh.vertices.astype(np.float32), mesh.faces.astype(np.uint32)))
    if result.status() != mf.Error.NoError:
        raise ValueError(str(result.status()))
    return result


def mesh_from(solid):
    data = solid.to_mesh()
    return trimesh.Trimesh(data.vert_properties[:, :3], data.tri_verts, process=False)


def plane(axis, sign=1):
    return tuple(np.eye(3)[axis] * sign)


def take(solid, axis, value, sign=1):
    return solid.split_by_plane(plane(axis, sign), value * sign)


def box(lo, hi):
    lo, hi = np.asarray(lo), np.asarray(hi)
    return mf.Manifold.cube(tuple(hi-lo)).translate(tuple(lo))


def polygon_prism(points, axes):
    points = np.asarray(points)
    area = np.sum(points[:,0]*np.roll(points[:,1],-1)-points[:,1]*np.roll(points[:,0],-1))
    if area < 0:
        points = points[::-1]
    cross = mf.CrossSection([points]).extrude(4).translate((0,0,-2))
    a, b = np.eye(3)[list(axes)]
    matrix = np.column_stack((a,b,np.cross(a,b),np.zeros(3)))
    return cross.transform(matrix.tolist())


def strip(path, lo, hi, axes):
    """Mitered constant-width strip, using actual leg directions."""
    path = np.array(path, dtype=float)
    directions = np.diff(path, axis=0)
    directions /= np.linalg.norm(directions, axis=1)[:,None]
    normals = np.column_stack((-directions[:,1],directions[:,0]))
    frames = [normals[0]]
    for a,b in zip(normals,normals[1:]):
        frames.append((a+b)/(1+np.dot(a,b)))
    frames.append(normals[-1])
    frames = np.array(frames)
    return polygon_prism(np.vstack((path+lo*frames, (path+hi*frames)[::-1])), axes)


class Parts:
    def __init__(self):
        self.items = []

    def add(self, name, solid, kind, delta, material=None):
        if solid.is_empty():
            return
        self.add_mesh(name, mesh_from(solid), kind, delta, material)

    def add_mesh(self, name, mesh, kind, delta, material=None):
        if len(mesh.faces) == 0:
            return
        # Viewer metadata stores Blender axes, whereas these meshes use GLTF axes.
        dx, dy, dz = delta
        material = material or {'enclosure':'steel','conductor':'core','insulation':'epoxy','connection':'silver','protection':'blue','support':'steel'}[kind]
        self.items.append((name, mesh, dict(component=True, kind=kind,
            delta=[dx,-dz,dy], material={'steel':'Formed metal housing','core':'Copper / aluminium conductor','silver':'Plated terminal group','epoxy':'Insulation / side sheet','blue':'Outlet protection','gold':'Metal fixing'}[material],
            description='Factory-derived geometry; component boundaries inferred where the supplier mesh is fused.', factoryDerived=True), material))

    def offset_group(self, prefix, delta):
        dx,dy,dz=delta
        for name,_,extras,_ in self.items:
            if name.startswith(prefix):
                extras['delta']=(np.array(extras['delta'])+np.array([dx,-dz,dy])).tolist()


def terminal(parts, solid, axis, value, sign, label):
    end, rest = take(solid, axis, value, sign)
    parts.add(label, end, 'connection', tuple(np.eye(3)[axis]*sign*.095))
    return rest


def slabs(parts, solid, axis, cuts, prefix='', sign=1):
    labels = ['Side insulation 1','Earth bar (50%)','Conductor 1','Conductor 2','Conductor 3','Conductor 4','Side insulation 2']
    if sign < 0:
        labels = list(reversed(labels))
    for i, name in enumerate(labels):
        if i < len(cuts):
            remainder, piece = take(solid, axis, cuts[i])
            solid = remainder
        else:
            piece = solid
        kind = 'insulation' if name.startswith('Side') else 'conductor'
        offset = (i-3)*.026 if kind=='conductor' else (-.115 if i==0 else .115)
        parts.add(prefix+name, piece, kind, tuple(np.eye(3)[axis]*offset))


def horizontal(parts, solid, path, boundaries, underside, prefix='', sign=1):
    upper, remaining = take(solid, 1, underside[1], 1)
    lower, remaining = take(remaining, 1, underside[0], -1)
    parts.add(prefix+'Upper folded cover', upper, 'enclosure', (0,.085,0))
    parts.add(prefix+'Lower folded cover', lower, 'enclosure', (0,-.085,0))
    # Separate each transverse band along the route. The last band retains
    # the remaining edge lip, never any piece of the top or bottom cover.
    bounds = [-.076,*boundaries,.076]
    names = ['Side insulation 1','Earth bar (50%)','Conductor 1','Conductor 2','Conductor 3','Conductor 4','Side insulation 2']
    if sign < 0:
        names.reverse()
    for i,name in enumerate(names):
        if i == 6:
            piece = remaining
        else:
            piece = remaining ^ strip(path,bounds[i],bounds[i+1],(0,2))
            remaining = remaining - piece
        kind = 'insulation' if i in (0,6) else 'conductor'
        # Explode along the bisector of the two terminal section normals.
        route = np.array(path); first=route[1]-route[0]; last=route[-1]-route[-2]
        first/=np.linalg.norm(first); last/=np.linalg.norm(last)
        normal=np.array([-first[1]-last[1],first[0]+last[0]])
        if np.linalg.norm(normal)<.01: normal=np.array([-first[1],first[0]])
        normal/=np.linalg.norm(normal)
        distance=(i-3)*.026 if kind=='conductor' else (-.115 if i==0 else .115)
        parts.add(prefix+name,piece,kind,(normal[0]*distance,0,normal[1]*distance))


def vertical(parts, solid, path, boundaries, prefix='', sign=1, half=.0755):
    inner = solid ^ strip(path,-half,half,(0,1))
    shell = solid-inner
    upper = shell ^ strip(path,half,.12,(0,1))
    lower = shell-upper
    parts.add(prefix+'Upper folded cover',upper,'enclosure',(-.058,.058,0))
    parts.add(prefix+'Lower folded cover',lower,'enclosure',(.058,-.058,0))
    slabs(parts,inner,2,boundaries,prefix,sign)


def straight_bands(parts,solid,axis,lower,upper,band_axis,cuts,prefix='',sign=1):
    top,inner=take(solid,axis,upper,1)
    bottom,inner=take(inner,axis,lower,-1)
    parts.add(prefix+'Upper folded cover',top,'enclosure',tuple(np.eye(3)[axis]*.085))
    parts.add(prefix+'Lower folded cover',bottom,'enclosure',tuple(-np.eye(3)[axis]*.085))
    slabs(parts,inner,band_axis,cuts,prefix,sign)


def step_parts(slug, mesh):
    if slug == 'expansion' and not mesh.is_watertight:
        close_expansion_seam(mesh)
    factory = solid_from(mesh)
    p = Parts()
    s = factory
    if slug == 'edgewise-elbow':
        s=terminal(p,s,0,-.1949,-1,'Terminal stack A')
        s=terminal(p,s,2,-.1949,-1,'Terminal stack B')
        horizontal(p,s,[(-.25,.0001),(.0001,.0001),(.0001,-.25)],[-.01825,-.0151,-.0075,.0001,.0077,.01535],(-.0755,.0755))
    elif slug == 'edgewise-offset':
        s=terminal(p,s,0,-.196,-1,'Terminal stack A')
        s=terminal(p,s,0,.196,1,'Terminal stack B')
        horizontal(p,s,[(-.25,-.00032),(0,-.00032),(0,-.30968),(.25,-.30968)],[-.0159,-.0081,-.0003,.0075,.0153,.0187],(-.0757,.0757),sign=-1)
    elif slug == 'flatwise-elbow':
        s=terminal(p,s,0,-.2749,-1,'Terminal stack A')
        s=terminal(p,s,1,.2749,1,'Terminal stack B')
        vertical(p,s,[(-.32,-.0001),(.0001,-.0001),(.0001,.32)],[-.0183,-.0153,-.0077,-.0001,.0075,.015],half=.0755)
    elif slug == 'flatwise-offset':
        s=terminal(p,s,0,-.275,-1,'Terminal stack A')
        s=terminal(p,s,0,.275,1,'Terminal stack B')
        vertical(p,s,[(-.32,0),(0,0),(0,.3),(.32,.3)],[-.0153,-.0074,.0002,.0078,.0154,.0183],sign=-1,half=.0755)
    elif slug in ('edgewise-tee','flatwise-tee'):
        flat=slug=='flatwise-tee'
        end=.275 if flat else .27947
        s=terminal(p,s,0,-end,-1,'Terminal stack A')
        s=terminal(p,s,0,end,1,'Terminal stack B')
        s=terminal(p,s,1 if flat else 2,.275 if flat else -.48205,1 if flat else -1,'Branch terminal stack')
        # The fused intersection is retained as a junction assembly, so no
        # fictitious branch conductor routing or sliced halo is introduced.
        width=.078 if flat else .13
        left,s=take(s,0,-width,-1);right,s=take(s,0,width)
        branch,s=take(s,1 if flat else 2,.078 if flat else -.349,1 if flat else -1)
        cuts=[-.0183,-.01515,-.00765,-.00015,.00735,.0151]
        if not flat: cuts=[-.016,-.013,-.0054,.0022,.0098,.0174]
        for name,body in [('Left run · ',left),('Right run · ',right)]:
            straight_bands(p,body,1,-.0757 if flat else -.0768,.0757 if flat else .0748,2,cuts,name)
        straight_bands(p,branch,0 if flat else 1,-.0755 if flat else -.0768,.0755 if flat else .0748,2 if flat else 0,cuts,'Branch · ')
        p.add('Junction assembly',s,'enclosure',(0,-.115,0) if flat else (0,.17,0))
        p.offset_group('Left run · ',(-.085,0,0))
        p.offset_group('Right run · ',(.085,0,0))
        p.offset_group('Branch · ',(0,.085,0) if flat else (0,0,-.065))
        # Keep terminal stacks outside the exploded branch/run ends.
        p.offset_group('Terminal stack A',(-.09,0,0))
        p.offset_group('Terminal stack B',(.09,0,0))
        p.offset_group('Branch terminal stack',(0,.12,0) if flat else (0,0,-.09))
    elif slug == 'combination-elbow':
        s=terminal(p,s,0,-.1949,-1,'Compound entry')
        s=terminal(p,s,1,.27515,1,'Compound upper exit')
        # The compound turning region has no documented continuous internal
        # bar routing. Keep its supplied shape as a distinct assembly. Split
        # only the two straight terminal-side runs where the pack is present.
        entry,s=take(s,0,-.078,-1)
        exit_run,s=take(s,1,.185,1)
        straight_bands(p,entry,1,-.07585,.07515,2,[-.0155,-.0077,-.0001,.0075,.0151,.01815],'Entry · ',sign=-1)
        straight_bands(p,exit_run,2,.22475,.37575,0,[-.0183,-.0151,-.0075,.0001,.0077,.0153],'Exit · ')
        p.add('Compound bend assembly',s,'enclosure',(.075,0,.075))
        p.offset_group('Entry · ',(-.045,0,0))
        p.offset_group('Exit · ',(0,.045,0))
        p.offset_group('Compound entry',(-.055,0,0))
        p.offset_group('Compound upper exit',(0,.055,0))
    elif slug == 'flange-end':
        s=terminal(p,s,1,.17471,1,'Upper terminal stack')
        lugs,s=take(s,1,-.00449,-1)
        p.add('Spread drilled lug assembly',lugs,'connection',(0,-.13,0))
        # Mounting tray has turned edges. Include all wings outside the
        # neck envelope so the tray remains a recognizable component.
        neck=s ^ box((-.0915,-.005,-.075),(.0915,.2,.075))
        tray=s-neck
        plate,neck=take(neck,1,.00121,-1)
        p.add('Equipment mounting flange',tray+plate,'enclosure',(0,-.055,0))
        straight_bands(p,neck,0,-.0755,.0755,2,[-.0183,-.0151,-.0075,.0001,.0077,.0153],'Neck · ')
    elif slug == 'reducer':
        s=terminal(p,s,0,-.28501,-1,'Full-height terminal stack')
        s=terminal(p,s,0,.285,1,'Reduced-height terminal stack')
        lower,s=take(s,1,-.0755,-1)
        top_mask=polygon_prism([(-.4,.0755),(-.035,.0755),(.005,.0355),(.4,.0355),(.4,.2),(-.4,.2)],(0,1))
        upper=s^top_mask;inner=s-upper
        p.add('Lower folded cover',lower,'enclosure',(0,-.08,0))
        p.add('Stepped upper folded cover',upper,'enclosure',(0,.08,0))
        slabs(p,inner,2,[-.0153,-.0074,.0002,.0078,.0154,.0183],sign=-1)
    elif slug == 'expansion':
        s=terminal(p,s,0,-.4983,-1,'Terminal stack A')
        s=terminal(p,s,0,.4983,1,'Terminal stack B')
        left,s=take(s,0,-.3167,-1);right,s=take(s,0,.3167,1)
        cuts=[-.0178,-.0146,-.0062,.0012,.0086,.0168]
        for name,body in [('Left · ',left),('Right · ',right)]:
            straight_bands(p,body,1,-.0762,.0763,2,cuts,name)
        # The bellows and two enclosure halves are distinguishable in the
        # factory external mesh; retain concealed central assembly as supplied.
        a,s=take(s,0,-.0975,-1);b,s=take(s,0,.0975,1)
        p.add('Left expansion enclosure',a,'enclosure',(-.12,0,0))
        p.add('Right expansion enclosure',b,'enclosure',(.12,0,0))
        p.add('Expansion bellows assembly',s,'enclosure',(0,.13,0))
        p.offset_group('Left · ',(-.28,0,0))
        p.offset_group('Right · ',(.28,0,0))
        p.offset_group('Terminal stack A',(-.32,0,0))
        p.offset_group('Terminal stack B',(.32,0,0))
    else:
        raise ValueError(slug)
    volume=sum(mesh.volume for _,mesh,_,_ in p.items)
    error=abs(volume-factory.volume())/factory.volume()
    if error>.0005:
        raise ValueError(f'Volume error {error:.4%}')
    return p, {'sourceVolumeCm3':factory.volume()*1e6,'volumeErrorPercent':error*100,'method':'measured solid section cuts'}


def stl_parts(slug, mesh):
    p=Parts()
    bodies=mesh.split(only_watertight=False, repair=False)
    groups={}
    def add(name,body,kind,delta,material):
        if name not in groups: groups[name]=([],kind,delta,material)
        groups[name][0].append(body)
    # Keep the original disconnected surfaces, even when STL triangulation
    # leaves a seam open. Assign conductors by their terminal-end lateral rank.
    conductor_bodies=[]
    for body in bodies:
        x,y,z=body.bounds.mean(axis=0);lx,ly,lz=body.extents
        if max(body.extents)<.04:
            side='Upper' if y>=0 else 'Lower'
            lift=.26 if slug=='transposition' else .145
            add(side+' fixing hardware',body,'connection',(0,lift if y>=0 else -.145,0),'gold')
        elif lx>.8 and ly<.085:
            side='Upper' if y>0 else 'Lower'
            lift=.19 if slug=='transposition' else .09
            add(side+' folded cover',body,'enclosure',(0,lift if y>0 else -.09,0),'steel')
        elif lx>.8 and ly>.12:
            side='Near' if z>0 else 'Far'
            add(side+' formed enclosure wall',body,'enclosure',(0,0,.15 if z>0 else -.15),'steel')
        elif slug=='plug-in-feeder' and abs(x)<.13:
            name='Plug-in outlet block' if ly>.005 and lx>.13 else 'Outlet shutter and hinge'
            add(name,body,'protection',(0,.18 if name.endswith('block') else .24,0),'blue' if name.endswith('block') else 'steel')
        else:
            conductor_bodies.append(body)
    for side, direction in [('Left',-1),('Right',1)]:
        candidates=[body for body in conductor_bodies if body.bounds.mean(axis=0)[0]*direction>0]
        def lane(body):
            extreme=body.bounds[1 if direction>0 else 0,0]
            end=body.vertices[np.abs(body.vertices[:,0]-extreme)<.002]
            return float(np.median(end[:,2]))
        cores=[b for b in candidates if abs(b.bounds[1 if direction>0 else 0,0]) > (.50 if slug=='transposition' else .55) and b.extents[1]>.10]
        cores.sort(key=lane)
        earth=min(cores,key=lambda b:abs(b.volume)) if cores else None
        core_info=[]
        for i,body in enumerate(cores):
            name=f'{side} · '+('Earth bar (50%)' if body is earth else f'Conductor {i+1}')
            # A pair of duplicated, touching planar triangles in the plug-in
            # STL leaves four conductor bodies with one open quadrilateral.
            # Repair the original coplanar face before separating the bars.
            if slug=='plug-in-feeder' and not body.is_watertight:
                trimesh.repair.fill_holes(body)
            add(name,body,'conductor',(direction*.06,0,(i-(len(cores)-1)/2)*.048),'core')
            core_info.append((name,body))
        for body in candidates:
            if any(body is core for core in cores):continue
            if slug=='plug-in-feeder' and len(body.faces)<=2 and body.extents[2]<1e-7:
                # Already reconstructed by the four planar closure repairs.
                continue
            # Each end has separate conductor and coating meshes. Determine
            # bar order from the straight terminal face rather than a bent
            # body's centroid. Large exact meshes remain intact.
            index=min(range(len(cores)),key=lambda i:abs(lane(cores[i])-lane(body))) if cores else 0
            coating=slug=='transposition' and body.extents[1]>.10
            kind='insulation' if coating else 'conductor'
            name=f'{side} · '+(f'Insulation {index+1}' if coating else f'Conductor {index+1}')
            if not coating and core_info:
                name=core_info[index][0]
            add(name,body,kind,(direction*.06,.11 if coating else 0,(index-(len(cores)-1)/2)*.048),'epoxy' if coating else 'core')
    for name,(meshes,kind,delta,material) in groups.items():
        combined=trimesh.util.concatenate(meshes)
        combined.merge_vertices(digits_vertex=8,merge_tex=True,merge_norm=True)
        if slug=='plug-in-feeder' and name=='Outlet shutter and hinge':
            trimesh.repair.fill_holes(combined)
        p.add_mesh(name,combined,kind,delta,material)
    return p, {'method':'original STL connected meshes', 'sourceBodies':len(bodies),'sourceFaces':len(mesh.faces)}


def save_parts(slug,parts,destination,source_mesh,report):
    scene=trimesh.Scene()
    palette={'steel':([.55,.59,.65,1],.65),'core':([.55,.235,.10,1],.75),
        'silver':([.72,.76,.80,1],.8),'epoxy':([.18,.20,.23,1],.05),
        'blue':([.025,.10,.39,1],.1),'gold':([.55,.40,.11,1],.75)}
    metadata={}
    open_parts=[]
    for name,mesh,extras,material in parts.items:
        if not mesh.is_watertight:
            open_parts.append(name)
        color,metal=palette[material]
        mesh.visual=trimesh.visual.TextureVisuals(material=trimesh.visual.material.PBRMaterial(name=material,baseColorFactor=color,metallicFactor=metal,roughnessFactor=.4))
        scene.add_geometry(mesh,node_name=name,geom_name=name)
        metadata[name]=extras
    def postprocess(tree):
        for node in tree['nodes']:
            if node.get('name') in metadata:
                node['extras']=metadata[node['name']]
    if not np.allclose(scene.bounds,source_mesh.bounds,atol=.0002):
        raise ValueError('Export bounds differ from source')
    destination.mkdir(parents=True,exist_ok=True)
    output=destination/(slug+'.glb')
    output.write_bytes(trimesh.exchange.gltf.export_glb(scene,include_normals=False,tree_postprocessor=postprocess))
    report.update(parts=len(parts.items),openParts=open_parts,sourceBoundsMm=(source_mesh.bounds*1000).round(3).tolist(),triangles=sum(len(m.faces) for _,m,_,_ in parts.items),sizeBytes=output.stat().st_size)
    print(f'  {report}',flush=True)
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('destination',type=Path)
    parser.add_argument('slugs',nargs='*',choices=list(FILES))
    args=parser.parse_args()
    report_path=args.destination/'factory-review.json'
    reports=json.loads(report_path.read_text()) if report_path.exists() else {}
    for slug in args.slugs or FILES:
        print(slug, flush=True)
        source=args.source/FILES[slug]
        mesh=read_source(source,CAD/(slug+'.glb'))
        parts,report=stl_parts(slug,mesh) if source.suffix.lower()=='.stl' else step_parts(slug,mesh)
        reports[slug]=save_parts(slug,parts,args.destination,mesh,report)
    report_path.write_text(json.dumps(reports,indent=2))


if __name__=='__main__':
    main()
