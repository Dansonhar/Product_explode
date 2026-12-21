"""MEGADUCT photo reconstruction. Blender --background --python this_file -- --render.
Authored in dm under a .1 root, exported in metres. Unlabelled sizes estimated.
"""
import bpy, bmesh, math, json, sys, argparse, shutil
from pathlib import Path
from mathutils import Vector, Matrix
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'viewer/public/models';BLENDS=ROOT/'blender/products';REFS=ROOT/'viewer/public/references/brochure';RENDERS=ROOT/'viewer/public/renders'
for p in (OUT,BLENDS,REFS,RENDERS):p.mkdir(parents=True,exist_ok=True)
ap=argparse.ArgumentParser();ap.add_argument('--only',default='');ap.add_argument('--render',action='store_true')
ARGS=ap.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
H=1.84;W=1.5;PACK=.52;T=.022;R=None;M={}
# Section measured from supplier SolidWorks STEP set "RD Assembly" (exported 2026-07-01), in dm:
# 150 mm bars, cover plates at +/-75 mm, raised edge rails to +/-91.5 mm (183 mm overall), 150 mm wide.
# 3P4W+50%: four 7.4 mm coated bars (0.2 mm gaps), a 3 mm earth bar and a 1.2 mm insulating sheet each side (ray-probed CAD).
HB=1.5;CW=.75;RAIL=.165;TP=.95
BARS=[(-.115,.029),(-.039,.029),(.037,.029),(.113,.029),(.167,.015)]  # (lateral centre, core half thickness); coat adds 0.8 mm -> CAD 7.4 mm bars
EARTH_SLOT=.007  # earth bar is a bare 3 mm bar in the CAD (coat stays inside it)
SHEETS=[(-.160,'Near'),(.190,'Far')]  # 1.2 mm formed side channels (CAD), lateral centres
PALMS=[-.285,-.095,.095,.285,.445]  # spread terminal centres at the joint face
def joint_layout():
 # Joint stack (drawing 144436) laid out across the bar pack, in dm. From the
 # bolt-head side: backing plate, earth bar, end insulator, four conductor
 # bars separated by three phase insulators, end insulator, backing plate.
 # Each joint bar has one slot beside it where the plated palms of both run
 # ends lie against it, butted at the joint centre (the earth palms lie on the
 # earth bar). Thicknesses and slots are representative; the drawing gives none.
 # The head side is +y so the earth bar meets the run's earth bar side.
 y=0;L={}
 def put(k,t):
  nonlocal y;L[k]=[y+t/2,t];y+=t
 put('backing A',.07);put('end A',.04)
 for i in range(4):
  put(f'palm {i+1}',.06);put(f'bar {i+1}',.055)
  if i<3:put(f'ins {i+1}',.035)
 put('end B',.04);put('earth palm',.032);put('earth bar',.025);put('backing B',.07)
 for v in L.values():v[0]-=y/2
 return L
JL=joint_layout();JOINT_FAN=2  # each joint layer explodes by JOINT_FAN x its offset; run bars follow their joint bar
RUN_END=1.85  # run housings stop here, under the 3.9 dm joint covers, clear of the 3.18 dm stack
CAD_NOTE='Rebuilt to supplier SolidWorks STEP dimensions (RD Assembly, 2026-07-01); internal details representative'

def clear():
 global R,M
 bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
 for d in list(bpy.data.meshes):
  if not d.users:bpy.data.meshes.remove(d)
 R=bpy.data.objects.new('MEGADUCT photo reconstruction',None);bpy.context.collection.objects.link(R);R.scale=(.1,)*3;R['revision']='Brochure rebuild 2026-09-17'
 M={}
 for key,color,metal in [('steel',(.55,.59,.65),.65),('edge',(.40,.45,.51),.7),('silver',(.72,.76,.80),.8),('core',(.55,.235,.10),.75),('epoxy',(.022,.027,.036),.05),('blue',(.025,.10,.39),.1),('gold',(.55,.40,.11),.75),('black',(.018,.023,.028),.05),('yellow',(.95,.75,.035),0),('red',(.72,.025,.014),.1),('white',(.69,.72,.72),0),('screen',(.6,.69,.65),.05)]:
  m=bpy.data.materials.new(key);m.diffuse_color=(*color,1);m.use_nodes=True;bs=m.node_tree.nodes.get('Principled BSDF');bs.inputs['Base Color'].default_value=(*color,1);bs.inputs['Metallic'].default_value=metal;bs.inputs['Roughness'].default_value=.34 if metal else .48;M[key]=m
 bpy.context.scene.unit_settings.system='METRIC'

def group(name,kind='enclosure',delta=(0,0,0),desc='',material='Formed steel / aluminium'):
 o=bpy.data.objects.new(name,None);bpy.context.collection.objects.link(o);o.parent=R
 o['kind']=kind;o['delta']=[v*.1 for v in delta];o['material']=material;o['description']=desc or name;o['component']=True
 return o

def finish(o,name,mat,parent,bevel=.006):
 o.name=name;o.parent=parent;o.data.materials.append(M[mat])
 if bevel:
  m=o.modifiers.new('Formed edge radius','BEVEL');m.width=bevel;m.segments=2
 return o

def mesh(name,verts,faces,parent,mat='steel',bevel=.006):
 data=bpy.data.meshes.new(name);data.from_pydata(verts,[],faces);data.update();bm=bmesh.new();bm.from_mesh(data);bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces));bm.to_mesh(data);bm.free()
 o=bpy.data.objects.new(name,data);bpy.context.collection.objects.link(o);return finish(o,name,mat,parent,bevel)

def box(name,size,loc,parent,mat='steel',bevel=.006):
 bpy.ops.mesh.primitive_cube_add(size=1,location=loc);o=bpy.context.object;o.dimensions=size;bpy.ops.object.transform_apply(location=False,rotation=False,scale=True);return finish(o,name,mat,parent,bevel)

def cyl(name,r,depth,loc,parent,mat='gold',axis=(0,0,1),n=20):
 bpy.ops.mesh.primitive_cylinder_add(vertices=n,radius=r,depth=depth,location=loc);o=bpy.context.object;o.rotation_mode='QUATERNION';o.rotation_quaternion=Vector(axis).to_track_quat('Z','Y');return finish(o,name,mat,parent,.002)

def tube(name,ro,ri,depth,loc,parent,mat='silver',axis=(0,0,1)):
 axis=Vector(axis).normalized();u=axis.cross(Vector((1,0,0)))
 if u.length<.1:u=axis.cross(Vector((0,1,0)))
 u.normalize();v=axis.cross(u);c=Vector(loc);vs=[];fs=[];n=24
 for z,r in [(-depth/2,ro),(depth/2,ro),(-depth/2,ri),(depth/2,ri)]:
  for i in range(n):vs.append(c+axis*z+r*(u*math.cos(i*math.tau/n)+v*math.sin(i*math.tau/n)))
 for i in range(n):
  j=(i+1)%n
  for a,b in [(0,n),(2*n,3*n),(0,2*n),(n,3*n)]:fs.append((a+i,a+j,b+j,b+i))
 return mesh(name,vs,fs,parent,mat,.001)

def subtract(o,cut):
 bpy.context.view_layer.update();m=o.modifiers.new('True opening','BOOLEAN');m.object=cut;m.operation='DIFFERENCE';bpy.context.view_layer.objects.active=o;bpy.ops.object.modifier_apply(modifier=m.name);bpy.data.objects.remove(cut,do_unlink=True)

def drill(o,loc,r=.045,depth=.3,axis=(0,0,1)):
 subtract(o,cyl('drill cutter',r,depth,loc,o.parent,'black',axis,24))

def hardware_group(parent,label,axis,travel,material):
 # All parts are siblings under the model root, so rotation/stack placement
 # applied by the assembly builders affects the whole fixing consistently.
 delta=Vector(parent['delta'])*10+Vector(axis)*travel
 g=group(parent.name+' · '+label,'connection',tuple(delta),material=material)
 g['hardwareRole']=label;g['illustrativeHardware']=True
 return g

def bolt(p,loc,axis=(0,0,1),r=.029,through=False,plate=None,grip=.034,travel=.48):
 a=Vector(axis).normalized();v=Vector(loc)
 # loc is the outer plate face. Drill the receiving sheet(s) on the same
 # axis as the shank. Existing holes may already be larger than the shaft.
 # A through-bolt clamps `grip` of material; its rear washer and nut seat on
 # the far face and the shank runs through the nut. tap_holes() later opens
 # every other part a shank enters.
 shaft=r*.45;wash=.006;head=.024;nut_h=.026
 length=grip+wash+nut_h+.01 if through else .078
 if plate is not None:drill(plate,v,shaft*1.12,max(.16,2*grip+.02),a)
 screw=hardware_group(p,'Hex screw',a,travel,'Passivated hex screw')
 cyl('Hex fixing',r,head,v+a*(wash+head/2),screw,'gold',a,6)
 cyl('Fixing shaft',shaft,length,v-a*(length/2-.006),screw,'gold',a,16)
 washer=hardware_group(p,'Washer',a,travel*.46,'Metal washer')
 tube('Captive washer',r*1.23,shaft*1.04,wash,v+a*wash/2,washer,'silver',a)
 if through:
  back=hardware_group(p,'Rear washer',a,-travel*.48,'Metal washer')
  tube('Rear washer',r*1.23,shaft*1.04,wash,v-a*(grip+wash/2),back,'silver',a)
  nut=hardware_group(p,'Hex nut',a,-travel,'Metal hex nut')
  obj=cyl('Hex nut',r,nut_h,v-a*(grip+wash+nut_h/2),nut,'gold',a,6)
  drill(obj,v-a*(grip+wash+nut_h/2),shaft*1.04,.12,a)

def hardware(o):
 while o is not None and o.parent is not R:o=o.parent
 return o is not None and ('hardwareRole' in o or o.name.startswith('Joint bolt'))

def tap_holes():
 # Every shank passes through openings: drill each non-hardware part a shank
 # enters (threaded sheets, backing channels, housings, bus-bar ends) so the
 # fixings leave clean holes when they back out in the exploded view.
 bpy.context.view_layer.update()
 shanks=[o for o in bpy.context.scene.objects if o.type=='MESH' and o.name.split('.')[0] in ('Fixing shaft','Long bolt shaft','Hollow fibre tube')]
 def box(o):
  vs=[o.matrix_world@Vector(c) for c in o.bound_box];return Vector([min(v[i] for v in vs) for i in range(3)]),Vector([max(v[i] for v in vs) for i in range(3)])
 sb=[(s,*box(s)) for s in shanks]
 for o in [o for o in bpy.context.scene.objects if o.type=='MESH' and not hardware(o)]:
  lo,hi=box(o);hits=[s for s,a,b in sb if all(a[i]<=hi[i] and b[i]>=lo[i] for i in range(3))]
  if not hits:continue
  cutters=[]
  for s in hits:
   c=s.copy();c.data=s.data.copy();c.modifiers.clear();bpy.context.collection.objects.link(c);c.parent=None;c.matrix_world=s.matrix_world.copy()
   # 3 % clearance; covers were already drilled at 12 %, so they keep their holes.
   if s.name.startswith('Hollow fibre tube'):
    # Insulating sleeve: cut its full outline (solid hull), not just the wall.
    bm=bmesh.new()
    for v in c.data.vertices:bm.verts.new(v.co)
    res=bmesh.ops.convex_hull(bm,input=list(bm.verts));bmesh.ops.delete(bm,geom=list({g for g in res['geom_interior']+res['geom_unused'] if isinstance(g,bmesh.types.BMVert)}),context='VERTS')
    bmesh.ops.recalc_face_normals(bm,faces=bm.faces);bm.to_mesh(c.data);bm.free()
    # 4 % radial clearance about the sleeve axis (its longest extent).
    vs=[v.co for v in c.data.vertices];lo3=Vector([min(v[i] for v in vs) for i in range(3)]);hi3=Vector([max(v[i] for v in vs) for i in range(3)]);mid=(lo3+hi3)/2
    ax=max(range(3),key=lambda i:hi3[i]-lo3[i]);k=[1.04]*3;k[ax]=1.0
    c.data.transform(Matrix.Translation(mid)@Matrix.Diagonal((*k,1))@Matrix.Translation(-mid))
   else:c.data.transform(Matrix.Diagonal((1.03,1.03,1.002,1)))
   cutters.append(c)
  # Sleeves and shanks are cut separately: a shank inside a sleeve would make
  # one joined cutter overlap itself and the sleeve outline would be lost.
  for batch in ([c for c in cutters if c.name.startswith('Hollow fibre tube')],[c for c in cutters if not c.name.startswith('Hollow fibre tube')]):
   if not batch:continue
   bpy.ops.object.select_all(action='DESELECT')
   for c in batch:c.select_set(True)
   bpy.context.view_layer.objects.active=batch[0]
   if len(batch)>1:bpy.ops.object.join()
   cut=bpy.context.view_layer.objects.active
   m=o.modifiers.new('Tapped hole','BOOLEAN');m.object=cut;m.operation='DIFFERENCE';m.solver='EXACT'
   bpy.context.view_layer.objects.active=o;bpy.ops.object.modifier_move_to_index(modifier=m.name,index=0);bpy.ops.object.modifier_apply(modifier=m.name)
   bpy.data.objects.remove(cut,do_unlink=True)

