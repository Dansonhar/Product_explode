import * as T from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {RoomEnvironment} from 'three/addons/environments/RoomEnvironment.js';
import './style.css';
import {renderPresentationDetails} from './presentation-details.js';

const BASE = import.meta.env.BASE_URL;
const catalog = await fetch(BASE+'models/catalog.json').then(r=>{if(!r.ok)throw Error('Catalogue unavailable');return r.json()});
const $=s=>document.querySelector(s);
$('#app').innerHTML=`
<header><div class="brand">CRAVE <b>ProductViu<sup>™</sup></b><span> / LINKK</span></div><div class="header-actions"><button id="toggle-left" type="button" aria-controls="products-panel">Hide products</button><button id="toggle-right" type="button" aria-controls="details-panel">Hide details</button><button id="fullscreen" type="button">Full screen</button></div></header>
<aside id="products-panel"><div class="eyebrow">REBUILT FROM YOUR BROCHURE</div><h1>MEGADUCT<br>Design study.</h1><p class="intro">Explore the reconstructed product and compare it directly with the supplied reference.</p>
<div class="config"><label>Core material appearance<select id="material"><option value="normal">Normal (epoxy coated)</option><option value="copper">Copper</option><option value="aluminium">Aluminium</option></select></label><label id="variant-field">Design variant<select id="variant"></select></label></div>
<input id="search" type="search" name="product-filter" autocomplete="off" autocorrect="off" spellcheck="false" placeholder="Find a product…" aria-label="Search products"><div id="catalog"></div></aside>
<main><div class="stage-head"><span id="number"></span><h2 id="title"></h2><p id="category"></p></div><div id="canvas"></div><div id="dim-labels" aria-hidden="true"></div><div id="auto-tour" hidden><div class="tour-status"><i></i><span>AUTO DETAIL TOUR</span><b id="tour-count"></b></div><svg id="tour-lines" aria-hidden="true"></svg><div id="tour-labels"></div></div><div id="flow-story" hidden><span>LIVE CONNECTION EXPLAINER</span><strong id="flow-stage">Incoming supply energises the vertical riser</strong><div class="flow-progress" aria-hidden="true"><div id="flow-progress-bar"></div></div><div class="flow-route"><b>SOURCE</b><i>→</i><b>RISER</b><i>→</i><b>OUTLET</b><i>→</i><b>TAP-OFF</b><i>→</i><b>LOAD</b></div><small>Animated pulses indicate distribution direction—not literal AC electron motion.</small></div><div id="loading">Loading reconstruction…</div><div id="hint">Drag to orbit · Scroll to zoom · Select a component</div>
<div class="toolbar"><button id="assemble" class="active">Assembled</button><button id="explode">Exploded</button><label>Separation <input id="range" type="range" min="0" max="100" value="0"></label><button id="core-detail" hidden title="Illustrate the material beneath the epoxy coating">Conductor detail</button><button id="ghost">X-ray</button><button id="section">End view</button><button id="rotate" class="active">Rotate</button><button id="spin">Detail tour</button><button id="flow-toggle" hidden>Pause energy flow</button><button id="dims-toggle">Dimensions</button><button id="factory-toggle" hidden>LINKK original file</button><button id="reset">Reset view</button></div></main>
<section class="details" id="details-panel">
<div class="pd-head"><button id="reference-open" class="pd-photo" aria-label="Enlarge brochure photograph" title="Brochure photo · click to enlarge"><img id="ref" alt="Supplied MEGADUCT brochure reference"></button><div><h3 id="part-title"></h3><p id="part-desc"></p></div></div>
<p id="pd-what" class="pd-what"></p><div id="pd-basis" class="pd-basis"></div>
<div class="card"><div class="card-h"><span>WHAT'S INSIDE</span><button id="showall" hidden>Show all</button></div><div id="picked" hidden></div><div id="groups" class="groups"></div><div id="parts"></div></div>
<div class="card"><div class="card-h"><span>SIZE</span><button id="dims-show">Show on model</button></div><div id="dims"></div></div>
<div id="presentation-details"></div></section>
<dialog id="reference-dialog"><button id="reference-close" aria-label="Close reference">×</button><img id="reference-large" alt="Full brochure photograph"></dialog>`;

