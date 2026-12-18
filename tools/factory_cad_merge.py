# Blender step 2 of 2: replace each component of our model with the matching solid piece cut from LINKK's
# factory 3D file (tools/factory_cad_cut.py). The pieces are LINKK's exact geometry, so sizes and details are
# theirs; our model only supplies part names, materials and explode directions.
# Usage: Blender -b --python tools/factory_cad_merge.py -- <pieces dir> [--live] slug [slug ...]
# Output goes to viewer/public/cad/site/ (git-ignored: supplier CAD stays local).
import bpy,sys,os,math
P=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
args=sys.argv[sys.argv.index('--')+1:];SEG=args[0]
# Default output is the review area (viewer/?cad=staging). Only pass --live after the checks and visual review pass.
OUT=f'{P}/viewer/public/cad/'+('site' if '--live' in args else 'staging');os.makedirs(OUT,exist_ok=True);args=[a for a in args if a!='--live']
for slug in args[1:]:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=f'{P}/viewer/public/models/{slug}.glb')
    ours=list(bpy.context.scene.objects)
    bpy.ops.import_scene.gltf(filepath=f'{SEG}/{slug}.glb')
    cad={o.name.split('|',1)[1]:o for o in bpy.context.scene.objects if o.name.startswith('CAD|') and o.type=='MESH'}
    comps=[o for o in ours if o.get('component')];used=0
    for c in comps:
        kids=[k for k in c.children_recursive if k.type=='MESH'];m=cad.get(c.name)
        if m is None:  # e.g. a coating: its material is inside the bar piece it wraps
            for k in kids+[c]:bpy.data.objects.remove(k,do_unlink=True)
            continue
        mat=max(kids,key=lambda k:len(k.data.polygons)*max(k.dimensions)).active_material if kids else None
        for k in kids:bpy.data.objects.remove(k,do_unlink=True)
        mw=m.matrix_world.copy();m.parent=c;m.matrix_world=mw
        m.data.materials.clear();m.data.materials.append(mat);m.name=c.name+' · factory'
        bpy.ops.object.select_all(action='DESELECT');m.select_set(True);bpy.context.view_layer.objects.active=m
        bpy.ops.object.shade_smooth_by_angle(angle=math.radians(30))
        used+=1
    for o in [o for o in bpy.context.scene.objects if o.name.startswith('CAD|') or (o.type=='EMPTY' and o not in ours)]:bpy.data.objects.remove(o,do_unlink=True)
    bpy.ops.export_scene.gltf(filepath=f'{OUT}/{slug}.glb',export_format='GLB',export_extras=True,export_apply=True,export_cameras=False,export_lights=False)
    print(f'MERGED {slug}: {used} solid factory parts',flush=True)
