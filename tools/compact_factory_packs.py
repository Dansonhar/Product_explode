"""Re-group supplier-derived meshes for realistic busduct disassembly.

Run against the reviewed factory GLBs before installing them in cad/site.
The sliced meshes retain their original assembled positions. Terminal guards
are separated at the measured narrow metal strips; the terminal transition
and the insulated body move together for each bar. Fused specialist
regions stay assembled when the source does not identify internal parts.
"""

import argparse
import json
import struct
from pathlib import Path

import manifold3d as mf
import numpy as np
import trimesh

from factory_library_parts import Parts, mesh_from, polygon_prism, save_parts, solid_from, take


TERMINALS = {
    'feeder': [(0,-1,2),(0,1,2)],
    'edgewise-elbow': [(0,-1,2),(2,-1,0)],
    'edgewise-offset': [(0,-1,2),(0,1,2)],
    'flatwise-elbow': [(0,-1,2),(1,1,2)],
    'flatwise-offset': [(0,-1,2),(0,1,2)],
    'edgewise-tee': [(0,-1,2),(0,1,2),(2,-1,0)],
    'flatwise-tee': [(0,-1,2),(0,1,2),(1,1,2)],
    'combination-elbow': [(0,-1,2),(1,1,0)],
    'flange-end': [(1,1,2)],
    'reducer': [(0,-1,2),(0,1,2)],
    'expansion': [(0,-1,2),(0,1,2)],
}


def terminal_index(name):
    name=name.lower()
    if 'branch' in name:return 2
    if 'stack b' in name or 'upper exit' in name or 'reduced-height' in name:return 1
    return 0


def part_delta(props, slug):
    d=np.asarray(props['delta'],dtype=float)[[0,2,1]]*np.array([1,1,-1])
    if slug in ('plug-in-feeder','transposition'):
        return np.array([0,0,d[2]*.70])
    if slug=='expansion':
        d[0]=0
    if props['kind']=='insulation':
        return d*(.65 if slug=='flange-end' else 1.0)
    return d*.90


def terminal_bars(parts, name, coated, plated, axes, root, boundary, connected, guards):
    axis,direction,lateral=axes
    other=3-axis-lateral
    palms=sorted(plated.decompose(),key=lambda b: np.array(b.bounding_box()).reshape(2,3)[:,lateral].mean())
    if len(palms)!=5 or len(connected)!=5:
        raise ValueError(f'{name}: expected five conductor ends, got {len(palms)} / {len(connected)}')
    # Trace actual cross sections of the flared transition; in fused regions
    # interpolate the lane boundaries from the adjacent measurable sections.
    start=np.array([c[0] for c in connected]);end=np.array([np.array(b.bounding_box()).reshape(2,3)[:,lateral].mean() for b in palms])
    samples=[(root,(start[:-1]+start[1:])/2)]
    m=mesh_from(coated)
    for x in np.linspace(root+direction*.0005,boundary-direction*.0005,40):
        pt=np.zeros(3);pt[axis]=x
        section=m.section(plane_origin=pt,plane_normal=np.eye(3)[axis])
        if section is None:continue
        loops=sorted([a for a in section.discrete if np.ptp(a[:,other])>.075 and .001<np.ptp(a[:,lateral])<.019],key=lambda a:a[:,lateral].mean())
        if len(loops)==5:
            samples.append((x,np.array([(a[:,lateral].max()+b[:,lateral].min())/2 for a,b in zip(loops,loops[1:])])) )
    samples.append((boundary,(end[:-1]+end[1:])/2))
    residual=coated
    for i,(_,bar_name,delta) in enumerate(connected):
        if i==4:piece=residual
        else:
            cut=[(x,v[i]) for x,v in samples]
            cut=[(root-direction*.001,cut[0][1]),*cut,(boundary+direction*.001,cut[-1][1])]
            lo=min(start.min(),end.min())-.2
            mask=polygon_prism([*cut,(cut[-1][0],lo),(cut[0][0],lo)],(axis,lateral))
            piece=residual^mask;residual=residual-piece
        # Remove discrete scraps left by sectioning fused sheets. Assign the
        # full-height sheet scraps to their physical guard; tiny numerical
        # fragments are discarded without affecting the envelope or dimensions.
        bodies=sorted(piece.decompose(),key=lambda body:abs(body.volume()),reverse=True)
        if bodies:
            piece=bodies[0]
            for fragment in bodies[1:]:
                bounds=np.array(fragment.bounding_box()).reshape(2,3)
                height=bounds[1,other]-bounds[0,other]
                if guards and height>max(np.ptp(np.array(palms[i].bounding_box()).reshape(2,3)[:,other])+.012,.12):
                    j=0 if bounds[:,lateral].mean()<start.mean() else 1
                    guards[j]=guards[j]+fragment
                elif abs(fragment.volume())>1e-8:
                    # Some STL-like solid exports fuse a narrow sliver onto
                    # the adjacent lane. Preserve those in the assembled mesh.
                    piece=piece+fragment
        material='silver' if 'earth bar' in bar_name.lower() else 'epoxy'
        parts.add(name+' · '+bar_name+' transition',piece,'conductor',tuple(delta),material)
        parts.add(name+' · '+bar_name+' plated palm',palms[i],'conductor',tuple(delta),'silver')


