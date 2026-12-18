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
SHEETS=[(-.160,'Near'),(.190,'Far')]  # 1.2 mm side insulation sheets (CAD), lateral centres
PALMS=[-.285,-.095,.095,.285,.445]  # spread terminal centres at the joint face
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

def bolt(p,loc,axis=(0,0,1),r=.029):
 a=Vector(axis);v=Vector(loc);cyl('Hex fixing',r,.024,v+a*.014,p,'gold',axis,6);tube('Captive washer',r*1.23,r*.45,.006,v,p,'silver',axis)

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

def terminal(end,neighbor,plane,p,h=HB,n=None):
 # Bars leave the 38 mm pack, fan out over ~30 mm and finish as flat plated palms (~19 mm pitch).
 end=Vector(end);d=(end-Vector(neighbor)).normalized()
 if n is None:n=Vector((-d.y,d.x,0)) if plane=='xy' else Vector((0,1,0))
 n=Vector(n).normalized();b=d.cross(n).normalized();hh=h/2-.02
 for i,((u,hw),palm) in enumerate(zip(BARS,PALMS)):
  # CAD (plan section): bars run straight ~9 mm past the housing, S-bend out over ~20 mm, then straight palms.
  cs=[end+n*u,end+d*.09+n*u,end+d*.19+n*(u+palm)/2,end+d*.29+n*palm,end+d*(TP-.05)+n*palm];vs=[];K=len(cs)
  prof=stadium(0,hw,h/2);N=len(prof)  # CAD palms: 6 mm (earth 3 mm) plates, full 150 mm height, rounded edges
  for c in cs:vs.extend([c+n*x+b*y for x,y in prof])
  fs=[tuple(reversed(range(N))),tuple((K-1)*N+j for j in range(N))]
  for k in range(K-1):
   for j in range(N):fs.append((N*k+j,N*k+(j+1)%N,N*(k+1)+(j+1)%N,N*(k+1)+j))
  mesh(('Earth palm (50%)' if i==4 else f'Bar {i+1} plated palm'),vs,fs,p,'silver',0)
 # CAD: 1.5 mm side guards start 4.5 mm inside the housing and fold back in to the bar pack there.
 for g,ret in ((-.43,-.17),(.48,.21)):
  obox('Terminal side guard',end+d*(TP-.045)/2+n*g,(d,n,b),((TP+.045)/2,.0075,h/2+RAIL),p,'steel')
  obox('Terminal guard return',end-d*.045+n*(g+ret)/2,(d,n,b),(.0075,abs(g-ret)/2,h/2+RAIL),p,'steel')

def covers(path,plane,h,prefix='',sides=(1,-1),half=CW,bolts=True,axis=(0,0,1)):
 out={}
 for s in sides:
  g=group(prefix+('Upper' if s>0 else 'Lower')+' folded cover',delta=tuple(.8*s*c for c in axis));out[s]=g
  sweep('Cover plate with folded edge rails',path,cover(s,h,half),g,plane=plane,bevel=.003)
  for lo,hi in ((-.34,-.166),(.196,.35)):sweep('Insulating strip',path,[(a,b*s) for a,b in rect(lo,hi,h/2-.007,h/2+.005)],g,'black',plane,0)  # CAD: 1.2 mm pads beside the bar pack only
  for lo,hi in ((-.185,-.154),(.184,.215)):sweep('Pad fillet over side sheet',path,[(a,b*s) for a,b in rect(lo,hi,h/2-.022,h/2-.007)],g,'black',plane,0)  # CAD: side sheets curl out into the pads
 if not bolts:return out
 ps,_=frames(path,plane)
 for a,b in zip(ps,ps[1:]):
  d=(b-a).normalized();length=(b-a).length;n=Vector((-d.y,d.x,0)) if plane=='xy' else Vector((0,1,0));up=Vector((0,0,1)) if plane=='xy' else d.cross(n)
  for t in [.20,length-.20]+([length/2] if length>3 else []):
   if not 0<t<length:continue
   for side in (-1,1):
    for s,g in out.items():bolt(g,a+d*t+n*side*.25+up*s*(h/2+.02),up*s,.022)
 return out

