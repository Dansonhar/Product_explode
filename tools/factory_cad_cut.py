# Cut LINKK's one-piece factory solid into closed solid parts (exact distances, no smoothing: cuts are flat where parts meet flat). Each point of the solid goes to the nearest
# part of our Blender model (coatings merged with the bar they wrap); cuts follow the halfway surfaces between parts.
import sys,os,json,itertools,numpy as np,trimesh,manifold3d as mf,open3d as o3d
from scipy.spatial import cKDTree
from scipy.ndimage import gaussian_filter
from skimage.measure import marching_cubes
sys.argv=[sys.argv[0]]+sys.argv[1:]
S='/private/tmp/claude-502/s/461874774188/scratchpad';P='/Users/crave/Downloads/DANSON/ProductViu/Product_explode'
SRC=os.path.expanduser('~/Downloads/RD Assembly')
pairs={"RD Assembly":"reducer","Combination Assembly":"combination-elbow","EWT Assembly":"edgewise-tee","Edgewise Elbow Assembly":"edgewise-elbow","Edgewise Offset Assembly":"edgewise-offset","Expansion Box Assembly":"expansion","FE Assembly":"flange-end","FW Assembly":"flatwise-elbow","FWO Assembly":"flatwise-offset","FWT Assembly":"flatwise-tee","Feeder Assembly (3P4W+50%)":"feeder","PTU ":"transposition","Plug-in Feeder":"plug-in-feeder"}
glbname=lambda c:c.strip().replace(' ','_')
only=sys.argv[1:]
rots=[]
for perm in itertools.permutations(range(3)):
    for sg in itertools.product((1,-1),repeat=3):
        R=np.zeros((3,3))
        for i,(j,s) in enumerate(zip(perm,sg)):R[i,j]=s
        if np.linalg.det(R)>0:rots.append(R)
def score(a,b):return (cKDTree(b).query(a)[0].mean()+cKDTree(a).query(b)[0].mean())/2
def components(slug):
    sc=trimesh.load(f'{P}/viewer/public/models/{slug}.glb');g=sc.graph
    # component = node with extras.component; find it through the parents chain
    extras={}
    for n in g.nodes:
        md=sc.graph.transforms.node_data.get(n,{}).get('extras') if hasattr(sc.graph.transforms,'node_data') else None
    out={};kind={}
    import struct
    b=open(f'{P}/viewer/public/models/{slug}.glb','rb').read();L=struct.unpack('<I',b[12:16])[0];j=json.loads(b[20:20+L])
    comp={nd['name']:nd['extras'] for nd in j['nodes'] if nd.get('extras',{}).get('component')}
    for node in g.nodes_geometry:
        T,gname=g[node];m=sc.geometry[gname].copy();m.apply_transform(T);m.merge_vertices(merge_tex=True,merge_norm=True)
        n=node
        while n is not None and n not in comp:n=g.transforms.parents.get(n)
        if n is None:continue
        out.setdefault(n,[]).append(m)
    global MESHES;MESHES=out
    return {k:trimesh.util.concatenate(v) for k,v in out.items()},comp
def solid(cad):
    m=trimesh.load(f'{S}/glb/{glbname(cad)}.glb',force='mesh');m.merge_vertices()
    if not m.is_watertight:
        trimesh.repair.fill_holes(m);m.merge_vertices()
    if m.extents.max()>50:m.apply_scale(.001)
    return m
def man(m):
    me=mf.Mesh(np.asarray(m.vertices,np.float32),np.asarray(m.faces,np.uint32));me.merge();return mf.Manifold(me)
def tri(M):
    o=M.to_mesh();return trimesh.Trimesh(np.asarray(o.vert_properties)[:,:3],np.asarray(o.tri_verts),process=False)