def terminal_parts(parts, name, mesh, axes, connected):
    """Retain the physical terminal transition and move its two guards aside."""
    axis, direction, lateral = axes
    factory = solid_from(mesh)
    root = mesh.bounds[0 if direction>0 else 1, axis]
    tip = mesh.bounds[1 if direction>0 else 0, axis]
    # Trace the inward edge of the full-height formed guard from its actual
    # terminal sections. A constant lateral plane cuts off the folded return
    # and incorrectly leaves it attached to the conductor transition.
    other=3-axis-lateral
    outer,_=take(factory,axis,root+direction*.012,direction)
    guards=[]
    for body in outer.decompose():
        bounds=np.array(body.bounding_box()).reshape(2,3)
        if bounds[1,lateral]-bounds[0,lateral]<.004 and bounds[1,axis]-bounds[0,axis]>.065:
            guards.append(bounds)
    remaining=factory
    guard_solids=[]
    if len(guards)==2:
        guards.sort(key=lambda bounds:bounds[0,lateral])
        start=np.array([c[0] for c in connected])
        for i,bounds in enumerate(guards):
            sign=-1 if i==0 else 1
            inner=bounds[1 if sign<0 else 0,lateral]
            root_inner=start[0]-.003 if sign<0 else start[-1]+.004
            samples=[(root-direction*.001,root_inner),(root,root_inner)]
            for offset in np.linspace(.00015,.012,49):
                x=root+direction*offset
                point=np.zeros(3);point[axis]=x
                section=mesh.section(plane_origin=point,plane_normal=np.eye(3)[axis])
                if section is None:continue
                candidates=[loop for loop in section.discrete if np.ptp(loop[:,other])>bounds[1,other]-bounds[0,other]-.003]
                if not candidates:continue
                candidate=min(candidates,key=lambda loop: sign*-loop[:,lateral].mean())
                edge=candidate[:,lateral].max() if sign<0 else candidate[:,lateral].min()
                # Ignore fused cross sections containing the whole pack.
                if sign*(edge-root_inner)<-.004:continue
                if sign*(edge-inner)>0:edge=inner
                samples.append((x,edge-sign*.00012))
            samples.append((tip+direction*.001,inner-sign*.00012))
            outside=inner+sign*.3
            mask=polygon_prism([*samples,(samples[-1][0],outside),(samples[0][0],outside)],(axis,lateral))
            guard=remaining^mask;remaining=remaining-guard
            guard_solids.append(guard)
    # The brochure and physical sample show a dark coated transition before
    # the plated tip. Keep that coating/plating boundary with the same pack.
    coated_end=tip-direction*.065
    plated,coated=take(remaining,axis,coated_end,direction)
    terminal_bars(parts,name,coated,plated,axes,root,coated_end,connected,guard_solids)
    for i,guard in enumerate(guard_solids):
        sign=-1 if i==0 else 1
        # Run/branch channels also move outward on tee models.
        axial=max(abs(c[2][axis]) for c in connected)+.045
        parts.add(name+(' · left guard' if i==0 else ' · right guard'),guard,'enclosure',tuple(np.eye(3)[lateral]*sign*.115+np.eye(3)[axis]*direction*axial),'steel')