def rod_nut(p,loc,axis,r,rod_radius,travel):
 # loc is the bearing face; the washer seats on it and the nut on the washer.
 a=Vector(axis).normalized();v=Vector(loc);wash=.028;nut_h=.055
 washer=hardware_group(p,'Load washer',a,travel*.45,'Metal load washer')
 tube('Load washer',r*1.30,rod_radius*1.04,wash,v+a*wash/2,washer,'silver',a)
 nut=hardware_group(p,'Hex nut',a,travel,'Metal hex nut')
 obj=cyl('Hex nut',r,nut_h,v+a*(wash+nut_h/2),nut,'gold',a,6)
 drill(obj,v+a*(wash+nut_h/2),rod_radius*1.04,.18,a)

def frames(path,plane):
 ps=[Vector(v) for v in path];ds=[(b-a).normalized() for a,b in zip(ps,ps[1:])];ns=[Vector((-d.y,d.x,0)) if plane=='xy' else Vector((-d.z,0,d.x)) for d in ds];out=[]
 for i in range(len(ps)):
  if i==0:m=ns[0]
  elif i==len(ps)-1:m=ns[-1]
  else:m=(ns[i-1]+ns[i]).normalized();m=m/max(.1,m.dot(ns[i]))
  out.append((m,Vector((0,0,1))) if plane=='xy' else (Vector((0,1,0)),m))
 return ps,out

def rect(a,b,c,d):return [(a,c),(b,c),(b,d),(a,d)]

def sweep(name,path,profile,p,mat='steel',plane='xy',bevel=.006):
 ps,fs=frames(path,plane);n=len(profile);vs=[]
 for c,(a,b) in zip(ps,fs):vs.extend(c+a*u+b*v for u,v in profile)
 faces=[tuple(reversed(range(n))),tuple((len(ps)-1)*n+i for i in range(n))]
 for k in range(len(ps)-1):
  for j in range(n):faces.append((k*n+j,k*n+(j+1)%n,(k+1)*n+(j+1)%n,(k+1)*n+j))
 return mesh(name,vs,faces,p,mat,bevel)

def stadium(u,hw,hh,n=6):
 # Bar section as in the supplier CAD: flat faces with fully rounded top and bottom edges.
 r=min(hw,hh);top=[(u+r*math.cos(math.pi*k/n),hh-r+r*math.sin(math.pi*k/n)) for k in range(n+1)]
 return top+[(u+r*math.cos(math.pi+math.pi*k/n),-hh+r+r*math.sin(math.pi+math.pi*k/n)) for k in range(n+1)]

def coat(path,u,h,p,plane,hw=.035):
 ps,fs=frames(path,plane);outer=stadium(u,hw+.008,h/2);inner=stadium(u,hw,h/2-.008);N=len(outer);S=2*N;vs=[];faces=[]
 for c,(a,b) in zip(ps,fs):vs.extend(c+a*x+b*y for x,y in outer+inner)
 for k in range(len(ps)-1):
  for j in range(N):
   jj=(j+1)%N;faces.extend([(k*S+j,k*S+jj,(k+1)*S+jj,(k+1)*S+j),(k*S+N+j,(k+1)*S+N+j,(k+1)*S+N+jj,k*S+N+jj)])
 for k in (0,len(ps)-1):
  for j in range(N):faces.append((k*S+j,k*S+(j+1)%N,k*S+N+(j+1)%N,k*S+N+j))
 return mesh('Thin hollow epoxy coat',vs,faces,p,'epoxy',0)

def cover(s,h,half=CW):
 # Flat cover plate with an inverted-U stiffening rail folded along each edge (CAD section).
 pl=h/2+.005;r=h/2+RAIL;i=half-.24;t=.015  # CAD: plate 75.5-77.0 mm from centre
 pts=[(-half,pl+.01),(-half,r),(-i,r),(-i,pl+t),(i,pl+t),(i,r),(half,r),(half,pl+.01),(half-t,pl+.01),(half-t,r-t),(i+t,r-t),(i+t,pl),(-i-t,pl),(-i-t,r-t),(-half+t,r-t),(-half+t,pl+.01)]
 return [(a,b*s) for a,b in pts]

def obox(name,c,axes,half,p,mat='steel',bevel=.002):
 c=Vector(c);ax=[Vector(a).normalized()*h for a,h in zip(axes,half)];vs=[c+sx*ax[0]+sy*ax[1]+sz*ax[2] for sx in (-1,1) for sy in (-1,1) for sz in (-1,1)]
 return mesh(name,vs,[(0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3)],p,mat,bevel)

def end_normal(path,plane,last=True):
 return frames(path,plane)[1][-1 if last else 0][0].normalized()

def bar_spread(index,normal):
 return tuple(Vector(normal)*(index-2)*.23)

def spread_normal(path,plane,k):
 # One explode direction for a swept part: the bisector of its segments'
 # section axes (k=0 lateral, 1 height). Each segment then separates by at
 # least cos(half the bend): an elbow's legs and an offset's 45-degree middle
 # section both open, instead of the middle sliding along its neighbours.
 ns=[]
 for a,b in zip(path,path[1:]):
  n=frames([a,b],plane)[1][0][k].normalized()
  if ns and n.dot(ns[0])<0:n=-n
  if all(n.dot(m)<.999 for m in ns):ns.append(n)
 normal=sum(ns,Vector()).normalized()
 return normal if normal.length>.1 else ns[0]

def pack_normal(path,plane):
 return spread_normal(path,plane,0)

