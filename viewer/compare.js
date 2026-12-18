// Local-only comparison of the supplier SolidWorks exports against the ProductViu rebuilds.
// Supplier CAD lives in public/cad/ (git-ignored, stripped from production builds).
import * as T from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import './compare.css';

const data=await fetch('/cad/compare.json').then(r=>{if(!r.ok)throw Error('Comparison data unavailable');return r.json()});
const $=s=>document.querySelector(s);
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
$('#cmp').innerHTML=`
<header><div class="brand">CRAVE <b>ProductViu</b><span> / CHECK AGAINST FACTORY DRAWING</span></div><div class="tag">PRIVATE · ON THIS COMPUTER ONLY</div><a href="/">← Back to viewer</a></header>
<aside><div class="eyebrow">13 PRODUCTS</div><p class="intro">How far our 3D model is from the factory drawing, before → after the fix. Smaller number = closer match.</p><div id="list"></div></aside>
<main>
 <div class="bar">
  <div class="seg" id="mode"><button data-v="side" class="on">Side by side</button><button data-v="overlay">On top of each other</button></div>
  <div class="seg" id="which"><button data-v="new" class="on">Our model: after fix</button><button data-v="old">Our model: before fix</button></div>
  <div class="seg" id="style"><button data-v="lines" class="on">Factory drawing as red outline</button><button data-v="ghost">Factory drawing as see-through red</button></div>
  <button id="fit">Reset view</button>
 </div>
 <div id="stage"><div class="lbl l" id="lblL">FACTORY DRAWING (LINKK)</div><div class="lbl r" id="lblR">OUR 3D MODEL · AFTER FIX</div><div class="lbl c" id="lblC"></div><div id="busy">Loading…</div></div>
 <p class="hint">Drag to turn · scroll to zoom · right-drag to move. Both sides turn together.</p>
</main>
<section id="notes"></section>`;

const stage=$('#stage'),renderer=new T.WebGLRenderer({antialias:true});renderer.setPixelRatio(Math.min(devicePixelRatio,2));renderer.setScissorTest(true);stage.prepend(renderer.domElement);
const camera=new T.PerspectiveCamera(32,1,.01,100),controls=new OrbitControls(camera,renderer.domElement);controls.enableDamping=true;
function makeScene(){const s=new T.Scene();s.background=new T.Color('#e9edf0');s.add(new T.HemisphereLight('#ffffff','#8a949c',2.2));const d=new T.DirectionalLight('#ffffff',2.4);d.position.set(2,4,3);s.add(d);const d2=new T.DirectionalLight('#ffffff',.9);d2.position.set(-3,1,-2);s.add(d2);return s}
const sceneL=makeScene(),sceneR=makeScene(),sceneO=makeScene();
const loader=new GLTFLoader(),cache={};
const load=url=>cache[url]??=loader.loadAsync(url).then(g=>g.scene);
const cadGrey=new T.MeshStandardMaterial({color:'#aab4bd',metalness:.35,roughness:.45,side:T.DoubleSide});
const ghostMat=new T.MeshBasicMaterial({color:'#e0242f',transparent:true,opacity:.28,depthWrite:false,side:T.DoubleSide});
const lineMat=new T.LineBasicMaterial({color:'#d01c27'});
let state={i:0,mode:'side',which:'new',style:'lines'},token=0,dirty=true;