def bars(path,plane,h,prefix=''):
 for i,(u,hw) in enumerate(BARS):
  earth=i==4;c=group(prefix+('Earth bar (50%)' if earth else f'Conductor {i+1}'),'conductor',(0,(i-2)*.25,0),'3P4W+50% arrangement per supplier CAD; phase order not stated.','Copper / aluminium core')
  sweep('Conductor core',path,stadium(u,hw,h/2-.003),c,'core',plane,0)  # CAD: coated bars reach the cover plate (75.5 mm)
  e=group(prefix+('Earth bar coating' if earth else f'Epoxy coating {i+1}'),'insulation',(0,(i-2)*.34,.28),material='Thin epoxy coating');coat(path,u,h+.01,e,plane,EARTH_SLOT if earth else hw)
 for u,side in SHEETS:
  g=group(prefix+side+' side insulation sheet','insulation',(0,1.0 if u>0 else -1.0,0),'1.2 mm insulating sheet along the bar pack (supplier CAD).','Insulating sheet')
  sweep('Side insulation sheet',path,rect(u-.006,u+.006,-h/2+.022,h/2-.022),g,'epoxy',plane,0)

def route(path,plane='xy',prefix='',h=HB,ends=True,conductors=True,sides=(1,-1),walls=False):
 covers(path,plane,h,prefix,sides)
 if walls:
  for s in (-1,1):
   p=group(prefix+('Near' if s<0 else 'Far')+' enclosure side wall',delta=(0,s*.85,0));sweep('Plug-in enclosure side wall',path,rect(s*.5-.01,s*.5+.01,-h/2,h/2),p,plane=plane)
 if conductors:bars(path,plane,h,prefix)
 if ends:
  for end,near,last,label in [(path[0],path[1],False,'A'),(path[-1],path[-2],True,'B')]:
   p=group(prefix+'Terminal stack '+label,'connection',tuple((Vector(end)-Vector(near)).normalized()*1.0),material='Tin / silver plated contacts');terminal(end,near,plane,p,h,end_normal(path,plane,last))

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
 for i in range(packs):
  before=set(bpy.context.scene.objects);route([(-length/2,0,0),(length/2,0,0)],prefix=f'Pack {i+1} · ' if packs>1 else '',walls=plug)
  for o in set(bpy.context.scene.objects)-before:
   if o.parent==R:o.location.y+=(i-(packs-1)/2)*1.50
 if plug:
  # CAD: one 160 mm outlet window centred on the 1170 mm length; bars jog out to contact jaws there.
  p=group('Plug-in outlet','protection',(0,0,1.35),material='Moulded outlet and metal shutter');box('Blue outlet block',(1.6,.96,.10),(0,0,HB/2+.07),p,'blue')
  for j in range(5):box('Contact access slot',(.10,.12,.009),((j-2)*.26,0,HB/2+.125),p,'black')
  box('Closed hinged shutter',(1.62,1.0,.03),(0,0,HB/2+.15),p);cyl('Shutter hinge',.022,.98,(-.80,0,HB/2+.15),p,'silver',(0,1,0));warning(p,(.1,0,HB/2+.168),(.6,.34))
  p=group('Outlet contact jaws','connection',(0,0,1.05),'Bars spread to the walls inside the outlet window (CAD plan section).','Plated contacts')
  for y in (-.42,-.30,.26,.34,.42):box('Contact jaw',(1.6,.03,HB-.1),(0,y,0),p,'silver',.003)

def hood(p,loc,size):
 x,y,z=loc;l,w,h=size;box('Removable hood top',(l,w,T),(x,y,z+h/2),p)
 for s in (-1,1):box('Hood side panel',(l,T,h),(x,y+s*w/2,z),p)
 for xx in (-l*.42,0,l*.42):
  for yy in (-w*.42,w*.42):bolt(p,(x+xx,y+yy,z+h/2+.02))

def hood_end(p,x,w,h):
 # Close the end around the narrow busduct neck instead of leaving a hollow tunnel.
 for s in (-1,1):box('Hood end side infill',(T,(w-PACK)/2,h),(x,s*(w+PACK)/4,0),p)
 for s in (-1,1):box('Hood end upper lower infill',(T,PACK,(h-H)/2),(x,0,s*(h+H)/4),p)

def raised_housing(p,x0,x1,top,slopes,half,wall):
 # Housing along +x with walls at +/-wall, top raised by `top` (dm) over the flat part; slopes: (start,end) 45-degree ramps.
 lo,hi=HB/2,HB/2+top;s0,s1=slopes
 path=([(x0,0,0),(x0+.25,0,0),(x0+.25+top,0,top)] if s0 else [(x0,0,top)])+([(x1-.25-top,0,top),(x1-.25,0,0),(x1,0,0)] if s1 else [(x1,0,top)])
 sweep('Raised housing top with edge rails',path,cover(1,HB,half),p,plane='xz',bevel=.003)
 sweep('Housing bottom with edge rails',[(x0,0,0),(x1,0,0)],cover(-1,HB+.03,half),p,plane='xz',bevel=.003)
 poly=[(x0,-lo),(x1,-lo)]+([(x1,lo),(x1-.25,lo),(x1-.25-top,hi)] if s1 else [(x1,hi)])+([(x0+.25+top,hi),(x0+.25,lo),(x0,lo)] if s0 else [(x0,hi)])
 for s in (-1,1):prism('Housing side wall',poly,s*wall,T,p,plane='xz')