const scene=new T.Scene();scene.background=new T.Color('#202932');
const camera=new T.PerspectiveCamera(35,1,.001,100);
const renderer=new T.WebGLRenderer({antialias:true,powerPreference:'high-performance'});renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=1;$('#canvas').appendChild(renderer.domElement);
// Pixel budget: full device ratio on a small canvas, scaled back on a large one
// so shading cost stays roughly constant instead of growing with the window.
const PIXEL_BUDGET=2.6e6;
const pixelRatio=(w,h)=>Math.max(1,Math.min(devicePixelRatio,1.5,Math.sqrt(PIXEL_BUDGET/Math.max(w*h,1))));
// Soft studio reflections: without an environment, metal faces that no lamp
// reaches render near-black (e.g. the inner faces of the flange-end lug fan).
{const pmrem=new T.PMREMGenerator(renderer);scene.environment=pmrem.fromScene(new RoomEnvironment(),.04).texture;scene.environmentIntensity=.35;pmrem.dispose()}
scene.add(new T.HemisphereLight(0xffffff,0x637181,1.1));for(const [position,power] of [[[-3,6,-4],4],[[4,2,3],2.2],[[-2,-3,2],1.3]]){const light=new T.DirectionalLight(0xffffff,power);light.position.set(...position);scene.add(light)}
const controls=new OrbitControls(camera,renderer.domElement);controls.enableDamping=true;controls.minDistance=.03;controls.maxDistance=30;
controls.autoRotateSpeed=1.6;
// The model turns slowly on its own; grabbing it stops the turn so it stays where the user puts it.
// The detail tour also rotates, and keeps rotating while it runs.
let spinOn=true,touring=false;controls.autoRotate=true;
const syncRotate=()=>{controls.autoRotate=spinOn||touring;$('#rotate').classList.toggle('active',spinOn);dirty=true};
controls.addEventListener('start',()=>{if(spinOn&&!touring){spinOn=false;syncRotate()}});
if(import.meta.env.DEV)window.__megaductViewState=()=>[...camera.position.toArray(),...camera.quaternion.toArray(),...controls.target.toArray(),camera.zoom];
const EXPLODE_SCALE=1.4;
// Disassembly order from tools/fastener_staging.py: each component moves in its
// explodeStep. A fixing first backs straight out along its own axis, then rides
// with its panel in that panel's step; assembling plays the same path backwards,
// so panels close before screws, washers and nuts return into their holes.
let explodeSteps=1;
function place(p,t){
 const u=p.userData,f=t*explodeSteps,k=s=>Math.min(1,Math.max(0,f-(s||0)));p.position.copy(u.base);
 if(u.hostDelta)p.position.addScaledVector(u.ownDelta,k(u.explodeStep)*EXPLODE_SCALE).addScaledVector(u.hostDelta,k(u.hostStep)*EXPLODE_SCALE);
 else p.position.addScaledVector(u.delta,k(u.explodeStep)*EXPLODE_SCALE);
 if(u.bend)for(const o of u.bend.meshes){const inf=o.morphTargetInfluences;u.bend.steps.forEach((s,i)=>inf[i]=k(s))}
}
// A conductor that ends in a fused block (tee junction, bend, flange) or meets
// the other leg of the same bar bends between that anchor and its own exploded
// position, so each bar stays one connected piece (tools/link_conductors.py
// records the contact patch in extras.links). extras.extend first stretches a
// bar end over a hidden span that the factory file omits.
const smooth=t=>{t=Math.min(1,Math.max(0,t));return t*t*(3-2*t)};
// Cut a mesh into slices along its longest world axis so a bend has vertices
// to shape: a bar modelled as a plain box has vertices only at its two ends.
// Every triangle is cut by the same planes, so shared edges stay sealed.
function sliceAlong(geometry,matrix,step){
 const g=geometry.index?geometry.toNonIndexed():geometry.clone(),names=Object.keys(g.attributes),sizes=names.map(n=>g.attributes[n].itemSize),width=sizes.reduce((a,b)=>a+b,0);
 const pos=g.attributes.position,v=new T.Vector3(),box=new T.Box3(),world=[];
 for(let i=0;i<pos.count;i++){v.fromBufferAttribute(pos,i).applyMatrix4(matrix);world.push(v.toArray());box.expandByPoint(v)}
 const size=box.getSize(new T.Vector3()).toArray(),axis=size.indexOf(Math.max(...size)),lo=box.min.getComponent(axis),hi=box.max.getComponent(axis);
 const vert=i=>{const a=new Float32Array(width);let o=0;names.forEach((n,k)=>{const at=g.attributes[n];for(let c=0;c<sizes[k];c++)a[o++]=at.array[i*sizes[k]+c]});return {a,c:world[i][axis]}};
 const mix=(p,q,t)=>{const a=new Float32Array(width);for(let i=0;i<width;i++)a[i]=p.a[i]+(q.a[i]-p.a[i])*t;return {a,c:p.c+(q.c-p.c)*t}};
 const ranges=g.groups.length?g.groups.map(r=>({start:r.start,count:Math.min(r.count,pos.count-r.start),materialIndex:r.materialIndex})):[{start:0,count:pos.count,materialIndex:0}];
 const out=[],groups=[];
 for(const r of ranges){let tris=[];for(let i=r.start;i+2<r.start+r.count;i+=3)tris.push([vert(i),vert(i+1),vert(i+2)]);
  for(let plane=lo+step;plane<hi-step/2;plane+=step){const next=[];
   for(const t of tris){const side=t.map(p=>p.c>=plane);if(side[0]===side[1]&&side[1]===side[2]){next.push(t);continue}
    const k=side[0]!==side[1]&&side[0]!==side[2]?0:side[1]!==side[0]&&side[1]!==side[2]?1:2,[p0,p1,p2]=[t[k],t[(k+1)%3],t[(k+2)%3]];
    const a=mix(p0,p1,(plane-p0.c)/(p1.c-p0.c)),b=mix(p0,p2,(plane-p0.c)/(p2.c-p0.c));next.push([p0,a,b],[a,p1,p2],[a,p2,b])}
   tris=next}
  groups.push({start:out.length*3,count:tris.length*3,materialIndex:r.materialIndex});out.push(...tris)}
 const result=new T.BufferGeometry();let o=0;
 names.forEach((n,k)=>{const arr=new Float32Array(out.length*3*sizes[k]);out.forEach((t,i)=>t.forEach((p,j)=>arr.set(p.a.subarray(o,o+sizes[k]),(i*3+j)*sizes[k])));o+=sizes[k];result.setAttribute(n,new T.BufferAttribute(arr,sizes[k],g.attributes[n].normalized))});
 if(result.attributes.normal){const nm=result.attributes.normal;for(let i=0;i<nm.count;i++){v.fromBufferAttribute(nm,i).normalize();nm.setXYZ(i,v.x,v.y,v.z)}}
 if(geometry.groups.length)groups.forEach(r=>result.addGroup(r.start,r.count,r.materialIndex));
 return result;
}
function bendConductors(list){
 const v=new T.Vector3(),inv=new T.Matrix4(),dir=new T.Matrix3();
 for(const p of list){
  const u=p.userData,ext=u.extend,links=u.links||[];if(!ext&&!links.length)continue;
  const meshes=[];p.traverse(o=>{if(o.isMesh)meshes.push(o)});
  const world=meshes.map(o=>{
   o.geometry=links.some(l=>l.r)?sliceAlong(o.geometry,o.matrixWorld,.012):o.geometry.clone();const pos=o.geometry.attributes.position,pts=[];inv.copy(o.matrixWorld).invert();
   for(let i=0;i<pos.count;i++){v.fromBufferAttribute(pos,i).applyMatrix4(o.matrixWorld);
    if(ext&&(v.getComponent(ext.axis)-ext.from)*Math.sign(ext.to-ext.from)>-3e-4){v.setComponent(ext.axis,v.getComponent(ext.axis)+ext.to-ext.from);const l=v.clone().applyMatrix4(inv);pos.setXYZ(i,l.x,l.y,l.z)}
    pts.push(v.clone())}
   pos.needsUpdate=true;return pts});
  if(!links.length){meshes.forEach(o=>{o.geometry.computeBoundingBox();o.geometry.computeBoundingSphere()});continue}
  const anchors=links.map(l=>({pts:l.p.map(q=>new T.Vector3(...q)),d:new T.Vector3(l.d[0],l.d[2],-l.d[1]),s:l.s||0,r:l.r}));
  const dist=(a,q)=>{let m=Infinity;for(const c of a.pts)m=Math.min(m,c.distanceToSquared(q));return Math.sqrt(m)};
  // A link with a reach (r) bends only that neck; otherwise the whole bar eases.
  const far=anchors.map(a=>{let m=1e-6;for(const pts of world)for(const q of pts)m=Math.max(m,dist(a,q));return a.r?Math.min(a.r,m):m});
  const steps=[...anchors.map(a=>a.s),...anchors.map(()=>u.explodeStep||0)];let reach=0;
  meshes.forEach((o,mi)=>{
   dir.setFromMatrix4(inv.copy(o.matrixWorld).invert());const g=o.geometry,n=g.attributes.position.count,targets=anchors.flatMap(()=>[0,0]).map(()=>new Float32Array(n*3));
   world[mi].forEach((q,i)=>{
    let w=anchors.map((a,j)=>1-smooth(dist(a,q)/far[j]));const sum=w.reduce((x,y)=>x+y,0);if(sum>1)w=w.map(x=>x/sum);
    anchors.forEach((a,j)=>{v.copy(a.d).multiplyScalar(w[j]*EXPLODE_SCALE).applyMatrix3(dir);targets[j].set([v.x,v.y,v.z],i*3);v.copy(u.delta).multiplyScalar(-w[j]*EXPLODE_SCALE).applyMatrix3(dir);targets[anchors.length+j].set([v.x,v.y,v.z],i*3)});
   });
   // The bounding box stays the assembled one (overall size); bent meshes skip culling.
   g.morphAttributes={};g.computeBoundingBox();g.computeBoundingSphere();
   g.morphAttributes.position=targets.map(t=>new T.Float32BufferAttribute(t,3));g.morphTargetsRelative=true;o.updateMorphTargets();o.frustumCulled=false;
   reach=Math.max(reach,...anchors.map(a=>(a.d.length()+u.delta.length())*EXPLODE_SCALE));g.boundingSphere.radius+=reach/o.matrixWorld.getMaxScaleOnAxis();
  });
  u.bend={meshes,steps};
 }
}
let coreDetail=false;
const loader=new GLTFLoader();let model,parts=[],demoParts=[],index=0,variantIndex=0,selected=null,amount=0,target=0,ghost=false,token=0,dirty=true,tourParts=[],tourOrder=[],tourCursor=0,tourLast=0,flowGroup=null,flowCurves=[],flowMarkers=[],flowActive=false,flowElapsed=0,flowLastFrame=0,canvasW=0,canvasH=0,tourLabels=[],tourGroups=[];
const scratch=new T.Vector3();
const FLOW_DETAIL_HOLD=10000,TOUR_DETAIL_HOLD=12000;
const current=()=>catalog[index],variant=()=>current().variants[variantIndex];
const building=()=>current().slug==='connected-system'&&variant().key==='building';
const cleanName=name=>name.replaceAll('_',' ').replace(/\.?\d{3}$/,'');
function listCatalog(){
 const query=$('#search').value.toLowerCase();$('#catalog').innerHTML=catalog.map((p,i)=>p.name.toLowerCase().includes(query)?`<button class="product ${index===i?'selected':''}" data-product="${i}"><img src="${BASE}thumbs/${p.slug}.webp" loading="lazy" decoding="async" alt="" onerror="this.style.visibility='hidden'"><span><small>${String(i+1).padStart(2,'0')}</small>${p.name}</span><em>↗</em></button>`:'').join('');
}
$('#catalog').onclick=e=>{const b=e.target.closest('[data-product]');if(b)load(+b.dataset.product)};
$('#parts').onclick=e=>{const b=e.target.closest('[data-part]');if(b)select(parts[+b.dataset.part])};
$('#groups').onclick=e=>{const b=e.target.closest('[data-group]');if(!b)return;const key=b.dataset.group;focusKey=focusKey===key?null:key;selected=null;listParts();appearance()};
// ---- Details panel: what the product is, how it comes apart, what is inside ----
// One plain sentence on what each product does (general busway function, no ratings).
const ABOUT={
 'feeder':'A straight busway length that carries power from one point to another.',
 'plug-in-feeder':'A straight length with outlet windows, so tap-off units can plug in along the run.',
 'edgewise-elbow':'Turns the run 90° sideways, with the bars standing on edge.',
 'edgewise-offset':'Steps the run sideways around an obstacle, then carries on straight.',
 'edgewise-tee':'Splits one run into a branch, sideways, through a junction housing.',
 'flatwise-elbow':'Turns the run 90° up or down, with the bars lying flat.',
 'flatwise-offset':'Steps the run up or down around an obstacle, then carries on straight.',
 'flatwise-tee':'Splits one run into a branch, up or down.',
 'flange-end':'Connects the busway to a switchboard or transformer through a bolted flange.',
 'end-feed-box':'A box where incoming supply cables connect to the end of the run.',
 'end-cover':'Closes and seals the open end of the last length.',
 'combination-elbow':'Turns sideways and then rises, in one fitting.',
 'reducer':'Joins a larger busway section to a smaller one.',
 'transposition':'Changes the order of the bars partway along the run.',
 'expansion':'Lets a long run grow and shrink with temperature without straining the joints.',
 'tap-off':'Plugs into an outlet to take power off the run for a local load.',
 'horizontal-support':'Hangs a horizontal run from the structure on threaded rods.',
 'fixed-support':'Holds a vertical riser fixed at a floor.',
 'spring-support':'Carries the weight of a vertical riser on springs, so it can move a little.',
 'joint':'The bolted pack that joins two busway lengths so power flows across.',
 'wall-flange':'Closes the gap where the busway passes through a wall or floor.',
 'indoor-joint':'Covers that close over a joint to protect it indoors.',
 'outdoor-cover':'An extra weather shell over the joint covers for outdoor runs.',
 'connected-system':'A vertical riser with tap-off units plugged in, showing how power reaches each floor.'};
