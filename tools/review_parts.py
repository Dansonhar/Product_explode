# Blender: inspection sheet for a merged model. Renders every component on its own from three views
# (3/4 view, end-on, close-up of one end) so stray bits, lumps and holes are visible before anything goes live.
# Usage: Blender -b --python tools/review_parts.py -- <model.glb> <out dir>
import bpy,sys,os,math
from mathutils import Vector
glb,out=sys.argv[sys.argv.index('--')+1:][:2];os.makedirs(out,exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True);bpy.ops.import_scene.gltf(filepath=glb)
sc=bpy.context.scene;sc.render.engine='BLENDER_WORKBENCH';sc.display.shading.light='STUDIO';sc.display.shading.color_type='MATERIAL'
sc.display.shading.show_cavity=True;sc.display.shading.cavity_type='BOTH';sc.display.shading.show_object_outline=True
sc.render.resolution_x=900;sc.render.resolution_y=700;sc.world=bpy.data.worlds.new('w');sc.world.color=(.92,.93,.95)
cam=bpy.data.objects.new('cam',bpy.data.cameras.new('cam'));sc.collection.objects.link(cam);sc.camera=cam;cam.data.type='ORTHO'
comps=[o for o in sc.objects if o.get('component')]
def meshes(c):return [k for k in c.children_recursive if k.type=='MESH']
def bbox(objs):
    pts=[o.matrix_world@Vector(v) for o in objs for v in o.bound_box];lo=Vector([min(p[i] for p in pts) for i in range(3)]);hi=Vector([max(p[i] for p in pts) for i in range(3)]);return lo,hi
def shoot(objs,direction,path,frac=1.0,focus=None,size=None):
    lo,hi=bbox(objs);c=(lo+hi)/2 if focus is None else focus;size=size or (hi-lo).length*frac
    d=Vector(direction).normalized();cam.location=c+d*size*3;cam.rotation_euler=(-d).to_track_quat('-Z','Y').to_euler();cam.data.ortho_scale=size*1.05
    cam.data.clip_end=size*10;sc.render.filepath=path;bpy.ops.render.render(write_still=True)
for i,c in enumerate(comps):
    ms=meshes(c)
    if not ms:continue
    for o in sc.objects:
        if o.type=='MESH':o.hide_render=o not in ms
    lo,hi=bbox(ms);ext=hi-lo;ax=max(range(3),key=lambda k:ext[k]);end=(lo+hi)/2;end[ax]=hi[ax]-min(ext)*.6
    tag=f"{out}/{i:02d}_{c.name.replace('/','-').replace(' ','_')}"
    shoot(ms,(1,-1.3,.9),tag+'_a.png')
    e=[0,0,0];e[ax]=1;shoot(ms,e,tag+'_b.png',size=max(ext[k] for k in range(3) if k!=ax)*1.15)
    shoot(ms,(.8,-1,1.2),tag+'_c.png',frac=.18 if max(ext)>3*min(ext) else .5,focus=end)
print('REVIEWED',len(comps))