def tee(flat=False):
 if flat:
  # CAD FWT: 150 mm wide, run 750 mm and branch 467 mm overall; plain T, no raised housing.
  a=b=2.8;run=[(-a,0,0),(a,0,0)];route(run,'xz',sides=(-1,))
  covers([(-a,0,0),(-CW,0,0)],'xz',HB,'Run left ',(1,));covers([(CW,0,0),(a,0,0)],'xz',HB,'Run right ',(1,))
  branch=[(0,0,CW),(0,0,b)];covers(branch,'xz',HB,'Branch ',axis=(-1,0,0))
  stem=[(0,0,0),(0,0,b)];bars(stem,'xz',HB,'Branch ')
  p=group('Branch terminal stack','connection',(0,0,1.0),material='Tin / silver plated contacts');terminal((0,0,b),(0,0,0),'xz',p,HB,end_normal(stem,'xz'))
  return
 # CAD EWT: run 759 mm overall; branch 483 mm from run centre to cover end; junction housing
 # 160 mm between walls (260 mm over rails) raised 49 mm, ramping down 45 degrees before the branch duct.
 a=2.85;b=4.87;run=[(-a,0,0),(a,0,0)];route(run)
 stem=[(0,0,0),(0,b,0)];covers([(0,3.43,0),(0,b,0)],'xy',HB,'Branch ');bars(stem,'xy',HB,'Branch ')
 p=group('Branch terminal stack','connection',(0,1.0,0),material='Tin / silver plated contacts');terminal((0,b,0),(0,0,0),'xy',p,HB,end_normal(stem,'xy'))
 before=set(bpy.context.scene.objects);p=group('Raised junction housing',delta=(0,0,1.0),desc='Junction housing measured from supplier CAD; internal joint representative.')
 raised_housing(p,-.475,3.43,.49,(False,True),1.3,.8)
 for x in (.3,1.3,2.3):
  for y in (-.5,.5):bolt(p,(x,y,HB/2+.49+.02))
 turn(before)
 p=group('Housing end plate',delta=(0,.6,0))
 for s in (-1,1):box('End plate',(.6,T,HB),(s*.5,3.43,0),p)

def end_cover():
 p=group('Folded end cap',delta=(-.5,0,0))
 for s in (-1,1):
  o=box('Cap face',(1.75,1.56,T),(0,0,s*H/2),p)
  for yy in (-.64,.64):drill(o,(.55,yy,s*H/2))
  for yy in (-.78,.78):box('Cap return lip',(1.75,T,.08),(0,yy,s*(H/2-.04)),p)
 box('Cap back',(T,1.56,H),(-.875,0,0),p);p=group('Separate closing insert','protection',(.7,0,0),material='Folded closing plate');box('Inset end plate',(T,.85,H-.05),(.68,0,0),p,'edge')
 for yy in (-.425,.425):box('Insert fold',(.14,T,H-.05),(.62,yy,0),p,'edge')