const GROUPS=[['fixing','Fixings','#8e9aa4'],['enclosure','Housing','#7d8f9e'],['conductor','Conductors','#bc7646'],['insulation','Insulation','#303b43'],['connection','Connectors','#d3a529'],['protection','Switchgear','#b6232e'],['support','Supports','#66757e']];
const groupOf=p=>p.userData.hardwareRole||p.userData.illustrativeHardware?'fixing':p.userData.kind||'other';
const groupInfo=k=>GROUPS.find(g=>g[0]===k)||[k,k.charAt(0).toUpperCase()+k.slice(1),'#9aaabb'];
// Short base name: last " · " segment without copy suffix or trailing number.
const baseName=p=>{const n=cleanName(p.name).split(' · ').pop().replace(/\s+\d+$/,'').replace(/\s*\(.*\)$/,'').trim();return n.charAt(0).toUpperCase()+n.slice(1)};
let focusKey=null;
function summary(){
 $('#part-title').textContent=building()?'Building Power Distribution':current().slug==='connected-system'?'Vertical Plug-In Connection':current().name;$('#part-desc').textContent=variant().label;
 $('#pd-what').textContent=ABOUT[current().slug]||'';
 $('#pd-basis').innerHTML=wantFactory&&shell?'<i class="ok"></i>LINKK original factory file':current().cad&&variant().key===''?'':'<i></i>Reconstructed from brochure photos';
 if(!wantFactory&&parts.some(p=>p.userData.factoryDerived)){
  const format=['plug-in-feeder','transposition'].includes(current().slug)?'STL':'STEP';
  $('#pd-basis').textContent='LINKK '+format+' geometry · inferred separable components';
 }
 if(['standard-front','standard-both'].includes(variant().key)){
  $('#pd-what').textContent='A 3 metre plug-in run with outlet centres at 600 mm intervals.';
  $('#pd-basis').textContent='LINKK slide 18 · representative outlet construction';
 }
 if(variant().key==='large'){
  $('#pd-what').textContent='A larger tap-off enclosure with two sets of contacts for double plug-in outlets.';
  $('#pd-basis').textContent='LINKK slide 20 · representative internal contacts';
 }
 if(building()){
  $('#pd-what').textContent='Follow the transformer and switchboard supply through the busduct network to the risers and connected equipment.';
  $('#pd-basis').textContent='LINKK slide 13 · illustrative system layout';
 }
 renderPresentationDetails($('#presentation-details'),current().slug,variant().key,$('#material').value,BASE);
 const packs=variant().key==='double-pack'?2:variant().key==='triple-pack'?3:0;
 if(packs && ['feeder','plug-in-feeder'].includes(current().slug)){
  const plug=current().slug==='plug-in-feeder';
  $('#pd-what').textContent=`${packs} conductor packs share one housing with intermediate dividers.${plug?' The plug-in outlet is on the outer face.':''}`;
  $('#pd-basis').textContent=plug?'Brochure section · illustrative outlet layout':'Brochure section · representative dimensions';
 }
}
function listParts(){
 const counts=new Map();for(const p of parts){const g=groupOf(p);counts.set(g,(counts.get(g)||0)+1)}
 const order=GROUPS.map(g=>g[0]).filter(k=>counts.has(k)).concat([...counts.keys()].filter(k=>!GROUPS.some(g=>g[0]===k)));
 $('#groups').innerHTML=order.map(k=>{const [,label,color]=groupInfo(k);return `<button class="group ${focusKey===k?'on':''}" data-group="${k}"><i style="background:${color}"></i><span>${label}</span><b>${counts.get(k)}</b></button>`}).join('');
 // Parts of the chosen group, one row per distinct name.
 if(focusKey){const rows=new Map();parts.forEach((p,i)=>{if(groupOf(p)!==focusKey)return;const n=baseName(p),r=rows.get(n);if(r)r.count++;else rows.set(n,{i,count:1,material:p.userData.material||''})});
  $('#parts').innerHTML=[...rows].map(([n,r])=>`<button class="part" data-part="${r.i}"><span>${n}<small>${r.material}</small></span>${r.count>1?`<em>×${r.count}</em>`:''}</button>`).join('')}
 else $('#parts').innerHTML='';
 const p=selected;$('#picked').hidden=!p;$('#showall').hidden=!p&&!focusKey;
 if(p){const g=groupInfo(groupOf(p)),host=p.userData.fixedTo||p.userData.hostPart;
  $('#picked').innerHTML=`<div class="picked"><i style="background:${g[2]}"></i><div><strong>${cleanName(p.name)}</strong><small>${p.userData.material||g[1]}</small><span>${g[1]}${host?` · holds ${cleanName(host)}`:''}</span></div></div>`}
}
function appearance(){
 const focus=selected?null:focusKey;
 for(const p of parts){
  const faded=selected?p!==selected:focus?groupOf(p)!==focus:false,xray=ghost&&p.userData.kind==='enclosure',featured=p===selected||tourParts.includes(p);
  const opacity=faded?.08:xray?.10:1,transparent=opacity<1;
  for(const m of p.userData.materials){
   // Only `transparent` rebuilds the shader program; opacity and emissive are
   // uniforms. Flagging needsUpdate unconditionally recompiled every material
   // on every selection and on every tour step.
   if(m.transparent!==transparent){m.transparent=transparent;m.depthWrite=!transparent;m.needsUpdate=true}
   m.opacity=opacity;m.emissive?.set(featured?0x3a1711:0x000000);m.emissiveIntensity=featured?.32:1;
  }
 }dirty=true;
}
function select(p){selected=selected===p?null:p;dirty=true;if(selected){$('#picked').scrollIntoView?.({block:'nearest',behavior:'smooth'})}appearance();listParts()}
function setMaterial(){
 if(!model)return;
 const coreColor=$('#material').value==='aluminium'?'#bbc4cc':'#b46e43';
 for(const p of parts){
  const coating=p.userData.compactPack&&p.userData.kind==='insulation'&&(p.userData.coating||/epoxy coating/i.test(cleanName(p.name)));
  p.visible=!wantFactory&&!(coreDetail&&coating);
  p.traverse(o=>{if(o.isMesh)for(const m of Array.isArray(o.material)?o.material:[o.material]){
   if(/^core(?:\.|$)/.test(m.name))m.color.set(p.userData.compactPack&&!coreDetail?'#202328':coreColor);
   else if(/^epoxy(?:\.|$)/.test(m.name)){
    const reveal=coreDetail&&p.userData.compactPack&&(p.userData.factoryDerived&&p.userData.kind==='conductor'||/transition conductor|plated palm/i.test(cleanName(p.name)));
    m.color.set(reveal?coreColor:'#202328');m.metalness=reveal?.72:.06;m.roughness=reveal?.34:.55;
   }
   else if(/^black(?:\.|$)/.test(m.name)){m.color.set('#292d32');m.metalness=.06;}
  }});
 }
 dirty=true;
}
function showCoreDetail(on){coreDetail=on;$('#core-detail').classList.toggle('active',coreDetail);setMaterial();if(coreDetail)$('#hint').textContent='Illustrative core material view · insulation revealed';else $('#hint').textContent='Drag to orbit · Scroll to zoom · Select a component'}
$('#core-detail').onclick=()=>showCoreDetail(!coreDetail);
// Near and far planes hug the model at the current camera distance. A fixed,
// tiny near plane left almost no depth precision once zoomed out, so nearby
// surfaces such as covers over housings flickered through each other.
const clipSphere=new T.Sphere(new T.Vector3(),1);
function clip(){const r=clipSphere.radius*1.2,d=camera.position.distanceTo(clipSphere.center),near=Math.max(r/1000,d-r),far=d+r;
 if(Math.abs(near-camera.near)>near*1e-3||Math.abs(far-camera.far)>far*1e-3){camera.near=near;camera.far=far;camera.updateProjectionMatrix()}}
