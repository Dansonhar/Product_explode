// Documentation from the supplied LINKK Busway presentation (slides 10, 13–20).
// Ratings describe the family; no rating is inferred from the display meshes.
const sandwich = ['feeder','plug-in-feeder','edgewise-elbow','edgewise-offset','edgewise-tee','flatwise-elbow','flatwise-offset','flatwise-tee','flange-end','end-feed-box','combination-elbow','reducer','transposition','expansion'];
const presentationDetails = {
 feeder:{slide:18,image:'ppt-standard',rows:[['Standard length','3,000 mm'],['Minimum length','500 mm']]},
 'plug-in-feeder':{slide:18,image:'ppt-standard',rows:[['Standard length','3,000 mm'],['Minimum length','900 mm'],['First outlet','450 mm minimum'],['Outlet interval','600 mm standard'],['Maximum outlets','4 front / 8 front + back']]},
 'edgewise-elbow':{slide:18,rows:[['Brochure legs','310 × 310 mm']]},
 'edgewise-offset':{slide:19,rows:[['Brochure offset and legs','310 mm']]},
 'edgewise-tee':{slide:18,rows:[['Brochure run legs','400 + 400 mm'],['Branch dimension','600 mm']]},
 'flatwise-elbow':{slide:18,rows:[['Leg dimensions','Project-specific A / B']]},
 'flatwise-offset':{slide:18,rows:[['Leg / offset dimensions','Project-specific A / B / C']]},
 'flatwise-tee':{slide:18,rows:[['Branch / run dimensions','Project-specific A / B / C']]},
 'combination-elbow':{slide:18,rows:[['Leg dimensions','Project-specific A / B / C']]},
 'flange-end':{slide:18,rows:[['Catalogue minimum','300 mm']]},
 'end-feed-box':{slide:18,rows:[['Box dimensions','Project-specific G / H / I']]},
 'end-cover':{slide:18,rows:[['Cover plan','156 × 175 mm'],['Insert width','85 mm']]},
 reducer:{slide:19,rows:[['Catalogue length','800 mm']]},
 transposition:{slide:19,image:'ppt-ptu',rows:[['Catalogue length','1,100 mm'],['Housing width','260 mm']]},
 expansion:{slide:19,rows:[['Catalogue length','1,200 mm'],['Movement allowance','±25 mm']]},
 joint:{slide:16,image:'ppt-joint',rows:[['Thermal movement','5 mm'],['Side adjustment','±15 mm'],['Angular adjustment','±5°'],['Bolt / nut finishes','Stainless, galvanised or black chromed high-tensile steel'],['Insulation plates','BMC']]},
 'tap-off':{slide:20,image:'ppt-tap-off',rows:[['Standard range','15–800 A'],['Above 400 A','Double plug-in outlet'],['Above 800 A','Consult LINKK'],['Enclosure sizes','Depend on MCCB model']]},
 'indoor-joint':{slide:17,image:'ppt-indoor',rows:[['Protection options','IP54–IP66'],['Sealing','Joint cover, side cover, gasket, silicone']]},
 'outdoor-cover':{slide:17,image:'ppt-outdoor',rows:[['Protection option','IP66'],['Sealing','Joint covers, gasket, silicone and external cover']]},
 'connected-system':{slide:13,image:'ppt-system',rows:[['Application','Transformer, switchboard, busduct branches, risers and loads']]}
};
const configurationNames=['3P3W','3P3W + 50%E','3P4W','3P4W + 50%E (standard)','3P4W + 100%E','3P4W (200%N)','3P4W (200%N) + 50%E','3P4W (50%N)','3P4W (50%N) + 50%E'];
const phaseOptions=[
 {input:['E','R','Y','B','N'],output:['N','B','Y','R','E']},
 {input:['R','Y','B','N','E'],output:['B','Y','R','N','E']},
 {input:['R','Y','B','N','E'],output:['E','N','R','Y','B']}
];
const phaseColors={R:'#d5353c',Y:'#e3aa19',B:'#297bc2',N:'#66727d',E:'#29a064'};
function phaseDiagram(option){
 const {input,output}=phaseOptions[option];
 return '<svg class="phase-map" viewBox="0 0 280 148" role="img" aria-label="Phase input and output mapping">'+input.map((phase,i)=>{
  const y=16+i*29,end=16+29*output.indexOf(phase),color=phaseColors[phase];
  const path='M 31 '+y+' H 65 L 215 '+end+' H 249';
  return '<path class="phase-wire" d="'+path+'" stroke="'+color+'" stroke-width="3" fill="none" stroke-linejoin="round"/><circle r="3.8" fill="'+color+'"><animateMotion dur="5s" repeatCount="indefinite" path="'+path+'"/></circle><text x="8" y="'+(y+4)+'" fill="'+color+'">'+phase+'</text><text x="264" y="'+(end+4)+'" fill="'+color+'">'+phase+'</text>';
 }).join('')+'</svg>';
}
const rowsHtml=rows=>rows.map(([k,v])=>'<div class="spec-row"><span>'+k+'</span><b>'+v+'</b></div>').join('');
const photo=(base,name,alt)=>'<a class="spec-image" href="'+base+'references/web/'+name+'.webp" target="_blank" rel="noopener"><img loading="lazy" src="'+base+'references/web/'+name+'.webp" alt="'+alt+'"></a>';
export function renderPresentationDetails(host,slug,variant,material,base){
 const d=presentationDetails[slug],family=sandwich.includes(slug);
 if(!d&&!family){host.replaceChildren();return;}
 const open=host.querySelector('details')?.open||false;
 const phase=+(host.querySelector('#phase-option')?.value||0);
 const rows=[...(d?.rows||[])];
 if(family)rows.push(['Family rating range','400–6,300 A'],['Protection range','IP54–IP66'],['Core purity',material==='copper'?'Copper ≥99.95%':material==='aluminium'?'Aluminium ≥99.00%':'Copper ≥99.95% or aluminium ≥99.00%'],['Epoxy insulation','Class H · 180°C'],['Contact finish','Tin / silver plating']);
 const packRef=['feeder','plug-in-feeder'].includes(slug);
 host.innerHTML='<details class="card spec-card" '+(open?'open':'')+'><summary>Factory presentation details <small>LINKK · '+(family?'slides 10, 14–15, '+(d?.slide||14):'slide '+(d?.slide||14))+'</small></summary>'+rowsHtml(rows)+
 (family?'<p class="spec-note">Catalogue specifications for the product family. The measured model dimensions are shown above.</p>':'')+
 (packRef?'<h4>Conductor construction · slide 14</h4>'+photo(base,'ppt-packs','LINKK single, double and triple pack cross-sections')+photo(base,'ppt-conductor','LINKK conductor, epoxy, plating and enclosure diagram')+'<details class="spec-config"><summary>Available electrical configurations</summary><ul>'+configurationNames.map(n=>'<li>'+n+'</li>').join('')+'</ul><p class="spec-note">Displayed model uses the 3P4W + 50%E reference. Other arrangements are factory options.</p></details>':'')+
 (slug==='transposition'?'<h4>Phase transposition · slide 19</h4><label class="spec-option">Wiring arrangement<select id="phase-option"><option value="0">Full reversal</option><option value="1">Exchange R / B</option><option value="2">Earth and neutral rearrangement</option></select></label><div id="phase-diagram">'+phaseDiagram(phase)+'</div><p class="spec-note">Factory phase routing diagram. Internal crossing geometry is concealed in the supplied STL.</p>':'')+
 (slug==='tap-off'?'<h4>Catalogue box dimensions (D × W × L)</h4>'+rowsHtml([['15–125 A','220 × 250 × 350 mm'],['150–400 A','250 × 250 × 500 mm'],['500–800 A','300 × 350 × 850 mm']]):'')+
 (d?.image&&!(slug==='connected-system'&&variant==='building')?photo(base,d.image,'LINKK product reference, slide '+d.slide):'')+'</details>';
 const select=host.querySelector('#phase-option');
 if(select){select.value=String(phase);select.onchange=()=>{host.querySelector('#phase-diagram').innerHTML=phaseDiagram(+select.value)}}
}