def terminal(end,neighbor,plane,p,h=HB,n=None,spread=None):
 # Bars leave the 38 mm pack, fan out over ~30 mm and finish as flat plated palms (~19 mm pitch).
 end=Vector(end);d=(end-Vector(neighbor)).normalized()
 if n is None:n=Vector((-d.y,d.x,0)) if plane=='xy' else Vector((0,1,0))
 n=Vector(n).normalized();b=d.cross(n).normalized();spread=n if spread is None else spread
 for i,((u,hw),palm) in enumerate(zip(BARS,PALMS)):
  # CAD (plan section): bars run straight ~9 mm past the housing, S-bend out over ~20 mm, then straight palms.
  cs=[end+n*u,end+d*.09+n*u,end+d*.19+n*(u+palm)/2,end+d*.29+n*palm,end+d*.36+n*palm,end+d*(TP-.05)+n*palm];vs=[];K=len(cs)
  prof=stadium(0,hw,h/2);N=len(prof)  # CAD palms: 6 mm (earth 3 mm) plates, full 150 mm height, rounded edges
  for c in cs:vs.extend([c+n*x+b*y for x,y in prof])
  fs=[tuple(reversed(range(N))),tuple((K-1)*N+j for j in range(N))]
  for k in range(K-1):
   for j in range(N):fs.append((N*k+j,N*k+(j+1)%N,N*(k+1)+(j+1)%N,N*(k+1)+j))
  bar=group(p.name+' · '+('Earth palm (50%)' if i==4 else f'Bar {i+1} plated palm'),'conductor',bar_spread(i,spread),material='Insulated transition and plated contact');bar['compactPack']=True
  o=mesh('Formed terminal',vs,fs,bar,'silver',0)
  if i!=4:
   o.data.materials.append(M['epoxy'])
   for f in o.data.polygons:
    if max(v//N for v in f.vertices)<K-1:f.material_index=1
 # CAD: 1.5 mm side guards start 4.5 mm inside the housing and fold back in to the bar pack there.
 for g,ret in ((-.43,-.17),(.48,.21)):
  guard=group(p.name+(' · left guard' if g<0 else ' · right guard'),'enclosure',tuple(n*(1.15 if g>0 else -1.15)+d*.25),material='Formed terminal side guard')
  obox('Terminal side guard',end+d*(TP-.045)/2+n*g,(d,n,b),((TP+.045)/2,.0075,h/2+RAIL),guard,'steel')
  obox('Terminal guard return',end-d*.045+n*(g+ret)/2,(d,n,b),(.0075,abs(g-ret)/2,h/2+RAIL),guard,'steel')
 bpy.data.objects.remove(p,do_unlink=True)

def covers(path,plane,h,prefix='',sides=(1,-1),half=CW,bolts=True,axis=(0,0,1),trim=(0,0),keep=None):
 out={}
 for s in sides:
  # Determine the lift from the actual cover section, including vertical
  # routes and flatwise bends, rather than assuming global Z.
  normal=spread_normal(path,plane,1)
  g=group(prefix+('Upper' if s>0 else 'Lower')+' folded cover',delta=tuple(1.05*s*c for c in normal));out[s]=(g,sweep('Cover plate with folded edge rails',path,cover(s,h,half),g,plane=plane,bevel=.003))
 if not bolts:return out
 ps,_=frames(path,plane);dirs=[(b-a).normalized() for a,b in zip(ps,ps[1:])]
 for k,(a,b) in enumerate(zip(ps,ps[1:])):
  d=dirs[k];length=(b-a).length;n=Vector((-d.y,d.x,0)) if plane=='xy' else Vector((0,1,0));up=Vector((0,0,1)) if plane=='xy' else d.cross(n)
  # The swept plates are mitred at each corner (see frames). On the inside
  # of a bend the plate ends before the path corner, so keep each fixing,
  # washer included, on the plate between the two mitre planes.
  start=(dirs[k-1]+d).normalized() if k else None;end=(d+dirs[k+1]).normalized() if k+1<len(dirs) else None;edge=.042*1.23+.05
  for side in (-1,1):
   for s,(g,plate) in out.items():
    # trim keeps fixings out of the ends of a route (e.g. under a joint cover).
    off=n*side*.25+up*s*(h/2+.02);lo,hi=(trim[0] if k==0 else 0),(length-trim[1] if k==len(dirs)-1 else length)
    if start is not None:lo=max(lo,(edge-off.dot(start))/d.dot(start))
    if end is not None:hi=min(hi,length+(-edge-off.dot(end))/d.dot(end))
    spots=sorted({round(min(max(t,lo+.05),hi-.05),4) for t in {.20,max(.20,length-.20),*[length*j/(math.ceil(length/3)+1) for j in range(1,math.ceil(length/3)+1)]} if 0<t<length})
    for t in spots:
     if lo<t<hi and (keep is None or keep(a+d*t+off)):bolt(g,a+d*t+off,up*s,.042,plate=plate)
 return out

def bars(path,plane,h,prefix=''):
 normal=pack_normal(path,plane)
 for i,(u,hw) in enumerate(BARS):
  earth=i==4;c=group(prefix+('Earth bar (50%)' if earth else f'Conductor {i+1}'),'conductor',bar_spread(i,normal),'3P4W+50% compact conductor assembly; phase order not stated.','Copper / aluminium core');c['compactPack']=True
  sweep('Conductor core',path,stadium(u,hw,h/2-.008),c,'silver' if earth else 'core',plane,0)  # CAD: coated bars reach the cover plate (75.5 mm)
  if not earth:
   e=group(prefix+f'Epoxy coating {i+1}','insulation',bar_spread(i,normal),material='Thin epoxy coating');e['compactPack']=True;coat(path,u,h+.01,e,plane,hw)
 for u,side in SHEETS:
  sign=1 if u>0 else -1
  g=group(prefix+side+' formed side channel','enclosure',tuple(normal*.85*sign),'Folded side channel with outward returns, based on the measured supplier section.','Formed metal housing')
  outer=h/2+.005;inner=outer-.012;lip=.17
  profile=[(-.006,-outer),(lip,-outer),(lip,-inner),(.006,-inner),(.006,inner),(lip,inner),(lip,outer),(-.006,outer)]
  sweep('Folded side channel',path,[(u+sign*x,y) for x,y in profile],g,'steel',plane,.002)

def route(path,plane='xy',prefix='',h=HB,ends=True,conductors=True,sides=(1,-1),walls=False,trim=(0,0),keep=None):
 covers(path,plane,h,prefix,sides,trim=trim,keep=keep)
 if walls:
  for s in (-1,1):
   p=group(prefix+('Near' if s<0 else 'Far')+' enclosure side wall',delta=(0,s*.85,0));sweep('Plug-in enclosure side wall',path,rect(s*.5-.01,s*.5+.01,-h/2,h/2),p,plane=plane)
 if conductors:bars(path,plane,h,prefix)
 if ends:
  for end,near,last,label in [(path[0],path[1],False,'A'),(path[-1],path[-2],True,'B')]:
   p=group(prefix+'Terminal stack '+label,'connection',tuple((Vector(end)-Vector(near)).normalized()*1.0),material='Tin / silver plated contacts');terminal(end,near,plane,p,h,end_normal(path,plane,last),pack_normal(path,plane))

def shift(before,vec=(0,0,0),stage=None,skip=()):
 # Add a common move to every assembly group created since `before` (fixings
 # included, so they keep riding with their panels) and optionally give the
 # groups an explicit separation stage (see tools/fastener_staging.py).
 for o in set(bpy.context.scene.objects)-before:
  if o.parent==R and o.get('component'):
   o['delta']=[a+b*.1 for a,b in zip(o['delta'],vec)]
   if stage is not None and 'hardwareRole' not in o and not any(k in o.name for k in skip):o['stage']=stage

def turn(before,angle=math.pi/2):
 # Rotate newly created assembly groups about the world Z axis, keeping explode directions.
 c,s=math.cos(angle),math.sin(angle)
 for o in set(bpy.context.scene.objects)-before:
  if o.parent==R:
   o.rotation_euler.z+=angle;dx,dy,dz=o['delta'];o['delta']=[c*dx-s*dy,s*dx+c*dy,dz]

def prism(name,poly,z,thick,p,mat='steel',plane='xy'):
 n=len(poly);vs=[(a,b,z+s*thick/2) if plane=='xy' else (a,z+s*thick/2,b) for s in (-1,1) for a,b in poly]
 return mesh(name,vs,[tuple(reversed(range(n))),tuple(range(n,2*n))]+[(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)],p,mat)

def warning(p,loc,size=(.65,.34)):
 x,y,z=loc;w,h=size;box('Yellow danger label',(w,h,.006),loc,p,'yellow',.001);box('Black warning header',(w*.93,h*.18,.003),(x,y+h*.32,z+.005),p,'black',0)
 mesh('Hazard triangle',[(x-w*.41,y-h*.32,z+.008),(x-w*.11,y-h*.32,z+.008),(x-w*.26,y+h*.16,z+.008)],[(0,1,2)],p,'red',0)
 for i in range(3):box('Label text line',(w*.42,.012,.002),(x+w*.15,y-i*.04,z+.008),p,'black',0)

def straight(length=19.7,plug=False,packs=1):
 length-=2*TP  # Overall length includes both plated terminal projections (CAD: ~95-100 mm each).
 path=[(-length/2,0,0),(length/2,0,0)]
 pitch=HB+2*RAIL
 for i in range(packs):
  before=set(bpy.context.scene.objects)
  sides=tuple(s for s in (-1,1) if (s<0 and i==0) or (s>0 and i==packs-1))
  outer_outlet=plug and packs>1 and i==packs-1
  route(path,prefix=f'Pack {i+1} · ' if packs>1 else '',walls=plug,sides=sides,
        keep=(lambda v:abs(v.x)>.94 or v.z<0) if outer_outlet else None)
  if outer_outlet:
   # One accessible outlet on the exterior face of the top conductor pack.
   # The multi-pack tap-off arrangement is representative; the supplied
   # single-pack STL does not establish its electrical connection layout.
   plate=next(o for o in set(bpy.context.scene.objects)-before if o.type=='MESH' and o.name.startswith('Cover plate with folded edge rails'))
   subtract(plate,box('Outlet window cutter',(1.56,.90,.16),(0,0,HB/2+.01),plate.parent,'black',0))
   outlet=group('Plug-in outlet block','protection',(0,0,1.55),material='Moulded outlet block')
   block=box('Blue outlet block',(1.60,.96,.10),(0,0,HB/2+.07),outlet,'blue')
   for j in range(4):
    subtract(block,box('Contact access cutter',(.20,.23,.20),((j-1.5)*.34,0,HB/2+.07),outlet,'black',0))
   shutter=group('Plug-in outlet shutter','protection',(0,0,2.05),material='Formed metal shutter')
   box('Closed hinged shutter',(1.62,1.0,.03),(0,0,HB/2+.15),shutter)
   cyl('Shutter hinge',.022,.98,(-.80,0,HB/2+.15),shutter,'silver',(0,1,0))
   warning(shutter,(.1,0,HB/2+.168),(.6,.34))
  level=i-(packs-1)/2
  for o in set(bpy.context.scene.objects)-before:
   if o.parent==R:
    o.location.z+=level*pitch
    o['delta']=[o['delta'][0],o['delta'][1],o['delta'][2]+level*.065]
 # Shared middle profiles run the complete housing length. The central
 # body, narrow lateral webs and outer flanges follow L1-2 / L1-3.
 # One upper and one lower cover enclose the entire stack.
 mid=RAIL-.005
 profile=[(-.75,-.075),(-.735,-.075),(-.735,-.0075),(-.51,-.0075),
          (-.51,-mid),(.51,-mid),(.51,-.0075),(.735,-.0075),
          (.735,-.075),(.75,-.075),(.75,.075),(.735,.075),
          (.735,.0075),(.51,.0075),(.51,mid),(-.51,mid),
          (-.51,.0075),(-.735,.0075),(-.735,.075),(-.75,.075)]
 for i in range(packs-1):
  z=(i-(packs-2)/2)*pitch
  p=group(f'Intermediate housing {i+1}','enclosure',(0,(-1 if i%2==0 else 1)*3.0,(i-(packs-2)/2)*.65),desc='Shared intermediate divider, stacked along H per brochure Fig. L1-2 / L1-3. Gauge is illustrative.')
  sweep('Shared intermediate housing profile',[(x,y,z) for x,y,_ in path],profile,p,bevel=.003)
 if plug and packs==1:
  # CAD: one 160 mm outlet window centred on the 1170 mm length; bars jog out to contact jaws there.
  p=group('Plug-in outlet','protection',(0,0,1.35),material='Moulded outlet and metal shutter');box('Blue outlet block',(1.6,.96,.10),(0,0,HB/2+.07),p,'blue')
  for j in range(5):box('Contact access slot',(.10,.12,.009),((j-2)*.26,0,HB/2+.125),p,'black')
  box('Closed hinged shutter',(1.62,1.0,.03),(0,0,HB/2+.15),p);cyl('Shutter hinge',.022,.98,(-.80,0,HB/2+.15),p,'silver',(0,1,0));warning(p,(.1,0,HB/2+.168),(.6,.34))
  p=group('Outlet contact jaws','connection',(0,0,1.05),'Bars spread to the walls inside the outlet window (CAD plan section).','Plated contacts')
  for y in (-.42,-.30,.26,.34,.42):box('Contact jaw',(1.6,.03,HB-.1),(0,y,0),p,'silver',.003)

def catalogue_plugin(back=False):
 # Slide 18: 3 m overall, four outlet centres on each requested face, at
 # 450, 1050, 1650 and 2250 mm from one end. Contact arrangement is illustrative.
 length=30-2*TP;path=[(-length/2,0,0),(length/2,0,0)]
 outlets=[-15+4.5+6*i for i in range(4)]
 signs=(-1,1) if back else (1,)
 cover_parts=covers(path,'xy',HB,keep=lambda v:not (math.copysign(1,v.z) in signs and any(abs(v.x-x)<.9 for x in outlets)))
 for sign in signs:
  panel=cover_parts[sign][1]
  for x in outlets:
   z=sign*(HB/2+.07)
   subtract(panel,box('Outlet window cutter',(1.56,.90,.18),(x,0,z),panel.parent,'black',0))
   outlet=group('Plug-in outlet block','protection',(0,0,sign*1.55),desc='Representative outlet contact access at the catalogue pitch.',material='Moulded outlet block')
   block=box('Blue outlet block',(1.60,.96,.10),(x,0,z),outlet,'blue')
   for j in range(4):
    subtract(block,box('Access cutter',(.20,.23,.20),(x+(j-1.5)*.34,0,z),outlet,'black',0))
   shutter=group('Plug-in outlet shutter','protection',(0,0,sign*2.05),material='Formed metal shutter')
   box('Closed shutter',(1.62,1.0,.03),(x,0,sign*(HB/2+.15)),shutter)
   cyl('Shutter hinge',.022,.98,(x-.8,0,sign*(HB/2+.15)),shutter,'silver',(0,1,0))
   if sign>0:warning(shutter,(x+.1,0,HB/2+.168),(.6,.34))
 route(path,sides=(),walls=True)


def hood(p,loc,size):
 x,y,z=loc;l,w,h=size;plate=box('Removable hood top',(l,w,T),(x,y,z+h/2),p)
 for s in (-1,1):box('Hood side panel',(l,T,h),(x,y+s*w/2,z),p)
 for xx in (-l*.42,0,l*.42):
  for yy in (-w*.42,w*.42):bolt(p,(x+xx,y+yy,z+h/2+T/2),plate=plate)

def hood_end(p,x,w,h):
 # Close the end around the narrow busduct neck instead of leaving a hollow tunnel.
 for s in (-1,1):box('Hood end side infill',(T,(w-PACK)/2,h),(x,s*(w+PACK)/4,0),p)
 for s in (-1,1):box('Hood end upper lower infill',(T,PACK,(h-H)/2),(x,0,s*(h+H)/4),p)

def raised_housing(p,x0,x1,top,slopes,half,wall,out=.8):
 # Housing along +x with walls at +/-wall, top raised by `top` (dm) over the flat part; slopes: (start,end) 45-degree ramps.
 # Exploded, the top (p) lifts, the bottom drops by the same amount and each
 # side wall moves out by `out`, clear of the spread conductors and side channels.
 lo,hi=HB/2,HB/2+top;s0,s1=slopes;lift=p['delta'][2]*10
 bottom=group(p.name+' bottom',delta=(0,0,-lift));walls={s:group(p.name+(' near' if s<0 else ' far')+' wall',delta=(0,s*out,0)) for s in (-1,1)}
 path=([(x0,0,0),(x0+.25,0,0),(x0+.25+top,0,top)] if s0 else [(x0,0,top)])+([(x1-.25-top,0,top),(x1-.25,0,0),(x1,0,0)] if s1 else [(x1,0,top)])
 sweep('Raised housing top with edge rails',path,cover(1,HB,half),p,plane='xz',bevel=.003)
 sweep('Housing bottom with edge rails',[(x0,0,0),(x1,0,0)],cover(-1,HB+.03,half),bottom,plane='xz',bevel=.003)
 poly=[(x0,-lo),(x1,-lo)]+([(x1,lo),(x1-.25,lo),(x1-.25-top,hi)] if s1 else [(x1,hi)])+([(x0+.25+top,hi),(x0+.25,lo),(x0,lo)] if s0 else [(x0,hi)])
 for s in (-1,1):prism('Housing side wall',poly,s*wall,T,walls[s],plane='xz')
 return walls

def tee(flat=False):
 if flat:
  # CAD FWT: 150 mm wide, run 750 mm and branch 467 mm overall; plain T, no raised housing.
  a=b=2.8;run=[(-a,0,0),(a,0,0)];route(run,'xz',sides=(-1,))
  covers([(-a,0,0),(-CW,0,0)],'xz',HB,'Run left ',(1,));covers([(CW,0,0),(a,0,0)],'xz',HB,'Run right ',(1,))
  before=set(bpy.context.scene.objects)
  branch=[(0,0,CW),(0,0,b)];covers(branch,'xz',HB,'Branch ',axis=(-1,0,0))
  stem=[(0,0,0),(0,0,b)];bars(stem,'xz',HB,'Branch ')
  p=group('Branch terminal stack','connection',(0,0,1.0),material='Tin / silver plated contacts');terminal((0,0,b),(0,0,0),'xz',p,HB,end_normal(stem,'xz'))
  # The branch side covers stand on the run's upper covers at the junction:
  # pull the branch out until they clear those covers once lifted.
  shift(before,(0,0,2.0))
  return
 # CAD EWT: run 759 mm overall; branch 483 mm from run centre to cover end; junction housing
 # 160 mm between walls (260 mm over rails) raised 49 mm, ramping down 45 degrees before the branch duct.
 # The raised junction housing (1.3 dm half-width over rails) encloses the run's
 # centre; the run covers carry no fixings under it.
 a=2.85;b=4.87;run=[(-a,0,0),(a,0,0)];route(run,keep=lambda v:abs(v.x)>1.3+.15)
 # CAD EWT: between the run and 340 mm out the branch copper is one fused solid,
 # 160 mm wide between the housing walls and bar height tall, with no separate
 # bars inside; the 35 mm branch pack leaves its end face. Model it as that one
 # block (from the far side channel's web, below its lips) and start the
 # branch bars at its end face. The bar joints inside it are not in the file.
 J=3.40;stem=[(0,J,0),(0,b,0)];before=set(bpy.context.scene.objects);covers([(0,3.43,0),(0,b,0)],'xy',HB,'Branch ');bars(stem,'xy',HB,'Branch ')
 p=group('Junction assembly','insulation',desc='Fused junction block as in the supplier CAD (one solid between the housing walls); the branch bar joints inside it are not detailed in the file.',material='Insulated junction block (factory file: one solid)')
 box('Fused junction block',(1.56,J-.20,HB-.02),(0,(J+.20)/2,0),p,'epoxy',.004)
 p=group('Branch terminal stack','connection',(0,1.0,0),material='Tin / silver plated contacts');terminal((0,b,0),(0,0,0),'xy',p,HB,end_normal(stem,'xy'))
 # Pull the block and the branch out together, past the run's spread bars and
 # far side channel (0.85 dm out, lips to 0.36 dm).
 shift(before,(0,1.3,0))
 # Built along +x, then turned onto the branch. The run passes through the
 # housing's side walls, so every housing piece also slides out along the
 # branch (+x here) past the run's spread side channels: the top lifts above
 # the branch covers' screws, the bottom drops below theirs, and the walls
 # (with the branch neck end plates) move out past the branch side channels.
 before=set(bpy.context.scene.objects);p=group('Raised junction housing',delta=(0,0,1.8),desc='Junction housing measured from supplier CAD; internal joint representative.')
 walls=raised_housing(p,-.475,3.43,.49,(False,True),1.3,.8,1.1)
 for s in (-1,1):box('End plate',(T,.6,HB),(3.43,s*.5,0),walls[s])
 for x in (.3,1.3,2.3):
  for y in (-.5,.5):bolt(p,(x,y,HB/2+.49+.02))
 shift(before,(1.5,0,0))
 turn(before)

def end_cover():
 # The cap stays; the closing insert slides out of its open end.
 p=group('Folded end cap',delta=(0,0,0))
 for s in (-1,1):
  o=box('Cap face',(1.75,1.56,T),(0,0,s*H/2),p)
  for yy in (-.64,.64):
   drill(o,(.55,yy,s*H/2));bolt(p,(.55,yy,s*(H/2+T/2)),(0,0,s),.052,plate=o)
  for yy in (-.78,.78):box('Cap return lip',(1.75,T,.08),(0,yy,s*(H/2-.04)),p)
 box('Cap back',(T,1.56,H),(-.875,0,0),p);p=group('Separate closing insert','protection',(.5,0,0),material='Folded closing plate');box('Inset end plate',(T,.85,H-.05),(.68,0,0),p,'edge')
 for yy in (-.425,.425):box('Insert fold',(.14,T,H-.05),(.62,yy,0),p,'edge')

def flange(cable=False):
 # CAD FE: duct rises 180 mm above a 353 x 213 mm flange; four lugs fan out to ~80 mm pitch below,
 # the half-size earth bar turns out sideways to its own L lug.
 before=set(bpy.context.scene.objects);duct=[(0,0,.05),(0,0,1.85)];route(duct,'xz',ends=False);p=group('Upper terminal stack','connection',(0,0,1.2),material='Plated contacts');terminal((0,0,1.85),(0,0,0),'xz',p,HB,end_normal(duct,'xz'))
 p=group('Equipment mounting flange',delta=(0,0,0));o=box('Mounting flange',(2.13,3.53,.05),(0,0,0),p);subtract(o,box('throat',(HB+.05,.42,1),(0,0,0),p,'black',0))
 for x in (-.85,.85):
  # Through-bolts clamp the 5 mm flange; with the cable box they also pass
  # through its top sheet (flange underside to sheet underside: 8.6 mm).
  # Inner row clear of the duct's 150 mm cover plates and rails (heads and washers on bare flange).
  for y in (-1.45,-1.0,1.0,1.45):drill(o,(x,y,0),.05);bolt(p,(x,y,.025),r=.069,through=True,plate=o,grip=.086 if cable else .05)
 p=group('Spread drilled lugs','conductor',(0,0,0),material='Plated terminals');p['compactPack']=True
 for (u,hw),y in zip(BARS[:4],(-1.22,-.40,.40,1.18)):
  o=sweep('Fanned cable lug',[(u,0,-.03),(u,0,-.10),(y,0,-.70),(y,0,-1.75)],rect(-.75,.75,-hw-.008,hw+.008),p,'silver','xz',.004);o.rotation_euler.z=math.pi/2
 o=sweep('Earth L lug (50%)',[(.16,0,-.03),(.16,0,-.08),(1.98,0,-.08),(1.98,0,-1.75)],rect(-.75,.75,-.022,.022),p,'silver','xz',.004);o.rotation_euler.z=math.pi/2
 bpy.context.view_layer.update()
 for y in (-1.22,-.40,.40,1.18,1.98):
  for x in (-.35,.35):
   for z in (-1.50,-1.05):cyl('Lug hole',.065,.1,(x,y,z),p,'black',(0,1,0),20)
 if cable:
  # The fanned lugs are wider than the top sheet's throat: the flange, duct
  # and lugs lift out together until the lugs clear the box; the box stays.
  shift(before,(0,0,1.5))
  p=group('Cable termination box',delta=(0,0,0));box('Box base',(3.0,4.8,T),(0,0,-4.15),p)
  for s in (-1,1):box('Box side',(T,4.8,4.1),(s*1.5,0,-2.1),p)
  for s in (-1,1):
   p=group(('Front' if s<0 else 'Rear')+' removable panel',delta=(0,s*.85,0));plate=box('Removable panel',(3.0,T,4.1),(0,s*2.4,-2.1),p)
   for x in (-1.25,1.25):
    for z in (-3.85,-2.1,-.35):bolt(p,(x,s*(2.4+T/2),z),(0,s,0),plate=plate)
  p=group('Cable box top',delta=(0,0,0));o=box('Top sheet',(3.0,4.8,T),(0,0,-.05),p);subtract(o,box('throat',(HB+.05,.42,.5),(0,0,0),p,'black',0))
  for s in (-1,1):box('Neck reinforcing angle',(2.4,.04,.20),(0,s*.85,.08),p)

def wall_flange():
 for s in (-1,1):
  p=group(('Left' if s<0 else 'Right')+' split wall flange',delta=(0,s*.4,0));o=box('Split plate',(.035,1.5,3.2),(0,s*.75,0),p)
  for size,loc in [((.5,1.6,.32),(0,0,.94)),((.5,1.6,.32),(0,0,-.94)),((.5,.59,1.9),(0,0,0))]:subtract(o,box('I-cutout',size,loc,p,'black',0))
  for y,z in [(s*1.23,-1.32),(s*.33,-1.32),(s*1.23,0),(s*1.23,1.32),(s*.33,1.32)]:
   drill(o,(0,y,z),.075,.3,(1,0,0));bolt(p,(.0175,y,z),(1,0,0),.087,plate=o)

def reducer():
 # CAD RD: 770 mm overall; bottom stays flat, top steps down 40 mm on a 45-degree ramp
 # placed 350-390 mm along; reduced end carries 110 mm bars.
 lo=HB-.4;route([(-2.9,0,0),(-.55,0,0)],ends=False);route([(.25,0,-.2),(2.9,0,-.2)],h=lo,ends=False,prefix='Reduced · ')
 p=group('Sloped reducer transition',delta=(0,0,1.05))
 sweep('Sloped cover with edge rails',[(-.55,0,0),(-.35,0,0),(.05,0,-.4),(.25,0,-.4)],cover(1,HB),p,plane='xz',bevel=.003)
 p=group('Transition lower cover',delta=(0,0,-1.05));sweep('Transition lower cover',[(-.55,0,0),(.25,0,0)],cover(-1,HB),p,plane='xz',bevel=.003)
 poly=[(-.55,-.73),(.25,-.73),(.25,.33),(.05,.33),(-.35,.73),(-.55,.73)]
 for i,(u,hw) in enumerate(BARS):
  c=group('Transition '+('earth bar' if i==4 else f'conductor {i+1}'),'conductor',bar_spread(i,(0,1,0)),'Height change inside the reducer; shape representative.','Copper / aluminium core');c['compactPack']=True;prism('Stepped bar',poly,u,2*hw+.016,c,'silver' if i==4 else 'epoxy','xz')
 for path,h,last,label in [([(-2.9,0,0),(0,0,0)],HB,False,'full height'),([(0,0,-.2),(2.9,0,-.2)],lo,True,'reduced')]:
  end=path[0] if not last else path[-1];near=path[1] if not last else path[0]
  p=group('Reducer plated end · '+label,'connection',tuple((Vector(end)-Vector(near)).normalized()*1.0),material='Plated contact');terminal(end,near,'xy',p,h,end_normal(path,'xy',last))

def specialist(expansion=False):
 if expansion:
  # CAD expansion unit: 1197 mm overall; one 630 x 350 x 310 mm box with a corrugated band
  # (495-690 mm) on all four faces; bars run straight through.
  half=5.035;route([(-half,0,0),(half,0,0)],sides=());covers([(-half,0,0),(-3.15,0,0)],'xy',HB,'Left ');covers([(3.15,0,0),(half,0,0)],'xy',HB,'Right ')
  for s,(x0,x1) in [(-1,(-3.15,-1.05)),(1,(.9,3.15))]:
   p=group(('Left' if s<0 else 'Right')+' expansion box half',delta=(-s*.15,0,1.9));l=x1-x0;cx=(x0+x1)/2
   for z in (-1.5,1.5):box('Box top / bottom',(l,3.5,T),(cx,0,z),p,bevel=.03)
   for y in (-1.75,1.75):box('Box side',(l,T,3.0),(cx,y,0),p,bevel=.03)
   xe=x0 if s<0 else x1
   for y in (-1,1):box('Box end plate',(T,1.5,3.0),(xe,y*1.0,0),p)
   for z in (-1,1):box('Box end plate',(T,.5,.7),(xe,0,z*1.15),p)
   top=[o for o in p.children if o.name.startswith('Box top')]
   top=max(top,key=lambda o:o.location.z)
   for x in (cx-l*.3,cx+l*.3):
    for y in (-1.2,1.2):bolt(p,(x,y,1.5+T/2),plate=top)
  p=group('Corrugated expansion band','protection',(0,0,-1.9),'Corrugated band measured from supplier CAD; internal flexible links omitted.','Unverified flexible cover material')
  for k in range(7):
   x=-1.05+.14+k*.27
   for z in (-1.5,1.5):box('Corrugation rib',(.13,3.5,.08),(x,0,z),p,'black',.02)
   for y in (-1.75,1.75):box('Corrugation rib',(.13,.08,3.0),(x,y,0),p,'black',.02)
  return
 # CAD PTU: 1070 mm overall; 445 mm housing, 260 mm wide over rails, top raised 60 mm on
 # 45-degree ramps; bottom flush with the duct. Phase crossings are hidden and not modelled.
 half=4.4;route([(-half,0,0),(half,0,0)],sides=());covers([(-half,0,0),(-2.225,0,0)],'xy',HB,'Left ');covers([(2.225,0,0),(half,0,0)],'xy',HB,'Right ')
 p=group('Transposition housing',delta=(0,0,.8),desc='Exterior measured from supplier CAD; internal phase crossings not modelled.')
 walls=raised_housing(p,-2.225,2.225,.6,(True,True),1.3,.85,1.1)
 for s in (-1,1):
  for y in (-.55,.55):box('Housing end plate',(T,.6,HB),(s*2.225,y,0),walls[1 if y>0 else -1])
 for x in (-1.1,0,1.1):
  for y in (-.75,.75):bolt(p,(x,y,HB/2+.6+.02))

def helix(p,loc):
 c=Vector(loc);curve=bpy.data.curves.new('Helical spring','CURVE');curve.dimensions='3D';curve.bevel_depth=.022;curve.bevel_resolution=3;s=curve.splines.new('POLY');s.points.add(240)
 for i,pt in enumerate(s.points):t=i/240;pt.co=(*(c+Vector((.12*math.cos(t*20*math.pi),.12*math.sin(t*20*math.pi),.96*(t-.5)))),1)
 o=bpy.data.objects.new('Compression spring - ten turns',curve);bpy.context.collection.objects.link(o);o.parent=p;o.data.materials.append(M['gold']);bpy.ops.object.select_all(action='DESELECT');o.select_set(True);bpy.context.view_layer.objects.active=o;bpy.ops.object.convert(target='MESH')

def support(spring=False,wall=False):
 # Exploded in stages: the studs lift out of the plates; the collar halves
 # and bearing plates part sideways, clear of the conductors spreading
 # between them, and the channels drop; then the riser itself opens.
 before=set(bpy.context.scene.objects);route([(0,0,-2.2),(0,0,4.8)],'xz');shift(before,stage=2)
 p=group('Building C channels','support',(0,0,-.6),material='Structural channels by others');p['stage']=1
 for x in (-1.28,1.28):
  box('Channel web',(.055,3.5,.34),(x,0,-.35),p,'edge')
  for z in (-.52,-.18):box('Channel flange',(.36,3.5,.045),(x,0,z),p,'edge')
  if wall:
   plate=box('Wall anchor plate',(.68,.08,1.5),(x,1.78,-.82),p)
   for z in (-.40,-1.3):bolt(p,(x,1.82,z),(0,1,0),.055,plate=plate)
 angles=[]
 for s in (-1,1):
  p=group('Riser restraint collar','support',(0,s*1.0,.55),material='Folded steel; M6 × 20 screws shown');p['stage']=1
  plate=box('Clamping cheek',(H+.05,.045,1.35),(0,s*.80,.78),p);angles.append(box('Upper bearing angle',(H+.60,.40,.055),(0,s*.93,1.17 if spring else .30),p))
  for x in (-.68,.68):
   for z in (.5,1.1):bolt(p,(x,s*.8225,z),(0,s,0),plate=plate)
 plates=[]
 for s in (-1,1):p=group('Lower bearing plates','support',(0,s*1.0,-.25));p['stage']=1;plates.append(box('Cross plate',(2.65,.43,.07),(0,s*.96,.05),p))
 # Each stud clamps a cross plate (underside z=.015) to the bearing angle
 # (top face z=angle+.0275); nuts and load washers seat on those faces.
 angle=1.17 if spring else .30
 for x in (-1.04,1.04):
  for y in (-.97,.97):
   for o in plates+angles:drill(o,(x,y,o.location.z),.04,.3)
   # The stud lifts until its foot clears the bearing angle.
   p=group('Spring station' if spring else 'Fixed stud','support',(0,0,1.05 if spring else .35),material='Passivated steel');lo,hi=-.10,angle+.15;cyl('Guide stud',.035,hi-lo,(x,y,(lo+hi)/2),p)
   for z,sign in ((.015,-1),(angle+.0275,1)):rod_nut(p,(x,y,z),(0,0,sign),.08,.035,.52)
   if spring:helix(p,(x,y,.66))

def horizontal():
 route([(-9,0,0),(9,0,0)])
 for x in (-7.5,7.5):
  p=group('Horizontal support station','support',(0,0,-.5),material='M10 rods, L-channel and folded clips');box('Bearing channel',(.12,2.30,.10),(x,0,-H/2-.23),p,'edge');box('Channel leg',(.10,2.30,.25),(x+.10,0,-H/2-.32),p,'edge')
  for y in (-1.02,1.02):
   # Rod runs through the bearing channel (z -1.20 .. -1.10) with a washer
   # and nut seated on each face; it extends below the lower nut.
   lo=-H/2-.42;cyl('M10 hanger rod',.05,2.19-lo,(x,y,(2.19+lo)/2),p)
   for z,sign in ((-H/2-.28,-1),(-H/2-.18,1)):rod_nut(p,(x,y,z),(0,0,sign),.08,.05,.52)
  for y in (-.68,.68):box('Clip toe',(.36,.24,.04),(x,y,-H/2+.025),p);box('Clip downstand',(.36,.04,.16),(x,y+(.12 if y>0 else -.12),-H/2-.035),p)

def tapoff(kind='single',entry='bottom'):
 sx,sy,sz=3.5,2.5,2.3;p=group('Tap-off folded body',delta=(0,0,0));box('Rear mounting panel',(sx,sy,T),(0,0,-sz/2),p)
 for s in (-1,1):box('End sheet',(T,sy,sz),(s*sx/2,0,0),p);box('Side sheet',(sx,T,sz),(0,s*sy/2,0),p)
 p=group('Overhanging lid',delta=(0,0,.7));plate=box('Lid sheet',(sx+.12,sy+.12,.035),(0,0,sz/2+.035),p)
 for s in (-1,1):box('Lid long return',(sx+.12,.028,.09),(0,s*(sy/2+.045),sz/2-.005),p);box('Lid end return',(.028,sy+.12,.09),(s*(sx/2+.045),0,sz/2-.005),p)
 for x in (-1.1,1.1):bolt(p,(x,.78,sz/2+.0525),r=.033,plate=plate)
 warning(p,(-1.08,-.71,sz/2+.058),(.85,.46))
 sign=-1 if entry=='bottom' else 1;x=sign*(sx/2+.015);p=group('Cable entry '+entry+' plate','connection',(sign*.5,0,0),'Removable gland plate. Hole positions are project-specific.','Sheet metal');plate=box('Gland plate',(.025,sy*.74,sz*.68),(x,0,-.05),p)
 for y in (-.77,.77):
  # Short stroke: stacked tap-offs (connected system) leave ~56 mm below this plate.
  for z in (-.7,.6):bolt(p,(x+sign*.0125,y,z),(sign,0,0),.035,plate=plate,travel=.25)
 p=group('External '+kind+' control','protection',(0,-.5,.3),material='Operating handle and interface')
 if kind in ('single','double'):
  for y in ([-sy/2-.1] if kind=='single' else [-sy/2-.1,sy/2+.1]):
   # Each handle comes off its own side of the body.
   s=1 if y>0 else -1
   if s>0:p=group('External '+kind+' control','protection',(0,.5,.3),material='Operating handle and interface')
   box('Pivot plate',(.36,.06,.64),(.14,y,0),p);cyl('Pivot',.08,.09,(.14,y+s*.05,.1),p,'gold',(0,1,0));box('Long lever',(1.66,.07,.17),(.94,y+s*.07,.32),p);box('Lever return',(.10,.27,.17),(1.70,y-s*.035,.32),p)
   mesh('Red position triangle',[(-.05,y+s*.012,.12),(.36,y+s*.012,.12),(.16,y+s*.012,.66)],[(0,1,2)],p,'red',0);o=box('Lock tab',(.37,.05,.17),(-.12,y+s*.07,-.22),p);drill(o,(-.18,y+s*.07,-.22),.036,.3,(0,1,0))
 else:
  box('Switch escutcheon',(.85,.75,.055),(.37,.16,sz/2+.09),p,'black')
  if kind=='rotary':cyl('Rotary base',.25,.10,(.37,.16,sz/2+.17),p,'red');box('Red rotary grip',(.43,.14,.25),(.37,.16,sz/2+.29),p,'red',.03)
  else:
   box('Black outlet control',(.25,.18,.25),(.37,.16,sz/2+.25),p,'black');box('Display bezel',(.61,.53,.06),(-.60,-.12,sz/2+.10),p,'black');box('Display face',(.49,.37,.012),(-.60,-.08,sz/2+.139),p,'screen')
   for xx in (-.76,-.62):cyl('Display button',.031,.015,(xx,-.33,sz/2+.15),p,'red')
 p=group('Plug-in fingers and earth clips','connection',(0,0,-.8),'Contact fingers and separate earth clips from bottom-view diagram.','Plated contacts')
 for i in range(5):
  y=(i-2)*.22
  for s in (-1,1):sweep('Contact finger',[(0,y+s*.07,-1.13),(0,y+s*.07,-1.48),(0,y+s*.045,-1.64),(0,y+s*.08,-1.72)],rect(-.16,.16,-.016,.016),p,'silver','xz')
 for x in (-1.36,1.36):box('Earth clip',(.22,.4,.06),(x,0,-1.2),p,'gold');box('Earth return',(.07,.4,.35),(x,0,-1.36),p,'gold')
 p=group('Self-interlocking clamps','support',(0,0,-.3),material='Passivated clamp steel')
 for x in (-1.3,1.3):
  for y in (-.9,.9):box('Interlocking clamp',(.18,.32,.08),(x,y,-1.18),p,'gold')

def catalogue_large_tapoff():
 # Slide 20: 300 D × 350 W × 850 L mm, two outlet contact sets
 # 600 mm apart (brochure clearance diagram). Concealed breaker is illustrative.
 sx,sy,sz=8.5,3.5,3.0
 p=group('Large tap-off folded enclosure');base=box('Rear mounting plate',(sx,sy,T),(0,0,-sz/2),p)
 for edge in (-1,1):
  box('Side panel',(sx,T,sz),(0,edge*sy/2,0),p)
  box('End panel',(T,sy,sz),(edge*sx/2,0,0),p)
 for x in (-3,3):
  subtract(base,box('Contact opening cutter',(1.30,1.02,.12),(x,0,-sz/2),p,'black',0))
  contacts=group('Plug-in contact set','connection',(0,0,-.85),material='Representative plated contacts')
  for y in (-.42,-.14,.14,.42):
   for side in (-1,1):
    box('Contact jaw',(.32,.045,.48),(x,y+side*.045,-1.73),contacts,'silver',.008)
  clamp=group('Self-interlocking clamp','support',(0,0,-.35),material='Clamp steel')
  for y in (-1.3,1.3):box('Clamp',(.46,.29,.13),(x,y,-1.6),clamp,'gold')
 lid=group('Removable lid',delta=(0,0,1.2));plate=box('Lid panel',(sx+.08,sy+.08,.035),(0,0,sz/2+.0175),lid)
 for x in (-3.75,0,3.75):
  for y in (-1.45,1.45):bolt(lid,(x,y,sz/2+.035),r=.04,plate=plate)
 warning(lid,(-3,-.9,sz/2+.039),(.95,.5))
 handle=group('External breaker handle','protection',(0,-.75,.2))
 box('Handle mounting bracket',(.48,.10,.85),(0,-sy/2-.045,.55),handle)
 box('Operating lever',(2.1,.10,.2),(.8,-sy/2-.16,.67),handle)
 mesh('Position indicator',[(-.22,-sy/2-.12,.25),(.2,-sy/2-.12,.25),(0,-sy/2-.12,.67)],[(0,1,2)],handle,'red',0)
 p=group('Cable entry plate','enclosure',(-.75,0,0));plate=box('Gland plate',(.03,2.7,2.3),(-sx/2-.025,0,0),p)
 for y in (-1.18,1.18):
  for z in (-1,1):bolt(p,(-sx/2-.04,y,z),(-1,0,0),.045,plate=plate)


def joint():
 def layer(name,key,mat,w=2.9,h=1.84,kind='connection'):
  y,t=JL[key];p=group(name,kind,(0,y*JOINT_FAN,0),material=mat);o=box('Layer plate',(w,t,h),(0,y,0),p,mat)
  for x in (-.88,.88):drill(o,(x,y,0),.10,2.5,(0,1,0))  # clear of the 8.7 mm fibre tube
  return p
 # Stack per the joint drawing (144436); see joint_layout. Five blue insulators in all.
 for i in range(4):layer('Joint conductor bar '+str(i+1),f'bar {i+1}','silver',2.87,1.74)
 for i in range(3):layer('Joint phase insulator '+str(i+1),f'ins {i+1}','blue',3.02,1.93,'insulation')
 for s,k in ((-1,'A'),(1,'B')):
  layer('Joint end insulator','end '+k,'blue',3.05,1.96,'insulation');p=layer('Joint backing plate','backing '+k,'steel',3.18,1.92)
  for z in (-.69,.69):box('Pressed stiffening rib',(3.1,.12,.11),(0,JL['backing '+k][0]+s*.03,z),p)
 layer('Joint Earth Bar','earth bar','core',2.95,1.78)
 rib=JL['backing B'][0]+.09  # outer face of the stiffening ribs (both sides)
 head=rib+.055+.05;nut=-(rib+.055+.065);tail=nut-.08
 for x in (-.88,.88):
  # fixedTo names the backing plate each piece comes off (head side: +y, earth side).
  p=group('Joint bolt','connection',(0,4.0,0),material='Steel bolt');p['fixedTo']='Joint backing plate.001';cyl('Long bolt shaft',.06,head-tail,(x,(head+tail)/2,0),p,'gold',(0,1,0));cyl('Bolt hex head',.14,.10,(x,head,0),p,'gold',(0,1,0),6)
  # Tube and discs come off with the bolt and nut, before the stack opens.
  p=group('Fiber tube','insulation',(0,2.8,0),material='Fibre insulating tube');p['hardwareRole']='Fibre tube';p['fixedTo']='Joint backing plate.001';tube('Hollow fibre tube',.087,.063,2*JL['backing B'][0]+.09,(x,0,0),p,'white',(0,1,0))
  for s in (-1,1):p=group('Belleville disc','connection',(0,s*1.6,0),material='Spring steel disc');p['hardwareRole']='Belleville disc';p['fixedTo']='Joint backing plate'+('' if s<0 else '.001');tube('Annular spring disc',.26,.092,.055,(x,s*(rib+.0275),0),p,'silver',(0,1,0))
  p=group('Nylon lock nut','connection',(0,-1.8,0),material='Steel nut and nylon insert');p['fixedTo']='Joint backing plate';o=cyl('Hex nut',.13,.13,(x,nut,0),p,'gold',(0,1,0),6);drill(o,(x,nut,0),.062,.4,(0,1,0));tube('Nylon insert',.092,.062,.025,(x,nut-.076,0),p,'white',(0,1,0));p['hardwareRole']='Hex nut'

def joint_ends(before,s,h=HB):
 # The run bars of one side leave their 7.4 mm pack just outside the joint
 # stack, S-bend out over ~20 mm and finish as plated palms lying against
 # their joint bar (earth palm on the joint earth bar). Each run bar takes
 # its joint bar's explode move, so the palm stays clamped to it.
 new=set(bpy.context.scene.objects)-before
 for i,(u,hw) in enumerate(BARS):
  label='Earth bar (50%)' if i==4 else f'Conductor {i+1}'
  slot,bar=('earth palm','earth bar') if i==4 else (f'palm {i+1}',f'bar {i+1}')
  t=JL[slot][0]+JL[slot][1]/2-hw-.001  # palm 0.1 mm off its joint bar face
  delta=[0,JL[bar][0]*JOINT_FAN*.1,0]
  for o in new:
   if o.parent==R and o.get('component') and o.name.split('.')[0] in (label,f'Epoxy coating {i+1}'):o['delta']=delta
  c=next(o for o in new if o.parent==R and o.get('component') and o.name.split('.')[0]==label)
  xs=[RUN_END,RUN_END-.03,RUN_END-.13,RUN_END-.23,.06]
  cs=[Vector((s*xs[0],u,0)),Vector((s*xs[1],u,0)),Vector((s*xs[2],(u+t)/2,0)),Vector((s*xs[3],t,0)),Vector((s*xs[4],t,0))]
  prof=stadium(0,hw,h/2-.008);N=len(prof);K=len(cs);vs=[]
  for p in cs:vs.extend([p+Vector((0,x,y)) for x,y in prof])
  fs=[tuple(reversed(range(N))),tuple((K-1)*N+j for j in range(N))]
  for k in range(K-1):
   for j in range(N):fs.append((N*k+j,N*k+(j+1)%N,N*(k+1)+(j+1)%N,N*(k+1)+j))
  o=mesh('Joint palm',vs,fs,c,'silver',0)
  for x in (-.88,.88):
   if x*s>0:drill(o,(x,t,0),.10,.3,(0,1,0))
  if i!=4:
   o.data.materials.append(M['epoxy'])
   for f in o.data.polygons:
    if max(v//N for v in f.vertices)<K-1:f.material_index=1

def ip_assembly(outdoor=False):
 # Exploded in stages: fixings back out; the hoods, joint covers and run covers
 # come off; then the joint stack fans open with each run bar riding on its
 # joint bar, so every conductor stays one piece from its run into the joint.
 # The run housings stop at RUN_END, under the ends of the 3.9 dm joint covers.
 for s in (-1,1):
  before=set(bpy.context.scene.objects)
  # Keep the run covers' fixings clear of the joint cover overlap.
  route(sorted([(s*6,0,0),(s*RUN_END,0,0)]),ends=False,trim=(0,.3) if s<0 else (.3,0))
  joint_ends(before,s)
  mark=set(bpy.context.scene.objects)
  p=group('Exposed run contact','connection',(s*.5,0,0),material='Plated contact');terminal((s*6,0,0),(0,0,0),'xy',p,n=Vector((0,1,0)),spread=Vector((0,1,0)))
  # The far-end palms ride with their run bars, and each terminal guard with
  # the side channel it is folded from, so neither breaks away when exploded.
  bars={o.name.split('.')[0]:o['delta'] for o in mark-before if o.parent==R and o.get('kind')=='conductor'}
  chans={side:o['delta'] for o in mark-before for side in ('Near','Far') if o.parent==R and o.name.startswith(side+' formed side channel')}
  for o in set(bpy.context.scene.objects)-mark:
   if o.parent!=R or not o.get('component'):continue
   part=o.name.split(' · ')[-1].split('.')[0]
   if part.startswith('Bar '):o['delta']=bars['Conductor '+part.split()[1]]
   elif part.startswith('Earth palm'):o['delta']=bars['Earth bar (50%)']
   elif part=='left guard':o['delta']=chans['Near']
   elif part=='right guard':o['delta']=chans['Far']
  if outdoor:
   # The hood lifts clear of the run covers and their screws below it.
   p=group('Outdoor external cover',delta=(0,0,3.2),desc='Additional outer weather cover shown in outdoor reference.');hood(p,(s*3.08,0,.02),(6.05,2.3,H+.65))
  shift(before,stage=1,skip=('folded cover','Outdoor external cover'))
 before=set(bpy.context.scene.objects);joint();shift(before,stage=2)
 # Joint covers lift further than the run covers they overlap.
 L=2*RUN_END+.2
 p=group('Upper joint cover',delta=(0,0,1.5));plate=box('Joint cover',(L,2.10,.04),(0,0,H/2+.15),p);warning(p,(0,0,H/2+.174),(.86,.43))
 for x in (-1.5,1.5):
  for y in (-.64,.64):bolt(p,(x,y,H/2+.17),r=.045,plate=plate)
 p=group('Lower joint cover',delta=(0,0,-1.5));box('Joint underside',(L,2.10,.04),(0,0,-H/2-.12),p)
 for s in (-1,1):
  # Side covers come off first and stop just beyond the joint bolt heads
  # (+y, earth side) and lock nuts (-y) once those have backed out.
  p=group('Joint side cover',delta=(0,s*(4.15 if s>0 else 1.95),0));box('Side cover',(L,.04,H+.16),(0,s*1.04,0),p);p=group('Joint gasket','insulation',(0,s*(3.5 if s>0 else 1.65),0),material='Gasket / sealant interface')
  for z in (-H/2,H/2):box('Gasket edge',(L,.022,.033),(0,s*1.015,z),p,'black')
 if outdoor:
  p=group('External cover overlap',delta=(0,0,3.2));hood(p,(0,0,.025),(.45,2.39,H+.74))

def plug_off(before,pull=1.7):
 # A tap-off on the riser comes straight off it (-y), its plug-in fingers
 # riding along, far enough that the fingers clear the outlet and the
 # riser's spreading bars and near side channel.
 for o in set(bpy.context.scene.objects)-before:
  if o.parent==R and o.get('component') and o.name.split(' · ')[-1].startswith(('Plug-in fingers','Self-interlocking clamps')):o['delta']=[0,0,0]
 shift(before,(0,-pull,0))

def installed_tapoff():
 route([(0,0,-4.7),(0,0,4.7)],'xz')
 before=set(bpy.context.scene.objects);tapoff()
 rot=Matrix(((0,-1,0),(0,0,-1),(1,0,0)))
 for o in set(bpy.context.scene.objects)-before:
  if o.parent==R:o.rotation_euler=rot.to_euler();o.location.y=-1.66;o['delta']=list(rot@Vector(o['delta']))
 plug_off(before)
 p=group('Spare plug-in outlet','protection',(0,-.5,0),material='Moulded outlet block')
 box('Blue spare outlet',(1.3,.10,.8),(0,-.35,-3.15),p,'blue')
 for x in (-.42,-.21,0,.21,.42):box('Outlet access',( .09,.01,.35),(x,-.406,-3.15),p,'black')

def combination():
 # CAD combination: edgewise turn (200 mm leg) into a horizontal run, then a flatwise rise (280 mm).
 # Turn direction follows the supplier CAD hand (the earlier photo build was mirrored).
 first=[(-2.0,0,0),(0,0,0),(0,-1.5,0)];route(first,'xy',ends=False)
 p=group('Compound entry','connection',(-.5,0,0),material='Plated contacts');terminal((-2.0,0,0),(0,0,0),'xy',p,HB,end_normal(first,'xy',False),pack_normal(first,'xy'))
 before=set(bpy.context.scene.objects)
 rise=[(-1.5,0,0),(0,0,0),(0,0,2.8)];route(rise,'xz',prefix='Rising leg · ',ends=False)
 p=group('Compound upper exit','connection',(0,0,.5),material='Plated contacts');terminal((0,0,2.8),(0,0,0),'xz',p,HB,end_normal(rise,'xz'))
 turn(before,-math.pi/2)
 for o in set(bpy.context.scene.objects)-before:
  if o.parent==R:o.location.y=-3.0
 # The two legs' covers meet end to end at the junction: part the legs there.
 shift(before,(0,-.7,0))

def connected_system():
 # Match the supplied vertical plug-in reference: one riser, two installed
 # tap-off boxes and a third unit demonstrating alignment with an outlet.
 route([(0,0,-8.2),(0,0,8.2)],'xz',prefix='Vertical plug-in riser · ')
 rot=Matrix(((0,-1,0),(0,0,-1),(1,0,0)))
 def add_tapoff(label,z,detached=False):
  before=set(bpy.context.scene.objects);tapoff('single')
  shift=Vector((-3.7,-3.35,z)) if detached else Vector((0,-1.66,z))
  attach=Vector((3.7,1.69,0)) if detached else Vector((0,0,0))
  for o in set(bpy.context.scene.objects)-before:
   if o.parent==R:
    o.name=label+' · '+o.name;o.rotation_euler=rot.to_euler();o.location+=shift;o['delta']=list(rot@Vector(o['delta']))
    if detached:o['demoAttach']=[attach.x*.1,attach.z*.1,-attach.y*.1]
  if not detached:
   # Stacked units leave little room below each one: the gland plate stays
   # on its body there (only its screws back out).
   plate=next(o for o in set(bpy.context.scene.objects)-before if o.name.endswith('Cable entry bottom plate'))
   d0=Vector(plate['delta'])
   for o in set(bpy.context.scene.objects)-before:
    if o.parent==R and o.name.startswith(plate.name):o['delta']=list(Vector(o['delta'])-d0)
   plug_off(before)
 add_tapoff('Upper installed tap-off',3.45)
 add_tapoff('Lower installed tap-off',-.65)
 add_tapoff('Demonstration tap-off',-5.05,True)
 p=group('Plug-in outlets and location guides','protection',(0,-.71,0),'Moulded outlets and guide ports align each tap-off before contact engagement.','Moulded insulating outlet blocks')
 for z in (3.45,-.65,-5.05):
  box('Blue plug-in outlet',(1.18,.12,.72),(0,-.88,z),p,'blue')
  for x in (-.37,-.12,.12,.37):box('Outlet access',(.10,.025,.30),(x,-.955,z),p,'black')
  box('Location guide port',(.42,.34,.42),(0,-1.02,z-.67),p,'edge')
 p=group('Riser mounting spine','support',(0,.9,0),'Vertical support spine shown behind the plug-in busduct.','Galvanised support steel')
 for x in (-1.02,1.02):box('Continuous rear rail',(.08,.14,15.6),(x,.72,0),p,'edge')
 for z in (-6.8,-2.7,1.4,5.5):box('Rear cross tie',(2.12,.18,.12),(0,.72,z),p,'edge')

def building_system():
 # Slide 13 is a topology illustration. Equipment footprints and distances are
 # representative; busduct cross sections use the same factory-derived profile.
 # The incoming route is transformer -> main board -> tee -> two risers;
 # the left riser is supplied through a cable tray and end feed cable box.
 def equipment(name,center,size,material='steel'):
  p=group(name,'protection',(0,0,1.5),material='Equipment enclosure · application illustration')
  box(name,size,center,p,material)
  return p

 def duct(name,path,plane='xy'):
  # Keep installed fittings and straight lengths as individually selectable
  # application components, with the conductor sandwich inside their covers.
  p=group(name,'enclosure',(0,0,.55),material='MEGADUCT sandwich busduct')
  for sign in (-1,1):sweep('Folded cover',path,cover(sign,HB),p,plane=plane,bevel=.003)
  for u,hw in BARS:
   sweep('Insulated conductor',path,stadium(u,hw+.008,HB/2),p,'epoxy',plane,0)
  for u,sgn in ((-.19,-1),(.19,1)):
   sweep('Formed side channel',path,rect(u-.006,u+.006,-HB/2,HB/2),p,'steel',plane,.002)
  return p

 def slab(name,x,y,z,w=6,d=6):
  p=group(name,'support',(0,0,-.35),material='Building structure · conceptual')
  # Four strips leave the riser penetration unobstructed.
  hole=2.4
  for side in (-1,1):
   box('Floor slab',((w-hole)/2,d,.32),(x+side*(w+hole)/4,y,z),p,'edge')
   box('Floor slab',(hole,(d-hole)/2,.32),(x,y+side*(d+hole)/4,z),p,'edge')

 def riser_support(name,x,y,z,spring=False):
  p=group(name,'support',(0,0,.4),material='C-channel and bearing assembly')
  for side in (-1,1):
   box('Cross channel',(3.0,.24,.22),(x,y+side*1.02,z+.26),p,'steel')
   for xx in (-1,1):
    if spring:
     c=Vector((x+xx*1.09,y+side*1.02,z+.58))
     curve=bpy.data.curves.new('Coil','CURVE');curve.dimensions='3D';curve.bevel_depth=.035;curve.bevel_resolution=1
     sp=curve.splines.new('POLY');sp.points.add(80)
     for j,pt in enumerate(sp.points):
      t=j/80;pt.co=(*(c+Vector((.11*math.cos(t*math.tau*6),.11*math.sin(t*math.tau*6),.48*(t-.5)))),1)
     o=bpy.data.objects.new('Spring',curve);bpy.context.collection.objects.link(o);o.parent=p;o.data.materials.append(M['gold'])
     bpy.ops.object.select_all(action='DESELECT');o.select_set(True);bpy.context.view_layer.objects.active=o;bpy.ops.object.convert(target='MESH')
    else:cyl('Fixed stud',.06,.48,(x+xx*1.09,y+side*1.02,z+.49),p,'gold')

 def joint_cover(name,x,y,z,vertical=False):
  p=group(name,'connection',(0,-.65,0),material='Joint cover and joint pack')
  if vertical:
   for side in (-1,1):box('Joint side cover',(.12,1.8,1.9),(x+side*.88,y,z),p)
  else:
   for side in (-1,1):box('Joint side cover',(1.9,1.8,.12),(x,y,z+side*.88),p)
  return p

 def tap_box(name,x,y,z):
  p=equipment(name,(x,y-1.92,z),(2.5,2.2,3.5))
  box('Plug-in outlet',(1.25,.14,.82),(x,y-.83,z),p,'blue')
  box('Interlocking clamp',(.28,.32,.10),(x+1.12,y-.9,z+1.4),p,'gold')
  box('Control handle',(.2,.15,1.15),(x+1.18,y-2.9,z+.3),p,'edge')
  box('Position indicator',(.22,.08,.25),(x+1.18,y-3,z+.4),p,'red')

 # Switchboard and transformer flank a wall; incoming busway crosses the opening.
 board=equipment('Main switchboard',(10,-10,-.4),(12,4,5.8),'edge')
 for x in (6,10,14):
  box('Switchboard door',(3.7,.12,5.0),(x,-12.05,-.4),board,'steel')
  box('Door handle',(.14,.18,.85),(x+1.35,-12.15,-.5),board,'black')
 tr=equipment('Transformer',(25,1,-.6),(7.0,5.6,5.4),'edge')
 for x in range(22,29):box('Cooling fin',(.17,6.1,4.4),(x,1,-.6),tr,'steel')
 equipment('Transformer flange end',(25,1,2.6),(2.6,2.2,1.0))
 wall=group('Wall penetration','support',(0,.4,0),material='Building partition')
 for z,h in ((.8,3.6),(7.5,4.0)):box('Wall panel',(.32,13,h),(19,1,z),wall,'edge')
 for y in (-2.8,4.8):box('Wall opening jamb',(.32,5.6,2.9),(19,y,4.4),wall,'edge')
 duct('Transformer feeder and edgewise elbow',[(25,1,4.4),(10,1,4.4),(10,-10,4.4)])
 duct('Flange end into main switchboard',[(10,-10,2.5),(10,-10,4.4)],'xz')
 duct('Transformer termination',[(25,1,3.1),(25,1,4.4)],'xz')
 # Distribution leaves the board at a separate output and meets a tee.
 duct('Outgoing flange end',[(6,-10,2.5),(6,-10,6.8)],'xz')
 duct('Main feeder with edgewise elbow',[(6,-10,6.8),(6,-3,6.8),(0,-3,6.8)])
 p=group('Tee junction housing','connection',(0,0,.8),desc='Junction at the centre riser and right-hand feeder.',material='MEGADUCT formed housing')
 box('Raised tee cover',(2.6,2.6,.08),(0,-3,7.73),p)
 duct('Feeder to right riser',[(0,-3,6.8),(0,9,6.8),(10.7,9,6.8)])
 joint_cover('Main feeder joint',6,-6.8,6.8)
 # The centre branch rises at the tee, the left and right branches serve distinct loads.
 for x,y,label,top in ((-13,-3,'Chiller',30),(0,-3,'Central',36),(13,9,'Sub switchboard',28)):
  if x==-13:
   duct(label+' cable-fed riser',[(x,y,6.7),(x,y,top)],'xz')
  elif x==13:
   duct('Right flatwise elbow',[(10.7,y,6.8),(13,y,6.8),(13,y,9.1)],'xz')
   duct(label+' riser',[(x,y,9.1),(x,y,top)],'xz')
  else:duct(label+' riser',[(x,y,6.8),(x,y,top)],'xz')
  for z in (12,22):
   slab(label+' floor slab',x,y,z)
   riser_support(label+(' fixed support' if z==12 else ' spring hanger'),x,y,z,z!=12)
  joint_cover(label+' riser joint',x,y,17,True)
  for z in (16,25):
   tap_box(label+' tap-off unit',x,y,z)
  if x!=13:
   p=group(label+' end cover','protection',(0,0,.6),material='Folded steel end cover')
   box('End plate',(1.84,1.5,.10),(x,y,top+.05),p)
 # Chiller and downstream sub-board are distinct illustrative loads.
 slab('Chiller platform',-13,-9,22,8,8)
 ch=equipment('Chiller',(-13,-9,24.0),(6,4,3.6),'edge')
 for side in (-1,1):cyl('Chiller cylinder',1.05,4.6,(-13+side*1.65,-9,24),ch,'silver',(0,1,0))
 duct('Chiller branch',[(-13,-3,25),(-13,-9,25)])
 slab('Sub switchboard platform',13,15,22,7,7)
 equipment('Sub switchboard',(13,15,25),(5,3.5,5.7),'edge')
 duct('Sub switchboard feeder',[(13,9,28),(13,15,28)])
 # Slide 13 shows a cable-tray fed end-box branch as well.
 equipment('End feed cable box',(-13,-3,5.2),(2.6,2.4,3.0))
 p=group('Cable tray','support',(0,0,-.5),material='Cable tray by others')
 box('Tray channel',(19,.8,.14),(-3.5,-10,4.0),p,'gold')
 for side in (-1,1):
  box('Raised tray rail',(19,.07,.26),(-3.5,-10+side*.39,4.13),p,'gold')
  box('Raised tray rail',(.07,7,.26),(-13+side*.39,-6.5,4.13),p,'gold')
 for phase in range(4):
  y=-10+(phase-1.5)*.13;x=-13+(phase-1.5)*.13
  path=[(6,y,4.22),(x,y,4.22),(x,-3,4.22)]
  sweep('Cable in tray',path,stadium(0,.047,.047),p,'black','xy',0)
 box('Tray channel',(.8,7,.14),(-13,-6.5,4.0),p,'gold')
 for x in range(-12,6):box('Tray rung',(.07,.82,.13),(x,-10,4.12),p,'gold')
 for x,y,z in ((15,1,4.4),(10,-4,4.4),(6,-6,6.8),(0,4,6.8),(7,9,6.8)):
  p=group('Horizontal support','support',(0,0,-.55),material='M10 hanger rods and bearing channel')
  box('Bearing channel',(.22,2.5,.18),(x,y,z-1.03),p,'steel')
  for side in (-1,1):cyl('Hanger rod',.05,2.6,(x,y+side*1.08,z+.3),p,'gold')


CAT=[]
CAD_SRC='From LINKK\'s factory 3D files (RD Assembly folder, 1 Jul 2026)'
CAD_DIMS={
'feeder':([1970,183,150],[('Section W × H','150 × 183 mm'),('Conductor height','150 mm'),('Bar pack','38 mm · 3P4W+50%'),('Terminal projection','≈ 95 mm each end')]),
'plug-in-feeder':([1170,184,152],[('Section W × H','152 × 184 mm'),('Outlet window','160 mm, centred'),('Enclosure side walls','100 mm apart')]),
'edgewise-elbow':([370,183,370],[('Leg, bend centre to cover end','200 mm'),('Section W × H','150 × 183 mm')]),
'edgewise-offset':([592,183,461],[('Offset','310 mm'),('Legs, bend centre to cover end','200 mm')]),
'edgewise-tee':([759,233,657],[('Run overall','759 mm'),('Branch, run centre to cover end','483 mm'),('Junction housing','260 mm wide over rails'),('Housing raised by','49 mm')]),
'flatwise-elbow':([467,467,150],[('Leg, bend centre to cover end','280 mm'),('Section W × H','150 × 183 mm')]),
'flatwise-offset':([750,483,150],[('Offset','300 mm'),('Legs, bend centre to cover end','280 mm')]),
'flatwise-tee':([750,467,150],[('Run overall','750 mm'),('Branch, run centre to cover end','280 mm')]),
'flange-end':([213,456,377],[('Mounting flange','353 × 213 mm'),('Duct above flange','180 mm'),('Lug pitch','≈ 80 mm')]),
'combination-elbow':([370,467,467],[('Edgewise leg','200 mm'),('Horizontal run to rise','300 mm'),('Flatwise rise','280 mm')]),
'reducer':([770,183,150],[('Full section height','183 mm'),('Reduced section height','143 mm'),('Step','40 mm on a 45° ramp'),('Ramp position','350–390 mm from full end')]),
'transposition':([1070,244,260],[('Housing length','445 mm'),('Housing width','260 mm over rails'),('Housing raised by','60 mm')]),
'expansion':([1197,313,357],[('Box','630 × 350 × 310 mm'),('Corrugated band','195 mm')]),
}
CAD_SLUGS={'feeder','plug-in-feeder','edgewise-elbow','edgewise-offset','edgewise-tee','flatwise-elbow','flatwise-offset','flatwise-tee','flange-end','combination-elbow','reducer','transposition','expansion'}
def item(slug,name,photo,fn,facts,variants=[],label='Reference assembly'):CAT.append(dict(slug=slug,name=name,photo=photo,fn=fn,facts=facts,variants=variants,label=label))
item('feeder','Feeder','144637',straight,['CAD section 150 × 183 mm; cover rails, open bar pack','1970 mm overall incl. terminals (supplier CAD)','3P4W+50%: four bars plus half-size earth'],[('standard','3000 mm standard length',lambda:straight(30),'144637'),('double-pack','Double pack · L1-2',lambda:straight(packs=2),'144709'),('triple-pack','Triple pack · L1-3',lambda:straight(packs=3),'144709')])
item('plug-in-feeder','Plug-In Busduct','144637',lambda:straight(11.7,True),['1170 mm overall (supplier CAD)','Enclosed side walls; one 160 mm outlet window','Catalogue: 3000 mm standard; 900 mm minimum'],[('double-pack','Double pack · L1-2',lambda:straight(11.7,True,2),'144709'),('triple-pack','Triple pack · L1-3',lambda:straight(11.7,True,3),'144709'),('standard-front','3000 mm · four front outlets',catalogue_plugin,'ppt-standard'),('standard-both','3000 mm · eight front / back outlets',lambda:catalogue_plugin(True),'ppt-standard')])
item('edgewise-elbow','Edgewise Elbow','145020',lambda:route([(-2.0,0,0),(0,0,0),(0,2.0,0)]),['Horizontal L profile','370 × 370 mm overall (supplier CAD)','200 mm legs from bend centre to cover end'])
item('edgewise-offset','Edgewise Offset','145053',lambda:route([(-2.01,0,0),(0,0,0),(0,3.1,0),(2.01,3.1,0)]),['Horizontal Z profile','310 mm offset; 592 mm overall (supplier CAD)'])
item('edgewise-tee','Edgewise Tee','145024',tee,['Horizontal T branch; 759 × 658 mm overall','Raised junction housing 260 mm over rails','Measured from supplier CAD'])
item('flatwise-elbow','Flatwise Elbow','144835',lambda:route([(-2.8,0,0),(0,0,0),(0,0,2.8)],'xz'),['Vertical L profile','467 × 467 mm overall (supplier CAD)'])
item('flatwise-offset','Flatwise Offset','144845',lambda:route([(-2.8,0,0),(0,0,0),(0,0,3.0),(2.8,0,3.0)],'xz'),['Vertical Z profile','300 mm offset; 750 mm overall (supplier CAD)'])
item('flatwise-tee','Flatwise Tee','144849',lambda:tee(True),['Vertical T branch','750 × 467 mm overall (supplier CAD)'])
item('flange-end','Flange End','144740',flange,['353 × 213 mm mounting flange','Lugs fanned to ~80 mm pitch; earth L lug','Measured from supplier CAD'])
item('end-feed-box','End Feed Cable Box','144825',lambda:flange(True),['Hollow termination enclosure','Flanged neck; removable bolted panels'])
item('end-cover','End Cover','144940',end_cover,['Folded cap with separate insert','156 × 175 mm cover plan; variable height'])
item('combination-elbow','Combination Elbow','144930',combination,['Edgewise turn followed by flatwise rise','370 × 467 × 467 mm overall (supplier CAD)'])
item('reducer','Reducer','145120',reducer,['Top steps down 40 mm on a 45° ramp; flat bottom','770 mm overall (supplier CAD)'])
item('transposition','Phase Transposition Unit','145038',specialist,['1070 mm overall (supplier CAD)','445 mm housing raised 60 mm; 260 mm wide','Internal phase crossings not modelled'])
item('expansion','Expansion Unit','145132',lambda:specialist(True),['1197 mm overall (supplier CAD)','630 × 350 × 310 mm box with corrugated band','Hidden flexible links omitted'])
item('tap-off','Tap-Off Unit','144450',tapoff,['External handle; hollow body and overhanging lid','Plug-in fingers, earth clips and clamps','Double handle specified above 300 A'],[('double-bottom','Double handle · bottom entry',lambda:tapoff('double'),'144450'),('single-top','Single handle · top entry',lambda:tapoff('single','top'),'144457'),('double-top','Double handle · top entry',lambda:tapoff('double','top'),'144457'),('rotary-bottom','Rotary · bottom entry',lambda:tapoff('rotary'),'144515'),('rotary-top','Rotary · top entry',lambda:tapoff('rotary','top'),'144518'),('outlet-bottom','Outlet · bottom entry',lambda:tapoff('outlet'),'144522'),('outlet-top','Outlet · top entry',lambda:tapoff('outlet','top'),'144525')])
CAT[-1]['variants'].append(('installed','Installed on vertical plug-in busduct',installed_tapoff,'145253'))
CAT[-1]['variants'].append(('large','500–800 A · double plug-in outlet',catalogue_large_tapoff,'ppt-tap-off'))
item('horizontal-support','Horizontal Support','145306',horizontal,['M10 rods; L-channel and flange clips','1500 mm support spacing'])
item('fixed-support','Vertical Fixed Support','145321',support,['Riser restraint and fixed bearing plates','C-channels supplied by others'],[('wall','Wall-mounted',lambda:support(wall=True),'145321')])
item('spring-support','Vertical Spring Hanger','145432',lambda:support(True),['Four helical compression springs','Guide rods, washers and bearing plates'],[('wall','Wall-mounted',lambda:support(True,True),'145500')])
item('joint','Joint Assembly','144436',joint,['Two insulated bolt axes','Nine named component types from the drawing','Blue phase and end insulators'])
item('wall-flange','Wall Flange','145002',wall_flange,['Two halves; I-shaped cut-out','300 mm overall width; height varies by section'])
item('indoor-joint','Indoor Joint Covers','144538',ip_assembly,['Top, bottom and side joint covers','Gasket interfaces','IP54–IP66 drawing; IP42 omits side cover'])
item('outdoor-cover','Outdoor External Cover','144553',lambda:ip_assembly(True),['Additional exterior weather shell','Overlap at joint','Outdoor IP66 reference construction'])
item('connected-system','Connected System Animation','145253',connected_system,['Vertical plug-in riser matched to the supplied reference','Two installed tap-off units plus one guided connection demonstration','Moving pulses show distribution direction, not literal AC electron motion'],variants=[('building','Complete building distribution · slide 13',building_system,'ppt-system')],label='Animated plug-in application sequence')

def render(slug):
 scene=bpy.context.scene;scene.render.engine='CYCLES';scene.cycles.samples=16;scene.cycles.use_denoising=True;bpy.context.view_layer.update()
 vs=[o.matrix_world@Vector(c) for o in scene.objects if o.type=='MESH' for c in o.bound_box];lo=Vector(tuple(min(v[i] for v in vs) for i in range(3)));hi=Vector(tuple(max(v[i] for v in vs) for i in range(3)));center=(lo+hi)/2;span=max(hi-lo)
 bpy.ops.object.camera_add();cam=bpy.context.object;scene.camera=cam;cam.location=center+Vector((-1.35,-1.9,1.15)).normalized()*span*2.7;cam.rotation_euler=(center-cam.location).to_track_quat('-Z','Y').to_euler();cam.data.type='ORTHO'
 inv=cam.rotation_euler.to_quaternion().inverted();projected=[inv@(v-center) for v in vs];pw=max(v.x for v in projected)-min(v.x for v in projected);ph=max(v.y for v in projected)-min(v.y for v in projected);cam.data.ortho_scale=max(pw,ph*720/560)*1.18
 for pos,power,size in [((-1,-1,2),80,2),((1,1,1),60,1.5),((0,-2,.5),30,1.5)]:
  bpy.ops.object.light_add(type='AREA',location=center+Vector(pos)*span);o=bpy.context.object;o.data.energy=power*span*span;o.data.shape='DISK';o.data.size=size*span;o.rotation_euler=(center-o.location).to_track_quat('-Z','Y').to_euler()
 scene.world.color=(.45,.45,.45);scene.view_settings.view_transform='AgX';scene.render.resolution_x=720;scene.render.resolution_y=560;scene.render.resolution_percentage=100;scene.render.image_settings.file_format='PNG';scene.render.filepath=str(RENDERS/(slug+'.png'));bpy.ops.render.render(write_still=True)

manifest=[]
for product in CAT:
 entry={k:v for k,v in product.items() if k not in ('fn','variants','label')};entry['variants']=[]
 if product['slug'] in CAD_DIMS:size,key=CAD_DIMS[product['slug']];entry['cad']=dict(size=size,key=[dict(label=a,value=b) for a,b in key],source=CAD_SRC)
 for key,label,fn,photo in [('', product['label'],product['fn'],product['photo'])]+product['variants']:
  slug=product['slug']+('-'+key if key else '');entry['variants'].append(dict(key=key,label=label,file=slug+'.glb',blend=slug+'.blend',photo=photo+'.jpg',render=slug+'.png'))
  if not photo.startswith('ppt-'):shutil.copy2(Path('/Users/crave/Downloads/Megaduct images')/('IMG20260917'+photo+'.jpg'),REFS/(photo+'.jpg'))
  if ARGS.only and slug not in ARGS.only.split(','):continue
  clear();fn();tap_holes();scene=bpy.context.scene;scene['source']=('LINKK Busway presentation, '+photo) if photo.startswith('ppt-') else 'IMG20260917'+photo+'.jpg';scene['accuracy']='Brochure L1-2/L1-3 representative cross section; outlet layout illustrative' if key in ('double-pack','triple-pack') else CAD_NOTE if product['slug'] in CAD_SLUGS else 'Photo reconstruction; unlabelled dimensions estimated; not manufacturing CAD';R['source']=scene['source'];R['product']=product['name']
  bpy.ops.object.select_all(action='DESELECT');R.select_set(True);bpy.context.view_layer.objects.active=R;bpy.context.preferences.filepaths.save_version=0
  bpy.ops.wm.save_as_mainfile(filepath=str(BLENDS/(slug+'.blend')))
  bpy.ops.export_scene.gltf(filepath=str(OUT/(slug+'.glb')),export_format='GLB',export_extras=True,export_apply=True,export_cameras=False,export_lights=False)
  if ARGS.render:render(slug)
  print('REBUILT '+slug,flush=True)
 manifest.append(entry)
(OUT/'catalog.json').write_text(json.dumps(manifest,indent=2))
print('Catalogue families:',len(manifest))