function fit(direction=new T.Vector3(-1.35,1.15,1.9)){
 if(!model)return;const positions=parts.map(p=>p.position.clone());parts.forEach(p=>place(p,target));model.updateMatrixWorld(true);
 const box=new T.Box3();if(wantFactory&&shell)box.setFromObject(shell);else for(const p of parts)box.expandByObject(p);const center=box.getCenter(new T.Vector3()),size=box.getSize(new T.Vector3());
 const q=new T.Quaternion().setFromRotationMatrix(new T.Matrix4().lookAt(direction,new T.Vector3(),new T.Vector3(0,1,0))),inverse=q.clone().invert();
 let width=0,height=0,depth=0;for(const x of [box.min.x,box.max.x])for(const y of [box.min.y,box.max.y])for(const z of [box.min.z,box.max.z]){const v=new T.Vector3(x,y,z).sub(center).applyQuaternion(inverse);width=Math.max(width,Math.abs(v.x)*2);height=Math.max(height,Math.abs(v.y)*2);depth=Math.max(depth,Math.abs(v.z))}
 const distance=Math.max(height/(building()?.84:.67),width/(camera.aspect*(building()?.94:.84)))/(2*Math.tan(T.MathUtils.degToRad(camera.fov/2)))+depth*(building()?.3:1);
 controls.target.copy(center);camera.position.copy(center).addScaledVector(direction.normalize(),distance*1.08);// Depth range for clip(): the sphere around every position the parts reach
 // between assembled and fully exploded.
 const reach=box.clone();for(const t of [0,1]){parts.forEach(p=>place(p,t));model.updateMatrixWorld(true);for(const p of parts)reach.expandByObject(p)}reach.getBoundingSphere(clipSphere);
 camera.updateProjectionMatrix();controls.update();parts.forEach((p,i)=>{place(p,amount);p.position.copy(positions[i])});clip();dirty=true;
}
function dispose(root){root.traverse(o=>{o.geometry?.dispose();if(o.material)for(const m of Array.isArray(o.material)?o.material:[o.material])m.dispose()})}
function clearFlow(){flowGroup=null;flowCurves=[];flowMarkers=[];flowLines=[];flowActive=false;flowElapsed=0;flowLastFrame=0;$('#flow-story').hidden=true;$('#flow-toggle').hidden=true;$('#flow-toggle').textContent='Pause energy flow'}
// Each path follows the same centreline used by the Blender application model.
const diagramPoint=([x,y,z])=>new T.Vector3(x*.1,z*.1,-y*.1);
const buildingPaths=[
 {stage:0,points:[[25,1,1],[25,1,4.4],[10,1,4.4],[10,-10,4.4],[10,-10,0]]},
 {stage:1,points:[[6,-10,0],[6,-10,6.8],[6,-3,6.8],[0,-3,6.8]]},
 {stage:2,points:[[6,-10,2.7],[6,-10,4.22],[-13,-10,4.22],[-13,-3,4.22],[-13,-3,29.8]]},
 {stage:2,points:[[0,-3,6.8],[0,-3,35.8]]},
 {stage:2,points:[[0,-3,6.8],[0,9,6.8],[13,9,6.8],[13,9,28]]},
 ...[-13,0,13].flatMap(x=>[16,25].map(z=>({stage:3,points:[[x,x===13?9:-3,z],[x,(x===13?9:-3)-3,z]]}))),
 {stage:4,points:[[-13,-3,25],[-13,-9,25]]},
 {stage:4,points:[[13,9,28],[13,15,28]]}
];
const riserPaths=[
 {stage:0,points:[[0,0,-8.2],[0,0,8.2]]},
 {stage:1,points:[[0,0,3.45],[0,-3.4,3.45]]},
 {stage:1,points:[[0,0,-.65],[0,-3.4,-.65]]},
 {stage:4,points:[[0,0,-5.05],[0,-3.4,-5.05]]}
];
const flowStages=()=>building()?[
 'Transformer supplies the main switchboard',
 'Outgoing feeder carries power to the tee',
 'Tee and cable-fed branches supply the three risers',
 'Plug-in outlets connect tap-off units at each level',
 'Busduct branches feed the chiller and sub switchboard'
]:[
 'Incoming supply energises the vertical riser',
 'Installed tap-off units receive power through the outlets',
 'The third tap-off aligns with the guide port',
 'Interlocking clamps secure the tap-off unit',
 'Power transfers through the engaged contacts to the local load'
];
let flowLines=[];
function setupFlow(){
 flowGroup=new T.Group();flowGroup.name='Animated schematic energy flow';
 const paths=building()?buildingPaths:riserPaths;
 flowCurves=paths.map(({points})=>new T.CurvePath());
 paths.forEach(({points},i)=>{const v=points.map(diagramPoint);for(let k=1;k<v.length;k++)flowCurves[i].add(new T.LineCurve3(v[k-1],v[k]))});
 const lineMaterial=new T.LineBasicMaterial({color:0x009fd7,transparent:true,opacity:.85,depthTest:false});
 const pulseMaterial=new T.MeshBasicMaterial({color:0x59dcff,depthTest:false});
 const haloMaterial=new T.MeshBasicMaterial({color:0x21c9ff,transparent:true,opacity:.28,depthWrite:false,depthTest:false});
 const radius=building()?.029:.013;
 const coreGeo=new T.SphereGeometry(radius,12,8),haloGeo=new T.SphereGeometry(radius*1.9,12,8);
 flowLines=[];
 flowCurves.forEach((curve,path)=>{
  const line=new T.Line(new T.BufferGeometry().setFromPoints(curve.getPoints(80)),lineMaterial.clone());
  line.renderOrder=10;flowGroup.add(line);flowLines.push(line);
  const count=Math.max(1,Math.min(8,Math.ceil(curve.getLength()/(building()?.42:.24))));
  for(let i=0;i<count;i++){
   const marker=new T.Group(),core=new T.Mesh(coreGeo,pulseMaterial),halo=new T.Mesh(haloGeo,haloMaterial);
   core.renderOrder=12;halo.renderOrder=11;marker.add(core,halo);marker.userData={path,offset:i/count};flowGroup.add(marker);flowMarkers.push(marker)
  }
 });
 model.add(flowGroup);flowActive=true;flowElapsed=0;flowLastFrame=0;
 $('#flow-stage').textContent=flowStages()[0];
 const labels=building()?['TRANSFORMER','BOARD','TEE','RISERS','LOADS']:['SOURCE','RISER','OUTLET','TAP-OFF','LOAD'];
 $('.flow-route').innerHTML=labels.map(label=>'<b>'+label+'</b>').join('<i>→</i>');
 $('#flow-story').hidden=false;$('#flow-toggle').hidden=false;
}
function flowStageIndex(){return Math.floor(flowElapsed/FLOW_DETAIL_HOLD)%flowStages().length}
function updateFlow(time){
 if(!flowGroup)return;
 // Pause keeps the current step visible; exploded views hide the electrical path.
 if(flowActive&&amount<.01){if(flowLastFrame)flowElapsed+=Math.min(time-flowLastFrame,100);flowLastFrame=time}else flowLastFrame=0;
 flowGroup.visible=amount<.01;
 const stage=flowStageIndex(),paths=building()?buildingPaths:riserPaths;
 flowLines.forEach((line,i)=>line.visible=paths[i].stage<=stage);
 for(const marker of flowMarkers){
  const {path,offset}=marker.userData,curve=flowCurves[path];
  marker.visible=flowLines[path].visible;
  const t=(flowElapsed*.00025/curve.getLength()+offset)%1;
  marker.position.copy(curve.getPointAt(t));
 }
 $('#flow-progress-bar').style.width=((flowElapsed%FLOW_DETAIL_HOLD)/FLOW_DETAIL_HOLD*100)+'%';
 const caption=flowStages()[stage];if($('#flow-stage').textContent!==caption)$('#flow-stage').textContent=caption;
}
function updateConnectionDemo(){
 if(!demoParts.length||amount>.01)return;
 const cycle=(flowElapsed%(FLOW_DETAIL_HOLD*5))/FLOW_DETAIL_HOLD;
 const travel=cycle<2?0:cycle<3?smooth(cycle-2):1;
 for(const p of demoParts)p.position.addScaledVector(p.userData.demoAttach,travel);
}
function tourSequence(){const kinds=['connection','conductor','insulation','enclosure','protection','support'],groups=Object.fromEntries(kinds.map(k=>[k,parts.filter(p=>p.userData.kind===k)])),result=[];for(let row=0;result.length<parts.length;row++){let added=false;for(const kind of kinds)if(groups[kind][row]){result.push(groups[kind][row]);added=true}if(!added)break}return result}
function clearTourLabels(){tourParts=[];tourLabels=[];tourGroups=[];$('#tour-labels').replaceChildren();$('#tour-lines').replaceChildren();appearance()}
function buildTourGroup(){if(!tourOrder.length)return;tourParts=tourOrder.slice(tourCursor,tourCursor+3);const labels=document.createDocumentFragment(),lines=document.createDocumentFragment();tourParts.forEach((part,i)=>{const label=document.createElement('div');label.className='tour-callout';label.dataset.tour=String(i);const n=document.createElement('b');n.textContent=String(tourOrder.indexOf(part)+1).padStart(2,'0');const copy=document.createElement('span');const title=document.createElement('strong');title.textContent=cleanName(part.name);const detail=document.createElement('small');detail.textContent=part.userData.description||part.userData.material||'Reconstructed component';copy.append(title,detail);label.append(n,copy);labels.append(label);const group=document.createElementNS('http://www.w3.org/2000/svg','g');group.dataset.tour=String(i);const line=document.createElementNS('http://www.w3.org/2000/svg','line'),dot=document.createElementNS('http://www.w3.org/2000/svg','circle');dot.setAttribute('r','4');group.append(line,dot);lines.append(group)});$('#tour-labels').replaceChildren(labels);$('#tour-lines').replaceChildren(lines);
 // Measured once per tour step. Reading offsetWidth/offsetHeight inside the
 // frame loop forced a synchronous layout on every frame.
 tourLabels=[...$('#tour-labels').children];for(const l of tourLabels){l.w=l.offsetWidth;l.h=l.offsetHeight}
 tourGroups=[...$('#tour-lines').children].map(g=>({line:g.querySelector('line'),dot:g.querySelector('circle')}));
 $('#tour-count').textContent=`${tourCursor+1}–${tourCursor+tourParts.length} / ${tourOrder.length}`;appearance();dirty=true}