for cad,slug in pairs.items():
    if only and slug not in only:continue
    F=solid(cad);parts,comp=components(slug)
    ours=trimesh.util.concatenate(list(parts.values()))
    tp=trimesh.sample.sample_surface(ours,25000,seed=1)[0];tc=(ours.bounds[0]+ours.bounds[1])/2
    cc=(F.bounds[0]+F.bounds[1])/2;cp=trimesh.sample.sample_surface(F,25000,seed=1)[0]
    best=None
    for R in rots:
        q=(cp-cc)@R.T;off=tc-(q.min(0)+q.max(0))/2;s=score(q+off,tp)
        if best is None or s<best[0]:best=(s,R,off)
    s,R,off=best;F.vertices=(np.asarray(F.vertices)-cc)@R.T+off
    if np.linalg.det(R)<0:F.invert()
    # merge coatings / insulation into the bar they wrap
    names=list(parts);owner={n:n for n in names}
    for n in names:
        if comp[n].get('kind')!='insulation' or 'coat' not in n.lower():continue  # only bar coatings join their bar
        bi=parts[n].bounds;best_c=None
        for c in names:
            if comp[c].get('kind')!='conductor':continue
            bc=parts[c].bounds
            if np.all(bc[0]>=bi[0]-.004) and np.all(bc[1]<=bi[1]+.004):
                v=np.prod(bc[1]-bc[0])
                if best_c is None or v>best_c[0]:best_c=(v,c)
        if best_c:owner[n]=best_c[1]
    groups=sorted(set(owner.values()))
    lo,hi=F.bounds;ext=hi-lo;step=(np.prod(ext)/1.2e7)**(1/3);step=max(step,ext.max()/1100)
    axes=[np.arange(lo[i]-3*step,hi[i]+3*step,step) for i in range(3)]
    G=np.stack(np.meshgrid(*axes,indexing='ij'),-1).reshape(-1,3).astype(np.float32);shape=tuple(len(a) for a in axes)
    D=[]
    for gname in groups:
        best=np.full(len(G),1e9,np.float32)
        for n in names:
            if owner[n]!=gname:continue
            for m in MESHES[n]:
                # Signed distance (negative inside) per closed mesh; a group is the union, so take the minimum.
                sc=o3d.t.geometry.RaycastingScene();sc.add_triangles(o3d.core.Tensor(np.asarray(m.vertices,np.float32)),o3d.core.Tensor(np.asarray(m.faces,np.uint32)))
                f=sc.compute_signed_distance if m.is_watertight else sc.compute_distance
                best=np.minimum(best,np.concatenate([f(o3d.core.Tensor(G[k:k+4000000])).numpy() for k in range(0,len(G),4000000)]))
        D.append(best)
    D=np.stack(D,1)
    FM=man(F);out=trimesh.Scene();stats=[];bodies={};acc=None
    for i,gname in enumerate(groups):
        other=np.delete(D,i,1).min(1) if len(groups)>1 else np.full(len(G),1e9)
        phi=(D[:,i]-other).reshape(shape)+step*1e-3
        if phi.min()>=0:continue
        phi=np.pad(phi,1,constant_values=1.0)
        v,f,_,_=marching_cubes(phi,0.0,spacing=(step,)*3)
        cut=trimesh.Trimesh(v+np.array([a[0] for a in axes])-step,f[:,::-1]);
        if cut.volume<0:cut.invert()
        try:C=man(cut)
        except Exception as e:print('  cut fail',gname,e);continue
        piece=FM^C
        if acc is not None:piece=piece-acc   # no overlaps: material already given to an earlier part stays there
        acc=C if acc is None else acc+C
        if piece.is_empty() or piece.num_tri()==0:continue
        bodies[gname]=piece.decompose()
    left=FM-acc if acc is not None else FM   # scraps between cuts: handed to the part they touch below
    leftover=[x for x in left.decompose() if x.volume()>0]
    # Thin sheets never extend past their own guide's extent: overhang goes to the part it touches
    clipped=[];boxes={}
    for g in list(bodies):
        if 'sheet' not in g.lower() and 'cover' not in g.lower():continue
        bb=np.array([parts[n].bounds for n in names if owner[n]==g]);b0=bb[:,0].min(0)-.0015;b1=bb[:,1].max(0)+.0015
        boxes[g]=(b0,b1);print('  clip',g,(b0*1000).round(1),(b1*1000).round(1));Bx=man(trimesh.creation.box(bounds=[b0,b1]));keep=[]
        for x in bodies[g]:
            keep+=[y for y in (x^Bx).decompose() if y.volume()>0];clipped+=[(g,y) for y in (x-Bx).decompose() if y.volume()>0]
        bodies[g]=keep
    if clipped:print(f'  sheet overhang clipped {sum(y.volume() for _,y in clipped)*1e6:.3f} cm3')
    # Tidy: tiny loose fragments join the main body they touch (e.g. bits sitting in cover holes)
    main=[];frag=[]
    for g,bs in bodies.items():
        vmax=max(x.volume() for x in bs)
        for x in bs:(main if x.volume()>=.15*vmax else frag).append((g,x))
    frag+=[(None,x) for x in leftover];ban={id(y):g for g,y in clipped};frag+=[(g,y) for g,y in clipped]
    # scraps straddling a sheet's extent are split there, so the part inside can stay with the sheet and the rest goes elsewhere
    for b,(b0,b1) in boxes.items():
        Bx=man(trimesh.creation.box(bounds=[b0,b1]));nf=[]
        for g,x in frag:
            a=[y for y in (x^Bx).decompose() if y.volume()>0];o=[y for y in (x-Bx).decompose() if y.volume()>0]
            if not a or not o:nf.append((g,x));continue
            for y in a+o:nf.append((g,y))
            if id(x) in ban:
                for y in o:ban[id(y)]=ban[id(x)]
        frag=nf
    scenes=[];GS={}
    for n in names:
        for m in MESHES[n]:
            gs=o3d.t.geometry.RaycastingScene();gs.add_triangles(o3d.core.Tensor(np.asarray(m.vertices,np.float32)),o3d.core.Tensor(np.asarray(m.faces,np.uint32)));GS.setdefault(owner[n],[]).append(gs)
    for g,x in main:
        mm=tri(x);sc=o3d.t.geometry.RaycastingScene();sc.add_triangles(o3d.core.Tensor(np.asarray(mm.vertices,np.float32)),o3d.core.Tensor(np.asarray(mm.faces,np.uint32)));scenes.append(sc)
    final={}
    for g,x in main:final.setdefault(g,[]).append(x)
    moved=0
    for g,x in frag:
        v=np.asarray(tri(x).vertices,np.float32);dd=[sc.compute_distance(o3d.core.Tensor(v)).numpy() for sc in scenes]
        no={ban.get(id(x))}|{b for b,(b0,b1) in boxes.items() if not np.all((v>=b0)&(v<=b1))}  # a sheet only takes scraps lying within its own extent
        touch=[(dk<3e-4).sum() if main[j][0] not in no else -1 for j,dk in enumerate(dd)];dmin=[dk.min() if main[j][0] not in no else 1e9 for j,dk in enumerate(dd)];gd={}
        for j,(gg,_) in enumerate(main):
            if touch[j]>0 and gg not in gd:gd[gg]=np.median(np.min([gs.compute_distance(o3d.core.Tensor(v)).numpy() for gs in GS[gg]],0))
        # a scrap joins the touching part whose own Blender guide lies closest to it (not just the one it shares most surface with)
        k=min((j for j in range(len(main)) if touch[j]>0),key=lambda j:(gd[main[j][0]],-touch[j])) if max(touch)>0 else int(np.argmin(dmin))
        final.setdefault(main[k][0],[]).append(x);moved+=main[k][0]!=g  # most shared surface wins
    for g,xs in final.items():
        piece=xs[0]
        for x in xs[1:]:piece=piece+x
        pm=tri(piece);stats.append((g,pm.faces.shape[0]))
        out.add_geometry(pm,node_name='CAD|'+g,geom_name='CAD|'+g)
    print(f'  fragments {len(frag)}, moved to neighbour {moved}')
    fv=FM.volume();pv=sum(x.volume() for xs in final.values() for x in xs)
    U=None
    for xs in final.values():
        for x in xs:U=x if U is None else U+x
    miss=(FM-U).volume();extra=(U-FM).volume()
    print(f'  CHECK missing {miss*1e6:.3f} cm3, extra {extra*1e6:.3f} cm3, overlap {(pv-U.volume())*1e6:.3f} cm3')
    sF=o3d.t.geometry.RaycastingScene();sF.add_triangles(o3d.core.Tensor(np.asarray(F.vertices,np.float32)),o3d.core.Tensor(np.asarray(F.faces,np.uint32)))
    inside=sF.compute_occupancy(o3d.core.Tensor(G)).numpy()>0
    far=inside&(D.min(1)>.0015);cell=step**3
    rep={'slug':slug,'factory_cm3':fv*1e6,'pieces_cm3':pv*1e6,'missing_cm3':miss*1e6,'extra_cm3':extra*1e6,'overlap_cm3':(pv-U.volume())*1e6,'unguided_cm3':far.sum()*cell*1e6,'unguided_pct':100*far.sum()/max(1,inside.sum()),'pieces':{g:{'bodies':len(xs),'cm3':sum(x.volume() for x in xs)*1e6,'body_cm3':sorted([round(x.volume()*1e6,3) for x in xs],reverse=True)[:12],'body_bounds_mm':[np.round(np.array(tri(x).bounds)*1000).astype(int).tolist() for x in sorted(xs,key=lambda x:-x.volume())[1:6]]} for g,xs in final.items()}}
    if far.any():
        P_=G[far];rep['unguided_bounds_mm']=(np.round(np.r_[P_.min(0),P_.max(0)]*1000)).tolist()
    # Foreign material: solid assigned to a part while lying >1 mm outside that part's guide (= guide/CAD mismatch)
    from scipy import ndimage
    lab=D.argmin(1);own=D[np.arange(len(D)),lab];bad=(inside&(own>.001)).reshape(shape);L,nl=ndimage.label(bad)
    cl=[]
    for k,sl in enumerate(ndimage.find_objects(L)):
        cnt=(L[sl]==k+1).sum()
        if cnt*cell<5e-8:continue  # ignore < 0.05 cm3
        idx=np.argwhere(L==k+1);pts=np.array([axes[i][idx[:,i]] for i in range(3)]).T;g=groups[np.bincount(lab.reshape(shape)[L==k+1]).argmax()]
        cl.append((cnt*cell*1e6,g,np.round(pts.min(0)*1000).astype(int).tolist(),np.round(pts.max(0)*1000).astype(int).tolist()))
    cl.sort(reverse=True);rep['foreign']=[dict(cm3=round(c[0],2),part=c[1],lo=c[2],hi=c[3]) for c in cl[:25]];rep['foreign_cm3']=sum(c[0] for c in cl)
    print(f"  CHECK foreign material {rep['foreign_cm3']:.2f} cm3 in {len(cl)} lumps",flush=True)
    if far.any():  # 3D shape of material no guide part covers -> shows which parts the guide model is missing
        fm=np.pad(far.reshape(shape).astype(np.float32),1)
        v,f,_,_=marching_cubes(fm,.5,spacing=(step,)*3);um=trimesh.Trimesh(v+np.array([a[0] for a in axes])-step,f[:,::-1])
        um.export(f'{S}/seg3/{slug}_unguided.glb')
    json.dump(rep,open(f'{S}/seg3/{slug}_report.json','w'),indent=1)
    print(f"  CHECK volume factory {fv*1e6:.1f} cm3 / pieces {pv*1e6:.1f} cm3 ({100*(pv/fv-1):+.2f}%), unguided material {rep['unguided_pct']:.2f}%",flush=True)
    os.makedirs(f'{S}/seg3',exist_ok=True);out.export(f'{S}/seg3/{slug}.glb')
    print(f'{slug:18s} fit {s*1000:5.1f} mm grid {step*1000:.1f} mm  pieces {len(stats)}/{len(groups)}',flush=True)