function cadVariants(root){
 // Grey solid for side-by-side; red edges and red ghost for overlay. Built once per model.
 if(root.userData.v)return root.userData.v;
 const solid=root.clone(true);solid.traverse(o=>{if(o.isMesh)o.material=cadGrey});
 const ghost=root.clone(true);ghost.traverse(o=>{if(o.isMesh){o.material=ghostMat;o.renderOrder=2}});
 const lines=new T.Group();root.updateMatrixWorld(true);
 root.traverse(o=>{if(o.isMesh){const l=new T.LineSegments(new T.EdgesGeometry(o.geometry,28),lineMat);l.applyMatrix4(o.matrixWorld);l.renderOrder=3;lines.add(l)}});
 return root.userData.v={solid,ghost,lines};
}
function clear(s){for(const o of [...s.children])if(!o.isLight)s.remove(o)}
function fit(){
 const box=new T.Box3();for(const s of [sceneL,sceneR,sceneO])s.traverse(o=>{if(o.isMesh)box.expandByObject(o)});
 if(box.isEmpty())return;const c=box.getCenter(new T.Vector3()),r=box.getSize(new T.Vector3()).length()/2;
 // Distance that fits the bounding sphere in the narrower of the two view dimensions.
 const w=stage.clientWidth/(state.mode==='side'?2:1),aspect=w/Math.max(1,stage.clientHeight),dist=r/Math.sin(T.MathUtils.degToRad(camera.fov)/2)/Math.min(1,aspect)*.9;
 camera.position.copy(c).add(new T.Vector3(1,.75,1.25).normalize().multiplyScalar(dist));camera.near=r/50;camera.far=r*50;camera.updateProjectionMatrix();controls.target.copy(c);controls.update();dirty=true;
}
async function show(fitView=true){
 const item=data.items[state.i],t=++token;$('#busy').style.display='block';
 const [cad,mine]=await Promise.all([load(`/cad/${item.slug}.glb`),load(state.which==='new'?`/models/${item.slug}.glb`:`/cad/old/${item.slug}.glb`)]);
 if(t!==token)return;
 const v=cadVariants(cad);[sceneL,sceneR,sceneO].forEach(clear);
 if(state.mode==='side'){sceneL.add(v.solid);sceneR.add(mine)}else{sceneO.add(mine);sceneO.add(state.style==='lines'?v.lines:v.ghost)}
 $('#lblL').style.display=$('#lblR').style.display=state.mode==='side'?'block':'none';$('#lblC').style.display=state.mode==='side'?'none':'block';
 const who=state.which==='new'?'OUR 3D MODEL · AFTER FIX':'OUR 3D MODEL · BEFORE FIX';$('#lblR').textContent=who;$('#lblC').innerHTML=`<i></i> RED = FACTORY DRAWING &nbsp;·&nbsp; GREY = ${who}`;
 $('#busy').style.display='none';if(fitView)fit();dirty=true;notes(item);
}
const dims=a=>a.map(Math.round).join(' × ')+' mm';
function notes(it){
 const better=it.oldMm-it.newMm;
 $('#notes').innerHTML=`<div class="eyebrow">FILE: ${esc(it.cadFile)}</div><h2>${esc(it.name)}</h2>
 <p class="lead">How far off from the factory drawing, on average:</p>
 <div class="score"><div><small>Before fix</small><b>${it.oldMm.toFixed(1)} mm</b></div><span>→</span><div><small>After fix</small><b class="good">${it.newMm.toFixed(1)} mm</b></div></div>
 <p class="sub">${better>0?`${Math.round(better/it.oldMm*100)}% closer to the factory drawing`:'No improvement'}</p>
 <table><tr><th></th><th>Overall size</th></tr><tr><td>Factory drawing</td><td>${dims(it.cadSize)}</td></tr><tr><td>Before fix</td><td>${dims(it.oldSize)}</td></tr><tr><td>After fix</td><td>${dims(it.newSize)}</td></tr></table>
 <h3>What I fixed on this product</h3><ul>${it.changed.map(c=>`<li>${esc(c)}</li>`).join('')}</ul>
 <h3>What I fixed on every product</h3><ul>${data.common.map(c=>`<li>${esc(c)}</li>`).join('')}</ul>
 ${it.remaining.length?`<h3>Still not the same</h3><ul class="warn">${it.remaining.map(c=>`<li>${esc(c)}</li>`).join('')}</ul>`:''}
 <p class="note">${esc(data.source)}</p>`;
}
function list(){
 $('#list').innerHTML=data.items.map((it,i)=>`<button class="${i===state.i?'on':''}" data-i="${i}"><span>${esc(it.name)}</span><small>${it.oldMm.toFixed(1)} → <b>${it.newMm.toFixed(1)} mm</b></small></button>`).join('');
}
$('#list').onclick=e=>{const b=e.target.closest('button');if(!b)return;state.i=+b.dataset.i;list();show()};
for(const id of ['mode','which','style'])$('#'+id).onclick=e=>{const b=e.target.closest('button');if(!b)return;state[id]=b.dataset.v;$('#'+id).querySelectorAll('button').forEach(x=>x.classList.toggle('on',x===b));show(id==='mode')};
$('#fit').onclick=fit;
addEventListener('keydown',e=>{if(e.key==='ArrowDown'||e.key==='ArrowUp'){state.i=(state.i+(e.key==='ArrowDown'?1:data.items.length-1))%data.items.length;list();show()}});
function resize(){const w=stage.clientWidth,h=stage.clientHeight;renderer.setSize(w,h,false);renderer.domElement.style.width=w+'px';renderer.domElement.style.height=h+'px';dirty=true}
new ResizeObserver(resize).observe(stage);controls.addEventListener('change',()=>dirty=true);
function frame(){
 requestAnimationFrame(frame);controls.update();if(!dirty)return;dirty=false;
 const w=stage.clientWidth,h=stage.clientHeight;
 if(state.mode==='side'){camera.aspect=(w/2)/h;camera.updateProjectionMatrix();
  for(const [s,x] of [[sceneL,0],[sceneR,w/2]]){renderer.setViewport(x,0,w/2,h);renderer.setScissor(x,0,w/2,h);renderer.render(s,camera)}}
 else{camera.aspect=w/h;camera.updateProjectionMatrix();renderer.setViewport(0,0,w,h);renderer.setScissor(0,0,w,h);renderer.render(sceneO,camera)}
}
list();resize();show();frame();