function startAutoTour(reset=true){if(!parts.length)return;selected=null;summary();listParts();$('#auto-tour').hidden=false;tourOrder=tourSequence();if(reset)tourCursor=0;tourLast=performance.now();buildTourGroup();$('#spin').textContent='Stop detail tour'}
function stopAutoTour(){clearTourLabels();$('#auto-tour').hidden=true;$('#spin').textContent='Detail tour';dirty=true}
function updateTourOverlay(){
 if(!touring||!tourParts.length)return;
 const w=canvasW,h=canvasH;
 // Cached part centre + cached canvas size: no getBoundingClientRect, no
 // offsetWidth, and no Box3.setFromObject rebuild per label per frame.
 tourParts.forEach((part,i)=>{
  const label=tourLabels[i],refs=tourGroups[i];if(!label||!refs)return;
  scratch.copy(part.userData.center).applyMatrix4(part.matrixWorld).project(camera);
  const ax=(scratch.x*.5+.5)*w,ay=(-scratch.y*.5+.5)*h;
  const right=ax<w/2,labelX=right?w-label.w-20:20,slots=[h*.30,h*.50,h*.70],labelY=Math.max(100,Math.min(h-label.h-100,slots[i]));
  label.style.transform=`translate3d(${labelX}px,${labelY}px,0)`;label.classList.toggle('right',right);
  const endX=right?labelX:labelX+label.w,endY=labelY+label.h/2;
  refs.line.setAttribute('x1',ax);refs.line.setAttribute('y1',ay);refs.line.setAttribute('x2',endX);refs.line.setAttribute('y2',endY);refs.dot.setAttribute('cx',ax);refs.dot.setAttribute('cy',ay);
 });
}
function chrome(){
 const system=current().slug==='connected-system';
 $('#dims-show').hidden=building();$('#dims-toggle').hidden=building();
 $('#title').textContent=building()?'Building Power Distribution':current().slug==='connected-system'?'Vertical Plug-In Connection':current().name;$('#category').textContent=variant().label;$('#number').textContent=`PRODUCT ${String(index+1).padStart(2,'0')} / ${catalog.length}`;
 $('#hint').textContent=system?'Follow the cyan energy path · Drag to orbit · Scroll to zoom':'Drag to orbit · Scroll to zoom · Select a component';
 $('#variant').innerHTML=current().variants.map((v,i)=>`<option value="${i}" ${i===variantIndex?'selected':''}>${v.label}</option>`).join('');$('#variant-field').hidden=current().variants.length<2;
 const ref=BASE+'references/web/'+variant().photo.replace(/\.jpg$/i,'.webp');$('#ref').src=ref;$('#reference-large').src=ref;
 summary();listParts();listCatalog();
 $('#catalog .selected')?.scrollIntoView({block:'nearest'});
}
async function load(i,v=0){
 const mine=++token;index=i;variantIndex=v;selected=null;focusKey=null;amount=target=0;ghost=false;$('#range').value=0;$('#ghost').classList.remove('active');$('#assemble').classList.add('active');$('#explode').classList.remove('active');
 wantFactory=false;
 coreDetail=false;$('#core-detail').classList.remove('active');$('#core-detail').hidden=true;
 clearTourLabels();$('#auto-tour').hidden=true;clearFlow();
 if(model){scene.remove(model);dispose(model)}model=null;shell=null;parts=[];demoParts=[];clearDims();if(building()){dimsOn=false;$('#dims-toggle').classList.remove('active');$('#dims-show').classList.remove('active');$('#dims-show').textContent='Show on model'}modelBox=null;$('#dims').innerHTML='';chrome();$('#loading').hidden=false;$('#loading').textContent='Loading reconstruction…';
 try{
  // The reconstructed models have checked fastener holes and staged removal.
  // Keep the exact, fused supplier mesh available as a separate original view.
  const hasFactory=!!current().cad&&variant().key==='';
  const slug=current().slug;
  const original=hasFactory&&import.meta.env.DEV?loader.loadAsync(BASE+'cad/'+slug+'.glb').catch(()=>null):Promise.resolve(null);
  // All factory-supplied reference assemblies use the separated original geometry locally.
  const factoryAssembly=hasFactory&&import.meta.env.DEV;
  const interactive=factoryAssembly
   ?loader.loadAsync(BASE+'cad/site/'+slug+'-factory.glb').catch(()=>loader.loadAsync(BASE+'models/'+variant().file))
   :loader.loadAsync(BASE+'models/'+variant().file);
  const [gltf,factory]=await Promise.all([interactive,original]);
  if(mine!==token){dispose(gltf.scene);if(factory)dispose(factory.scene);return}
  model=new T.Group();model.name=current().name;model.userData={source:building()?'LINKK Busway presentation · slide 13':'IMG20260917'+variant().photo,variant:variant().label,accuracy:'Photo reconstruction; estimated unlabelled dimensions'};model.add(gltf.scene);model.updateMatrixWorld(true);
  shell=factory?.scene||null;
  if(shell){
   const finish=new T.MeshStandardMaterial({color:0x9ba3ae,metalness:.55,roughness:.42});
   shell.traverse(o=>{if(o.isMesh){const old=Array.isArray(o.material)?o.material:[o.material];old.forEach(m=>m.dispose());o.material=finish}});
   shell.visible=false;model.add(shell);
  }
  $('#factory-toggle').hidden=!shell;
  const components=[];gltf.scene.traverse(o=>{if(o.userData.component)components.push(o)});const order=['enclosure','connection','protection','support','conductor','insulation'];components.sort((a,b)=>order.indexOf(a.userData.kind)-order.indexOf(b.userData.kind));
  explodeSteps=1;
  for(const p of components){const d=p.userData.delta||[0,0,0],a=p.userData.demoAttach,h=p.userData.hostDelta;model.attach(p);p.userData.base=p.position.clone();p.userData.delta=new T.Vector3(d[0],d[2],-d[1]);
  if(h){p.userData.hostDelta=new T.Vector3(h[0],h[2],-h[1]);p.userData.ownDelta=p.userData.delta.clone().sub(p.userData.hostDelta)}explodeSteps=Math.max(explodeSteps,(p.userData.explodeStep||0)+1);if(a){p.userData.demoAttach=new T.Vector3(...a);demoParts.push(p)}
  // One clone per (part, source material) instead of one per mesh. Parts still
  // fade independently, but the renderer stops switching material state on
  // every one of the ~230 meshes in a model.
  const clones=new Map(),materials=[];
  p.traverse(o=>{if(!o.isMesh)return;const list=(Array.isArray(o.material)?o.material:[o.material]).map(m=>{let c=clones.get(m);if(!c){c=m.clone();clones.set(m,c);materials.push(c)}return c});o.material=list.length===1?list[0]:list});
  p.userData.materials=materials;
  p.updateMatrixWorld(true);p.userData.center=p.worldToLocal(new T.Box3().setFromObject(p).getCenter(new T.Vector3()));
  parts.push(p)}
  if(parts.some(p=>p.userData.factoryDerived)){model.userData.source='LINKK supplier '+(['plug-in-feeder','transposition'].includes(slug)?'STL':'STEP')+' · '+current().name;model.userData.accuracy='Factory geometry; separation and coating boundaries inferred';}
  bendConductors(parts);
  $('#core-detail').hidden=!parts.some(p=>p.userData.compactPack||p.userData.factoryDerived&&p.userData.kind==='conductor');
  coreDetail=!$('#core-detail').hidden&&$('#material').value!=='normal';$('#core-detail').classList.toggle('active',coreDetail);
  gltf.scene.removeFromParent();if(current().slug==='connected-system')setupFlow();scene.add(model);setMaterial();chrome();fit(building()?new T.Vector3(-1.3,.95,1.9):current().slug==='connected-system'?new T.Vector3(-1,.18,2):undefined);listParts();modelBox=assembledBox();renderDims();buildDims();if(touring)startAutoTour();$('#loading').hidden=true;window.dispatchEvent(new CustomEvent('megaduct-loaded',{detail:{slug:current().slug,variant:variant().key}}));
 }catch(e){$('#loading').textContent='Unable to load this model: '+e.message;console.error(e)}
}
// ---- Dimensions: assembled overall size, supplier CAD comparison and on-model dimension lines ----
let wantFactory=false,shell=null;
// LINKK's factory 3D is one solid block, so it is shown whole only while assembled; exploded, X-ray, a selected part
// or the guided tour switch to our clean Blender parts.
function factoryView(){const on=!!shell&&wantFactory;$('#factory-toggle').classList.toggle('active',on);for(const id of ['#explode','#ghost','#spin','#core-detail'])$(id).disabled=on;$('#range').disabled=on;$('#factory-toggle').textContent=on?'Return to interactive model':'LINKK original file';$('#factory-toggle').title=on?'Showing LINKK\'s original file. It is one welded piece, so it cannot be exploded. Click to go back to the model.':'Show LINKK\'s original factory file (closed view only)';if(!shell||shell.visible===on)return;shell.visible=on;if(on)for(const p of parts)p.visible=false;else setMaterial();dirty=true}
$('#factory-toggle').onclick=()=>{wantFactory=!wantFactory;if(wantFactory){selected=null;focusKey=null;ghost=false;$('#ghost').classList.remove('active');if(touring){touring=false;$('#spin').classList.remove('active');stopAutoTour();syncRotate()}separation(0);amount=0}factoryView();modelBox=wantFactory&&shell?new T.Box3().setFromObject(shell):assembledBox();renderDims();buildDims();chrome()};
let dimsOn=false,dimGroup=null,dimLabels=[],modelBox=null;
const dimMat=new T.LineBasicMaterial({color:'#c8102e',depthTest:false,transparent:true});
const mm=v=>Math.round(v*1000);
function assembledBox(){
 const pos=parts.map(p=>p.position.clone());parts.forEach(p=>p.position.copy(p.userData.base));model.updateMatrixWorld(true);
 const box=new T.Box3();for(const p of parts){if(!p.userData.illustrativeHardware)box.expandByObject(p)}parts.forEach((p,i)=>p.position.copy(pos[i]));model.updateMatrixWorld(true);return box;
}
function renderDims(){
 if(building()){$('#dims').innerHTML='<p class="spec-note">Representative building layout from slide 13.</p>';return}
 if(!modelBox){$('#dims').innerHTML='';return}
 const s=modelBox.getSize(new T.Vector3()),m=[mm(s.x),mm(s.y),mm(s.z)],cad=variant().key===''?current().cad:null,diff=cad?Math.max(...cad.size.map((v,i)=>Math.abs(v-m[i]))):null;
 $('#dims').innerHTML=`<div class="dim-tiles">${['Length','Height','Width'].map((l,i)=>`<div><b>${m[i].toLocaleString('en')}</b><span>${l} · mm</span></div>`).join('')}</div>`+
  (cad?`<div class="dim-match ${diff<=5?'ok':'off'}">${diff<=5?'✓ Matches LINKK factory drawing':`Differs from factory drawing by up to ${diff} mm`}</div>`:`<div class="dim-match est">Measured from our model${current().cad?'':' · estimated from photos'}</div>`);
}
function clearDims(){if(dimGroup){scene.remove(dimGroup);dimGroup.geometry.dispose();dimGroup=null}dimLabels=[];$('#dim-labels').replaceChildren();dirty=true}
function buildDims(){
 clearDims();if(!dimsOn||!modelBox)return;
 const {min:n,max:x}=modelBox,s=modelBox.getSize(new T.Vector3()),off=Math.max(s.x,s.y,s.z)*.09,pts=[],labels=[];
 const add=(a,b,dir,text)=>{pts.push(a,b);for(const p of [a,b])pts.push(p.clone().addScaledVector(dir,-off),p.clone().addScaledVector(dir,off*.18));labels.push({p:a.clone().add(b).multiplyScalar(.5),text})};
 add(new T.Vector3(n.x,n.y,x.z+off),new T.Vector3(x.x,n.y,x.z+off),new T.Vector3(0,0,1),`L ${mm(s.x)} mm`);
 add(new T.Vector3(x.x+off,n.y,x.z),new T.Vector3(x.x+off,x.y,x.z),new T.Vector3(1,0,0),`H ${mm(s.y)} mm`);
 add(new T.Vector3(x.x+off,n.y,n.z),new T.Vector3(x.x+off,n.y,x.z),new T.Vector3(1,0,0),`W ${mm(s.z)} mm`);
 dimGroup=new T.LineSegments(new T.BufferGeometry().setFromPoints(pts),dimMat);dimGroup.renderOrder=999;scene.add(dimGroup);
 for(const l of labels){l.el=document.createElement('span');l.el.textContent=l.text;$('#dim-labels').append(l.el)}
 dimLabels=labels;dirty=true;
}
function updateDims(){
 if(!dimGroup)return;const show=amount<.02;dimGroup.visible=show;$('#dim-labels').style.visibility=show?'visible':'hidden';if(!show)return;
 for(const l of dimLabels){scratch.copy(l.p).project(camera);l.el.style.transform=`translate(${(scratch.x*.5+.5)*canvasW}px,${(-scratch.y*.5+.5)*canvasH}px) translate(-50%,-50%)`}
}
$('#dims-toggle').onclick=$('#dims-show').onclick=()=>{dimsOn=!dimsOn;$('#dims-toggle').classList.toggle('active',dimsOn);$('#dims-show').classList.toggle('active',dimsOn);$('#dims-show').textContent=dimsOn?'Hide on model':'Show on model';if(dimsOn&&target>0)separation(0);buildDims()};
function separation(value){target=value;dirty=true;$('#range').value=value*100;$('#assemble').classList.toggle('active',value===0);$('#explode').classList.toggle('active',value>0)}
// Assembly state changes only move parts. Camera angle, orbit target and zoom
// remain exactly where the user left them until Reset view is requested.
$('#assemble').onclick=()=>separation(0);$('#explode').onclick=()=>separation(1);$('#range').oninput=e=>separation(+e.target.value/100);
$('#ghost').onclick=()=>{ghost=!ghost;$('#ghost').classList.toggle('active',ghost);appearance()};$('#section').onclick=()=>fit(new T.Vector3(-1,0,.001));$('#reset').onclick=()=>fit(building()?new T.Vector3(-1.3,.95,1.9):current().slug==='connected-system'?new T.Vector3(-1,.18,2):undefined);$('#spin').onclick=()=>{touring=!touring;$('#spin').classList.toggle('active',touring);syncRotate();if(touring)startAutoTour();else stopAutoTour()};$('#rotate').onclick=()=>{spinOn=!spinOn;syncRotate()};
$('#search').oninput=listCatalog;$('#variant').onchange=e=>load(index,+e.target.value);$('#material').onchange=()=>{const b=$('#core-detail'),on=$('#material').value!=='normal';if(!b.hidden&&!b.disabled&&coreDetail!==on)showCoreDetail(on);else setMaterial();renderPresentationDetails($('#presentation-details'),current().slug,variant().key,$('#material').value,BASE)};$('#showall').onclick=()=>{selected=null;focusKey=null;ghost=false;$('#ghost').classList.remove('active');appearance();listParts()};