def flange(cable=False):
 # CAD FE: duct rises 180 mm above a 353 x 213 mm flange; four lugs fan out to ~80 mm pitch below,
 # the half-size earth bar turns out sideways to its own L lug.
 duct=[(0,0,.05),(0,0,1.85)];route(duct,'xz',ends=False);p=group('Upper terminal stack','connection',(0,0,1.2),material='Plated contacts');terminal((0,0,1.85),(0,0,0),'xz',p,HB,end_normal(duct,'xz'))
 p=group('Equipment mounting flange',delta=(0,0,-1.1));o=box('Mounting flange',(2.13,3.53,.05),(0,0,0),p);subtract(o,box('throat',(HB+.05,.42,1),(0,0,0),p,'black',0))
 for x in (-.85,.85):
  for y in (-1.45,-.75,.75,1.45):drill(o,(x,y,0),.05);bolt(p,(x,y,.04))
 p=group('Spread drilled lugs','connection',(0,0,-1.5),material='Plated terminals')
 for (u,hw),y in zip(BARS[:4],(-1.22,-.40,.40,1.18)):
  o=sweep('Fanned cable lug',[(u,0,-.03),(u,0,-.10),(y,0,-.70),(y,0,-1.75)],rect(-.75,.75,-hw-.008,hw+.008),p,'silver','xz',.004);o.rotation_euler.z=math.pi/2
 o=sweep('Earth L lug (50%)',[(.16,0,-.03),(.16,0,-.08),(1.98,0,-.08),(1.98,0,-1.75)],rect(-.75,.75,-.022,.022),p,'silver','xz',.004);o.rotation_euler.z=math.pi/2
 bpy.context.view_layer.update()
 for y in (-1.22,-.40,.40,1.18,1.98):
  for x in (-.35,.35):
   for z in (-1.50,-1.05):cyl('Lug hole',.065,.1,(x,y,z),p,'black',(0,1,0),20)
 if cable:
  p=group('Cable termination box',delta=(0,-.7,0));box('Box base',(3.0,4.8,T),(0,0,-4.15),p)
  for s in (-1,1):box('Box side',(T,4.8,4.1),(s*1.5,0,-2.1),p)
  for s in (-1,1):
   p=group(('Front' if s<0 else 'Rear')+' removable panel',delta=(0,s*.85,0));box('Removable panel',(3.0,T,4.1),(0,s*2.4,-2.1),p)
   for x in (-1.25,1.25):
    for z in (-3.85,-2.1,-.35):bolt(p,(x,s*2.425,z),(0,s,0))
  p=group('Cable box top',delta=(0,0,.5));o=box('Top sheet',(3.0,4.8,T),(0,0,-.05),p);subtract(o,box('throat',(HB+.05,.42,.5),(0,0,0),p,'black',0))
  for s in (-1,1):box('Neck reinforcing angle',(2.4,.04,.20),(0,s*.85,.08),p)

def wall_flange():
 for s in (-1,1):
  p=group(('Left' if s<0 else 'Right')+' split wall flange',delta=(0,s*.65,0));o=box('Split plate',(.035,1.5,3.2),(0,s*.75,0),p)
  for size,loc in [((.5,1.6,.32),(0,0,.94)),((.5,1.6,.32),(0,0,-.94)),((.5,.59,1.9),(0,0,0))]:subtract(o,box('I-cutout',size,loc,p,'black',0))
  for y,z in [(s*1.23,-1.32),(s*.33,-1.32),(s*1.23,0),(s*1.23,1.32),(s*.33,1.32)]:drill(o,(0,y,z),.075,.3,(1,0,0))

def reducer():
 # CAD RD: 770 mm overall; bottom stays flat, top steps down 40 mm on a 45-degree ramp
 # placed 350-390 mm along; reduced end carries 110 mm bars.
 lo=HB-.4;route([(-2.9,0,0),(-.55,0,0)],ends=False);route([(.25,0,-.2),(2.9,0,-.2)],h=lo,ends=False,prefix='Reduced · ')
 p=group('Sloped reducer transition',delta=(0,0,.6))
 sweep('Sloped cover with edge rails',[(-.55,0,0),(-.35,0,0),(.05,0,-.4),(.25,0,-.4)],cover(1,HB),p,plane='xz',bevel=.003)
 sweep('Transition lower cover',[(-.55,0,0),(.25,0,0)],cover(-1,HB),p,plane='xz',bevel=.003)
 poly=[(-.55,-.73),(.25,-.73),(.25,.33),(.05,.33),(-.35,.73),(-.55,.73)]
 for i,(u,hw) in enumerate(BARS):
  c=group('Transition '+('earth bar' if i==4 else f'conductor {i+1}'),'conductor',(0,(i-2)*.25,0),'Height change inside the reducer; shape representative.','Copper / aluminium core');prism('Stepped bar',poly,u,2*hw+.016,c,'epoxy','xz')
 for path,h,last,label in [([(-2.9,0,0),(0,0,0)],HB,False,'full height'),([(0,0,-.2),(2.9,0,-.2)],lo,True,'reduced')]:
  end=path[0] if not last else path[-1];near=path[1] if not last else path[0]
  p=group('Reducer plated end · '+label,'connection',tuple((Vector(end)-Vector(near)).normalized()*1.0),material='Plated contact');terminal(end,near,'xy',p,h,end_normal(path,'xy',last))