def component_meshes(path):
    scene=trimesh.load(path)
    data=path.read_bytes()
    tree=json.loads(data[20:20+struct.unpack('<I',data[12:16])[0]])
    props={n['name']:n['extras'] for n in tree['nodes'] if n.get('extras',{}).get('component')}
    for name in scene.graph.nodes_geometry:
        matrix,geometry=scene.graph[name]
        mesh=scene.geometry[geometry].copy();mesh.apply_transform(matrix)
        mesh.merge_vertices(digits_vertex=8,merge_tex=True,merge_norm=True)
        node=name
        while node not in props and node is not None:
            node=scene.graph.transforms.parents.get(node)
        if node is None:raise ValueError(f'Missing component for {name}')
        yield node,mesh,props[node]


def plug_in_spans(parts, bodies):
    """Continue the measured straight section across the omitted STL span.

    The factory STL ends the cores on planar faces before the central outlet.
    This representative straight extension uses only the measured face profile.
    The actual plug-in contact geometry remains unverified.
    """
    for name,(left,delta) in bodies.items():
        if not name.startswith('Left · '):
            continue
        right_entry=bodies.get(name.replace('Left · ', 'Right · ', 1))
        if right_entry is None:
            continue
        right,_=right_entry
        start=left.bounds[1,0];end=right.bounds[0,0]
        if end-start<.01:
            continue
        section=left.section(plane_origin=[start-.0001,0,0],plane_normal=[1,0,0])
        if section is None or len(section.discrete)!=1:
            raise ValueError(f'Unexpected plug-in conductor profile: {name}')
        profile=np.asarray(section.discrete[0])[:-1,1:]
        area=np.sum(profile[:,0]*np.roll(profile[:,1],-1)-profile[:,1]*np.roll(profile[:,0],-1))
        if area<0:
            profile=profile[::-1]
        span=mf.CrossSection([profile]).extrude(end-start).transform([[0,0,1,start],[1,0,0,0],[0,1,0,0]])
        material='silver' if 'Earth bar' in name else 'epoxy'
        parts.add('Representative outlet span · '+name.removeprefix('Left · '),span,'conductor',delta,material)