$('#flow-toggle').onclick=()=>{flowActive=!flowActive;flowLastFrame=0;$('#flow-toggle').textContent=flowActive?'Pause energy flow':'Resume energy flow';dirty=true};
$('#reference-open').onclick=()=>$('#reference-dialog').showModal();$('#reference-close').onclick=()=>$('#reference-dialog').close();$('#reference-dialog').onclick=e=>{if(e.target===$('#reference-dialog'))$('#reference-dialog').close()};
const ray=new T.Raycaster(),pointer=new T.Vector2();let down;
renderer.domElement.addEventListener('pointerdown',e=>down=[e.clientX,e.clientY]);renderer.domElement.addEventListener('pointerup',e=>{if(!model||!down||(wantFactory&&shell)||Math.hypot(e.clientX-down[0],e.clientY-down[1])>5)return;const r=renderer.domElement.getBoundingClientRect();pointer.set((e.clientX-r.left)/r.width*2-1,-(e.clientY-r.top)/r.height*2+1);ray.setFromCamera(pointer,camera);const hit=ray.intersectObjects(parts,true).find(h=>{let p=h.object;while(p.parent&&p.parent!==model)p=p.parent;return p.visible&&!(ghost&&p.userData.kind==='enclosure')});if(hit){let p=hit.object;while(p.parent!==model)p=p.parent;select(p)}});
function resize(){const r=$('#canvas').getBoundingClientRect();if(!r.width||!r.height)return;canvasW=r.width;canvasH=r.height;renderer.setPixelRatio(pixelRatio(r.width,r.height));renderer.setSize(r.width,r.height);camera.aspect=r.width/r.height;camera.updateProjectionMatrix();$('#tour-lines').setAttribute('viewBox',`0 0 ${r.width} ${r.height}`);dirty=true;fit()}
// Coalesced to one resize per frame: a window drag otherwise refit the camera
// and rebuilt the model bounding box on every observer callback.
let resizeQueued=false;
new ResizeObserver(()=>{if(resizeQueued)return;resizeQueued=true;requestAnimationFrame(()=>{resizeQueued=false;resize()})}).observe($('#canvas'));resize();
const requested=new URLSearchParams(location.search);const initialIndex=Math.max(0,catalog.findIndex(p=>p.slug===requested.get('product')));const initialVariant=Math.max(0,catalog[initialIndex].variants.findIndex(v=>v.key===requested.get('variant')));await load(initialIndex,initialVariant);
controls.addEventListener('change',()=>dirty=true);
renderer.setAnimationLoop(time=>{let moving=Math.abs(target-amount)>.0005;if(!moving&&amount!==target){amount=target;dirty=true}const changed=controls.update();if(!dirty&&!moving&&!changed&&!controls.autoRotate&&!flowActive)return;if(moving)amount+=(target-amount)*.12;factoryView();
 if(touring&&time-tourLast>TOUR_DETAIL_HOLD){tourCursor=(tourCursor+tourParts.length)%tourOrder.length;tourLast=time;buildTourGroup()}
 // Rest positions do not change while the user is only orbiting, so rewrite
 // them while the explosion eases, and otherwise only the demo parts that
 // updateConnectionDemo offsets from their base each frame.
 const demo=demoParts.length&&amount<=.01;
 if(moving||dirty)for(const p of parts)place(p,amount);
 else if(demo)for(const p of demoParts)place(p,amount);
 updateFlow(time);updateConnectionDemo();
 // The renderer updates the scene graph itself; only the overlay needs world
 // matrices early, and an unforced update skips the untouched branches.
 if(tourParts.length)model?.updateMatrixWorld();
 updateTourOverlay();updateDims();clip();renderer.render(scene,camera);dirty=false});