def specialist(expansion=False):
 if expansion:
  # CAD expansion unit: 1197 mm overall; one 630 x 350 x 310 mm box with a corrugated band
  # (495-690 mm) on all four faces; bars run straight through.
  half=5.035;route([(-half,0,0),(half,0,0)],sides=());covers([(-half,0,0),(-3.15,0,0)],'xy',HB,'Left ');covers([(3.15,0,0),(half,0,0)],'xy',HB,'Right ')
  for s,(x0,x1) in [(-1,(-3.15,-1.05)),(1,(.9,3.15))]:
   p=group(('Left' if s<0 else 'Right')+' expansion box half',delta=(s*.6,0,.5));l=x1-x0;cx=(x0+x1)/2
   for z in (-1.5,1.5):box('Box top / bottom',(l,3.5,T),(cx,0,z),p,bevel=.03)
   for y in (-1.75,1.75):box('Box side',(l,T,3.0),(cx,y,0),p,bevel=.03)
   xe=x0 if s<0 else x1
   for y in (-1,1):box('Box end plate',(T,1.5,3.0),(xe,y*1.0,0),p)
   for z in (-1,1):box('Box end plate',(T,.5,.7),(xe,0,z*1.15),p)
   for x in (cx-l*.3,cx+l*.3):
    for y in (-1.2,1.2):bolt(p,(x,y,1.52))
  p=group('Corrugated expansion band','protection',(0,-.8,0),'Corrugated band measured from supplier CAD; internal flexible links omitted.','Unverified flexible cover material')
  for k in range(7):
   x=-1.05+.14+k*.27
   for z in (-1.5,1.5):box('Corrugation rib',(.13,3.5,.08),(x,0,z),p,'black',.02)
   for y in (-1.75,1.75):box('Corrugation rib',(.13,.08,3.0),(x,y,0),p,'black',.02)
  return
 # CAD PTU: 1070 mm overall; 445 mm housing, 260 mm wide over rails, top raised 60 mm on
 # 45-degree ramps; bottom flush with the duct. Phase crossings are hidden and not modelled.
 half=4.4;route([(-half,0,0),(half,0,0)],sides=());covers([(-half,0,0),(-2.225,0,0)],'xy',HB,'Left ');covers([(2.225,0,0),(half,0,0)],'xy',HB,'Right ')
 p=group('Transposition housing',delta=(0,0,.8),desc='Exterior measured from supplier CAD; internal phase crossings not modelled.')
 raised_housing(p,-2.225,2.225,.6,(True,True),1.3,.85)
 for s in (-1,1):
  for y in (-.55,.55):box('Housing end plate',(T,.6,HB),(s*2.225,y,0),p)
 for x in (-1.1,0,1.1):
  for y in (-.75,.75):bolt(p,(x,y,HB/2+.6+.02))

def helix(p,loc):
 c=Vector(loc);curve=bpy.data.curves.new('Helical spring','CURVE');curve.dimensions='3D';curve.bevel_depth=.022;curve.bevel_resolution=3;s=curve.splines.new('POLY');s.points.add(240)
 for i,pt in enumerate(s.points):t=i/240;pt.co=(*(c+Vector((.12*math.cos(t*20*math.pi),.12*math.sin(t*20*math.pi),.96*(t-.5)))),1)
 o=bpy.data.objects.new('Compression spring - ten turns',curve);bpy.context.collection.objects.link(o);o.parent=p;o.data.materials.append(M['gold']);bpy.ops.object.select_all(action='DESELECT');o.select_set(True);bpy.context.view_layer.objects.active=o;bpy.ops.object.convert(target='MESH')

def support(spring=False,wall=False):
 route([(0,0,-2.2),(0,0,4.8)],'xz');p=group('Building C channels','support',(0,0,-.6),material='Structural channels by others')
 for x in (-1.28,1.28):
  box('Channel web',(.055,3.5,.34),(x,0,-.35),p,'edge')
  for z in (-.52,-.18):box('Channel flange',(.36,3.5,.045),(x,0,z),p,'edge')
  if wall:
   box('Wall anchor plate',(.68,.08,1.5),(x,1.78,-.82),p)
   for z in (-.40,-1.3):bolt(p,(x,1.84,z),(0,1,0),.055)
 p=group('Riser restraint collar','support',(0,0,.55),material='Folded steel; M6 × 20 screws shown')
 for s in (-1,1):
  box('Clamping cheek',(H+.05,.045,1.35),(0,s*.80,.78),p);box('Upper bearing angle',(H+.60,.40,.055),(0,s*.93,1.17 if spring else .30),p)
  for x in (-.68,.68):
   for z in (.5,1.1):bolt(p,(x,s*.83,z),(0,s,0))
 p=group('Lower bearing plates','support',(0,0,-.25))
 for s in (-1,1):box('Cross plate',(2.65,.43,.07),(0,s*.96,.05),p)
 for x in (-1.04,1.04):
  for y in (-.97,.97):
   p=group('Spring station' if spring else 'Fixed stud','support',(0,0,.35),material='Passivated steel');cyl('Guide stud',.035,1.30 if spring else .45,(x,y,.65 if spring else .22),p)
   for z in (.12,1.20 if spring else .34):bolt(p,(x,y,z),r=.07);tube('Load washer',.13,.04,.028,(x,y,z-.025),p)
   if spring:helix(p,(x,y,.66))