def compact(slug, source, destination):
    parts=Parts();original=[];plug_bodies={}
    components=list(component_meshes(source))
    for name,mesh,props in components:
        original.append(mesh.copy())
        kind=props['kind'];lower=name.lower()
        if slug in TERMINALS and any(s in lower for s in ('terminal stack','compound entry','compound upper exit')):
            axes=TERMINALS[slug][terminal_index(name)]
            axis,direction,lateral=axes;other=3-axis-lateral
            root=mesh.bounds[0 if direction>0 else 1,axis]
            connected=[]
            for bar_name,bar,bar_props in components:
                if bar_props['kind']!='conductor' or abs(bar.bounds[1 if direction>0 else 0,axis]-root)>.0003:continue
                pts=bar.vertices[np.abs(bar.vertices[:,axis]-root)<.0003]
                if not len(pts) or pts[:,other].max()<mesh.bounds[0,other] or pts[:,other].min()>mesh.bounds[1,other]:continue
                centre=(pts[:,lateral].min()+pts[:,lateral].max())*.5
                connected.append((centre,bar_name,part_delta(bar_props,slug)))
            connected.sort(key=lambda c:c[0])
            terminal_parts(parts,name,mesh,axes,connected)
            continue
        d=props['delta'];delta=(d[0],d[2],-d[1]);material=None
        if kind in ('conductor','insulation'):
            delta=tuple(part_delta(props,slug))
            if slug=='plug-in-feeder' and kind=='conductor':
                plug_bodies[name]=(mesh,delta)
            if 'earth bar' in lower:
                parts.add_mesh(name,mesh,kind,delta,'silver')
                continue
            if slug in ('plug-in-feeder','transposition') and kind=='conductor':
                # Coat the body, preserve the original exposed terminal tip.
                direction=-1 if lower.startswith('left') else 1
                tip=mesh.bounds[0 if direction<0 else 1,0]
                try:
                    plated,coated=take(solid_from(mesh),0,tip-direction*.06,direction)
                    parts.add(name+' · coated body',coated,'conductor',delta,'epoxy')
                    parts.add(name+' · plated palm',plated,'conductor',delta,'silver')
                    continue
                except mf.ManifoldError:
                    pass
            if 'side insulation' in lower:
                # The STEP section includes the folded metal side channel
                # with punched mounting holes, rather than a flat epoxy layer.
                parts.add_mesh(name.replace('Side insulation','Formed side channel').replace('side insulation sheet','formed side channel'),mesh,'enclosure',delta,'steel')
                continue
            material='epoxy'
        elif 'junction assembly' in lower or 'compound bend assembly' in lower:
            # These contain the inseparable turn/junction of the supplier
            # solid. Keep the fused region aligned with every attached run.
            delta=(0,0,0)
        elif 'equipment mounting flange' in lower:
            # Fused neck and closed flange cannot slide over the fanned lugs.
            delta=(0,0,0);material='steel'
        elif 'spread drilled lug' in lower:
            delta=(0,0,0);material='silver'
        elif kind=='enclosure':
            if 'folded cover' in lower:
                # Remove the longitudinal separation from the old sectional
                # cut; the cover lifts along its local section normal.
                if 'branch ·' in lower and slug=='flatwise-tee':
                    delta=(.105 if 'upper' in lower else -.105,0,0)
                elif slug=='flatwise-tee' and 'run · upper' in lower:
                    delta=(.18 if 'right' in lower else -.18,.105,0)
                elif 'exit ·' in lower and slug=='combination-elbow':
                    delta=(0,0,.105 if 'upper' in lower else -.105)
                elif 'neck ·' in lower and slug=='flange-end':
                    delta=(.105 if 'upper' in lower else -.105,0,0)
                elif slug in ('flatwise-elbow','flatwise-offset'):
                    delta=tuple(np.array(delta)*1.25)
                else:
                    delta=(0,.105 if 'upper' in lower else -.105,0)
            elif 'expansion' in lower:
                # Central housing is supplied as a fused solid. Keep the
                # hidden core region aligned; do not invent a flexible link.
                delta=(0,0,0)
            material='steel'
        if 'fixing hardware' in lower:material='gold'
        if 'outlet block' in lower:material='blue'
        if 'shutter' in lower:material='steel'
        parts.add_mesh(name,mesh,kind,delta,material)
    if slug=='plug-in-feeder':
        plug_in_spans(parts,plug_bodies)
    for name,_,extras,material in parts.items:
        if extras['kind'] in ('conductor','insulation'):
            extras['compactPack']=True
        if extras['kind']=='conductor' and material=='epoxy':
            extras['material']='Copper / aluminium · epoxy coated'
            extras['description']='Compact insulated conductor pack; coating and plating boundaries are representative.'
        elif extras['kind']=='conductor' and material=='silver':
            extras['material']='Tin / silver plated conductor'
        if slug=='transposition' and extras['kind']=='insulation':
            extras['coating']=True
        if name.startswith('Representative outlet span'):
            extras['factoryDerived']=False
            extras['description']='Illustrative continuation of the measured conductor profile through the missing STL region; outlet contacts unverified.'
    merged=trimesh.util.concatenate(original)
    report=save_parts(slug,parts,destination,merged,{'method':'factory conductor and terminal separation'})
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('destination',type=Path)
    args=parser.parse_args()
    results={}
    for path in sorted(args.source.glob('*.glb')):
        print(path.stem,flush=True)
        results[path.stem]=compact(path.stem,path,args.destination)
    (args.destination/'compact-review.json').write_text(json.dumps(results,indent=2))