// Full screen. Browsers only grant it inside a user gesture, so the viewer
// enters it on the visitor's first click, tap or key press after opening; the
// header button then toggles it, and Esc exits as usual.
{const root=document.documentElement,button=$('#fullscreen');
const active=()=>!!(document.fullscreenElement||document.webkitFullscreenElement);
const enter=()=>{const go=root.requestFullscreen||root.webkitRequestFullscreen;try{go?.call(root)?.catch?.(()=>{})}catch{}};
const leave=()=>{const go=document.exitFullscreen||document.webkitExitFullscreen;try{go?.call(document)?.catch?.(()=>{})}catch{}};
const label=()=>{const on=active();button.textContent=on?'Exit full screen':'Full screen';button.setAttribute('aria-pressed',on)};
if(!(root.requestFullscreen||root.webkitRequestFullscreen))button.hidden=true;
for(const e of ['fullscreenchange','webkitfullscreenchange'])document.addEventListener(e,label);
button.onclick=()=>active()?leave():enter();
const first=e=>{if(e.type==='keydown'&&(e.key==='Escape'||e.repeat))return;document.removeEventListener('pointerup',first,true);document.removeEventListener('keydown',first,true);if(!e.target.closest?.('#fullscreen')&&!active())enter()};
document.addEventListener('pointerup',first,true);document.addEventListener('keydown',first,true);label()}

// Side panels: either rail can be collapsed to give the model the full width.
for(const [side,name] of [['left','products'],['right','details']]){const button=$('#toggle-'+side),panel=$('#'+name+'-panel');
 button.onclick=()=>{const hide=!$('#app').classList.contains('hide-'+side);$('#app').classList.toggle('hide-'+side,hide);panel.inert=hide;button.textContent=(hide?'Show ':'Hide ')+name;button.setAttribute('aria-expanded',!hide);dirty=true};
 button.setAttribute('aria-expanded',true)}