def horizontal():
 route([(-9,0,0),(9,0,0)])
 for x in (-7.5,7.5):
  p=group('Horizontal support station','support',(0,0,-.5),material='M10 rods, L-channel and folded clips');box('Bearing channel',(.12,2.30,.10),(x,0,-H/2-.23),p,'edge');box('Channel leg',(.10,2.30,.25),(x+.10,0,-H/2-.32),p,'edge')
  for y in (-1.02,1.02):
   cyl('M10 hanger rod',.05,3.4,(x,y,.49),p)
   for z in (-H/2-.29,-H/2-.12):bolt(p,(x,y,z),r=.08)
  for y in (-.68,.68):box('Clip toe',(.36,.24,.04),(x,y,-H/2+.025),p);box('Clip downstand',(.36,.04,.16),(x,y+(.12 if y>0 else -.12),-H/2-.035),p)

def tapoff(kind='single',entry='bottom'):
 sx,sy,sz=3.5,2.5,2.3;p=group('Tap-off folded body',delta=(0,0,-.45));box('Rear mounting panel',(sx,sy,T),(0,0,-sz/2),p)
 for s in (-1,1):box('End sheet',(T,sy,sz),(s*sx/2,0,0),p);box('Side sheet',(sx,T,sz),(0,s*sy/2,0),p)
 p=group('Overhanging lid',delta=(0,0,.9));box('Lid sheet',(sx+.12,sy+.12,.035),(0,0,sz/2+.035),p)
 for s in (-1,1):box('Lid long return',(sx+.12,.028,.09),(0,s*(sy/2+.045),sz/2-.005),p);box('Lid end return',(.028,sy+.12,.09),(s*(sx/2+.045),0,sz/2-.005),p)
 for x in (-1.1,1.1):bolt(p,(x,.78,sz/2+.062),r=.033)
 warning(p,(-1.08,-.71,sz/2+.058),(.85,.46))
 sign=-1 if entry=='bottom' else 1;x=sign*(sx/2+.015);p=group('Cable entry '+entry+' plate','connection',(sign*.5,0,0),'Removable gland plate. Hole positions are project-specific.','Sheet metal');box('Gland plate',(.025,sy*.74,sz*.68),(x,0,-.05),p)
 for y in (-.77,.77):
  for z in (-.7,.6):bolt(p,(x+sign*.015,y,z),(sign,0,0),.025)
 p=group('External '+kind+' control','protection',(0,-.5,.3),material='Operating handle and interface')
 if kind in ('single','double'):
  for y in ([-sy/2-.1] if kind=='single' else [-sy/2-.1,sy/2+.1]):
   s=1 if y>0 else -1;box('Pivot plate',(.36,.06,.64),(.14,y,0),p);cyl('Pivot',.08,.09,(.14,y+s*.05,.1),p,'gold',(0,1,0));box('Long lever',(1.66,.07,.17),(.94,y+s*.07,.32),p);box('Lever return',(.10,.27,.17),(1.70,y-s*.035,.32),p)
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
 p=group('Self-interlocking clamps','support',(0,.5,-.2),material='Passivated clamp steel')
 for x in (-1.3,1.3):
  for y in (-.9,.9):box('Interlocking clamp',(.18,.32,.08),(x,y,-1.18),p,'gold')

def joint():
 def layer(name,y,t,mat,w=2.9,h=1.84,kind='connection'):
  p=group(name,kind,(0,y*2,0),material=mat);o=box('Layer plate',(w,t,h),(0,y,0),p,mat)
  for x in (-.88,.88):drill(o,(x,y,0),.09,2.5,(0,1,0))
  return p
 for i in range(6):layer('Joint phase insulator '+str(i+1),(i-2.5)*.14,.035,'blue',3.02,1.93,'insulation')
 for i in range(5):layer('Joint conductor bar '+str(i+1),(i-2)*.14,.055,'silver',2.87,1.74)
 for s in (-1,1):
  layer('Joint end insulator',s*.47,.06,'blue',3.05,1.96,'insulation');p=layer('Joint backing plate',s*.57,.07,'steel',3.18,1.92)
  for z in (-.69,.69):box('Pressed stiffening rib',(3.1,.12,.11),(0,s*.60,z),p)
 layer('Joint Earth Bar',-.425,.025,'core',2.95,1.78)
 for x in (-.88,.88):
  p=group('Joint bolt','connection',(0,-4.4,0),material='Steel bolt');cyl('Long bolt shaft',.06,1.64,(x,0,0),p,'gold',(0,1,0));cyl('Bolt hex head',.14,.10,(x,-.87,0),p,'gold',(0,1,0),6)
  p=group('Fiber tube','insulation',(0,-3.0,0),material='Fibre insulating tube');tube('Hollow fibre tube',.087,.063,1.23,(x,0,0),p,'white',(0,1,0))
  for s in (-1,1):p=group('Belleville disc','connection',(0,s*1.35,0),material='Spring steel disc');tube('Annular spring disc',.26,.085,.055,(x,s*.70,0),p,'silver',(0,1,0))
  p=group('Nylon lock nut','connection',(0,2.1,0),material='Steel nut and nylon insert');o=cyl('Hex nut',.13,.13,(x,.87,0),p,'gold',(0,1,0),6);drill(o,(x,.87,0),.062,.4,(0,1,0));tube('Nylon insert',.092,.062,.025,(x,.946,0),p,'white',(0,1,0))

def ip_assembly(outdoor=False):
 route([(-6,0,0),(-.12,0,0)],ends=False);route([(.12,0,0),(6,0,0)],ends=False);joint()
 for s in (-1,1):p=group('Exposed run contact','connection',(s*.5,0,0),material='Plated contact');terminal((s*6,0,0),(0,0,0),'xy',p)
 p=group('Upper joint cover',delta=(0,0,.85));box('Joint cover',(3.7,2.10,.04),(0,0,H/2+.15),p);warning(p,(0,0,H/2+.174),(.86,.43))
 for x in (-1.5,1.5):
  for y in (-.64,.64):bolt(p,(x,y,H/2+.19),r=.045)
 p=group('Lower joint cover',delta=(0,0,-1.1));box('Joint underside',(3.7,2.10,.04),(0,0,-H/2-.12),p)
 for s in (-1,1):
  p=group('Joint side cover',delta=(0,s*1.25,0));box('Side cover',(3.7,.04,H+.16),(0,s*1.04,0),p);p=group('Joint gasket','insulation',(0,s*1.0,0),material='Gasket / sealant interface')
  for z in (-H/2,H/2):box('Gasket edge',(3.7,.022,.033),(0,s*1.015,z),p,'black')
 if outdoor:
  for x in (-3.08,3.08):p=group('Outdoor external cover',delta=(0,0,1.35),desc='Additional outer weather cover shown in outdoor reference.');hood(p,(x,0,.02),(6.05,2.3,H+.65))
  p=group('External cover overlap',delta=(0,0,1.65));hood(p,(0,0,.025),(.45,2.39,H+.74))

def installed_tapoff():
 route([(0,0,-4.7),(0,0,4.7)],'xz')
 before=set(bpy.context.scene.objects);tapoff()
 rot=Matrix(((0,-1,0),(0,0,-1),(1,0,0)))
 for o in set(bpy.context.scene.objects)-before:
  if o.parent==R:o.rotation_euler=rot.to_euler();o.location.y=-1.66;o['delta']=list(rot@Vector(o['delta']))
 p=group('Spare plug-in outlet','protection',(0,-.5,0),material='Moulded outlet block')
 box('Blue spare outlet',(1.3,.10,.8),(0,-.35,-3.15),p,'blue')
 for x in (-.42,-.21,0,.21,.42):box('Outlet access',( .09,.01,.35),(x,-.406,-3.15),p,'black')

def combination():
 # CAD combination: edgewise turn (200 mm leg) into a horizontal run, then a flatwise rise (280 mm).
 # Turn direction follows the supplier CAD hand (the earlier photo build was mirrored).
 first=[(-2.0,0,0),(0,0,0),(0,-1.5,0)];route(first,'xy',ends=False)
 p=group('Compound entry','connection',(-.5,0,0),material='Plated contacts');terminal((-2.0,0,0),(0,0,0),'xy',p,HB,end_normal(first,'xy',False))
 before=set(bpy.context.scene.objects)
 rise=[(-1.5,0,0),(0,0,0),(0,0,2.8)];route(rise,'xz',prefix='Rising leg · ',ends=False)
 p=group('Compound upper exit','connection',(0,0,.5),material='Plated contacts');terminal((0,0,2.8),(0,0,0),'xz',p,HB,end_normal(rise,'xz'))
 turn(before,-math.pi/2)
 for o in set(bpy.context.scene.objects)-before:
  if o.parent==R:o.location.y=-3.0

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
 add_tapoff('Upper installed tap-off',3.45)
 add_tapoff('Lower installed tap-off',-.65)
 add_tapoff('Demonstration tap-off',-5.05,True)
 p=group('Plug-in outlets and location guides','protection',(0,-.45,0),'Moulded outlets and guide ports align each tap-off before contact engagement.','Moulded insulating outlet blocks')
 for z in (3.45,-.65,-5.05):
  box('Blue plug-in outlet',(1.18,.12,.72),(0,-.88,z),p,'blue')
  for x in (-.37,-.12,.12,.37):box('Outlet access',(.10,.025,.30),(x,-.955,z),p,'black')
  box('Location guide port',(.42,.34,.42),(0,-1.02,z-.67),p,'edge')
 p=group('Riser mounting spine','support',(0,.45,0),'Vertical support spine shown behind the plug-in busduct.','Galvanised support steel')
 for x in (-1.02,1.02):box('Continuous rear rail',(.08,.14,15.6),(x,.72,0),p,'edge')
 for z in (-6.8,-2.7,1.4,5.5):box('Rear cross tie',(2.12,.18,.12),(0,.72,z),p,'edge')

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
item('feeder','Feeder','144637',straight,['CAD section 150 × 183 mm; cover rails, open bar pack','1970 mm overall incl. terminals (supplier CAD)','3P4W+50%: four bars plus half-size earth'],[('standard','3000 mm standard length',lambda:straight(30),'144637'),('double-pack','Double pack section',lambda:straight(packs=2),'144709'),('triple-pack','Triple pack section',lambda:straight(packs=3),'144709')])
item('plug-in-feeder','Plug-In Busduct','144637',lambda:straight(11.7,True),['1170 mm overall (supplier CAD)','Enclosed side walls; one 160 mm outlet window','Catalogue: 3000 mm standard; 900 mm minimum'])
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
item('horizontal-support','Horizontal Support','145306',horizontal,['M10 rods; L-channel and flange clips','1500 mm support spacing'])
item('fixed-support','Vertical Fixed Support','145321',support,['Riser restraint and fixed bearing plates','C-channels supplied by others'],[('wall','Wall-mounted',lambda:support(wall=True),'145321')])
item('spring-support','Vertical Spring Hanger','145432',lambda:support(True),['Four helical compression springs','Guide rods, washers and bearing plates'],[('wall','Wall-mounted',lambda:support(True,True),'145500')])
item('joint','Joint Assembly','144436',joint,['Two insulated bolt axes','Nine named component types from the drawing','Blue phase and end insulators'])
item('wall-flange','Wall Flange','145002',wall_flange,['Two halves; I-shaped cut-out','300 mm overall width; height varies by section'])
item('indoor-joint','Indoor Joint Covers','144538',ip_assembly,['Top, bottom and side joint covers','Gasket interfaces','IP54–IP66 drawing; IP42 omits side cover'])
item('outdoor-cover','Outdoor External Cover','144553',lambda:ip_assembly(True),['Additional exterior weather shell','Overlap at joint','Outdoor IP66 reference construction'])
item('connected-system','Vertical Plug-In Connection Animation','145253',connected_system,['Vertical plug-in riser matched to the supplied reference','Two installed tap-off units plus one guided connection demonstration','Moving pulses show distribution direction, not literal AC electron motion'],label='Animated plug-in application sequence')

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
  shutil.copy2(Path('/Users/crave/Downloads/Megaduct images')/('IMG20260917'+photo+'.jpg'),REFS/(photo+'.jpg'))
  if ARGS.only and slug not in ARGS.only.split(','):continue
  clear();fn();scene=bpy.context.scene;scene['source']='IMG20260917'+photo+'.jpg';scene['accuracy']=CAD_NOTE if product['slug'] in CAD_SLUGS else 'Photo reconstruction; unlabelled dimensions estimated; not manufacturing CAD';R['source']=scene['source'];R['product']=product['name']
  bpy.ops.object.select_all(action='DESELECT');R.select_set(True);bpy.context.view_layer.objects.active=R;bpy.context.preferences.filepaths.save_version=0
  bpy.ops.wm.save_as_mainfile(filepath=str(BLENDS/(slug+'.blend')))
  bpy.ops.export_scene.gltf(filepath=str(OUT/(slug+'.glb')),export_format='GLB',export_extras=True,export_apply=True,export_cameras=False,export_lights=False)
  if ARGS.render:render(slug)
  print('REBUILT '+slug,flush=True)
 manifest.append(entry)
(OUT/'catalog.json').write_text(json.dumps(manifest,indent=2))
print('Catalogue families:',len(manifest))
