/* Additive role/zone editor and live analytics; existing player stays unchanged. */
(() => {
  'use strict';
  const roles={off:'AI off / unconfigured',entrance:'Entrance',floor:'Shop floor',cashier:'Cashier'};
  const types={off:[],entrance:['Entrance Zone'],floor:['Shelf Zone','Gathering Zone'],cashier:['Cashier Zone','Cashier Queue Zone']};
  const colors={'Entrance Zone':'#22c55e','Shelf Zone':'#38bdf8','Gathering Zone':'#a78bfa','Cashier Zone':'#f59e0b','Cashier Queue Zone':'#fb7185'};
  const fmt=v=>v===null||v===undefined?'—':Number(v).toLocaleString(undefined,{maximumFractionDigits:2});
  let days=1,busy=false,lastRefresh=0;
  async function configure(id){
    const result=await api('ai/config');
    const c=result.cameras[id]; if(!c)throw Error('Camera is not registered.');
    let zones=JSON.parse(JSON.stringify(c.zones)),role=c.role,points=[],inside=null,waiting=false,loaded=false;
    let picture=new Image();
    show('Configure AI zones',`
      <section class="srg-zone-editor">
      <p><b>${esc(c.name)}</b> · ${esc(id)}</p>
      <label>Camera role<select id="srg-role">${Object.entries(roles).map(([k,v])=>`<option value="${k}" ${k===role?'selected':''}>${v}</option>`).join('')}</select></label>
      <p id="srg-zone-guide"></p>
      <div class="srg-zone-stage"><canvas id="srg-zone-canvas" aria-label="Select zone points on the camera image"></canvas></div>
      <p id="srg-image-status">Loading camera snapshot…</p>
      <label>Use a still image from this exact camera (if preview unavailable)<input id="srg-zone-file" type="file" accept="image/*"></label>
      <div id="srg-zone-controls"><label>Zone type<select id="srg-zone-type"></select></label>
      <label>Zone name<input id="srg-zone-name" maxlength="100" placeholder="e.g. Entrance door or Beverage shelf"></label>
      <div class="row"><button type="button" id="srg-zone-add">Finish zone</button><button type="button" id="srg-zone-undo">Undo point</button><button type="button" id="srg-zone-clear">Clear drawing</button></div></div>
      <div id="srg-zone-list"></div><div class="row"><button type="button" class="primary" id="srg-zone-save">Save camera configuration</button></div>
      <p id="srg-zone-error" role="status"></p></section>`);
    const canvas=$('srg-zone-canvas'),ctx=canvas.getContext('2d'),status=$('srg-image-status'),error=$('srg-zone-error');
    const reset=()=>{points=[];inside=null;waiting=false;};
    function draw(){
      if(!loaded)return;
      ctx.clearRect(0,0,canvas.width,canvas.height);ctx.drawImage(picture,0,0,canvas.width,canvas.height);
      function path(pts,color,closed,label){
        if(!pts.length)return;
        ctx.beginPath();pts.forEach(([x,y],i)=>ctx[i?'lineTo':'moveTo'](x*canvas.width,y*canvas.height));
        if(closed&&pts.length>2){ctx.closePath();ctx.fillStyle=color+'35';ctx.fill();}
        ctx.strokeStyle=color;ctx.lineWidth=Math.max(2,canvas.width/350);ctx.stroke();
        for(const [x,y] of pts){ctx.beginPath();ctx.arc(x*canvas.width,y*canvas.height,4,0,Math.PI*2);ctx.fillStyle=color;ctx.fill();}
        if(label){ctx.font=`${Math.max(14,canvas.width/55)}px sans-serif`;ctx.fillStyle=color;ctx.fillText(label,pts[0][0]*canvas.width+5,Math.max(20,pts[0][1]*canvas.height-5));}
      }
      zones.forEach(z=>{path(z.points,colors[z.type],true,z.name);if(z.inside_point)path([z.inside_point],colors[z.type],false,'Inside');});
      path(points,'#ffffff',false,'Drawing');if(inside)path([inside],'#22c55e',false,'Inside');
    }
    function list(){
      $('srg-zone-list').innerHTML=zones.map(z=>`<div class="spread"><span>${esc(z.name)} · ${esc(z.type)}</span><button type="button" data-zone-remove="${esc(z.id)}">Remove</button></div>`).join('')||'<small>No zones marked yet.</small>';
      draw();
    }
    function roleUI(){
      $('srg-zone-type').innerHTML=types[role].map(t=>`<option>${t}</option>`).join('');
      $('srg-zone-controls').hidden=role==='off';
      $('srg-zone-guide').textContent=role==='entrance'?'Click around the doorway region, finish the polygon, then click inside the shop. One camera per physical doorway.':role==='cashier'?'Mark two opposite corners for the cashier rectangle, and two for the separate queue rectangle.':role==='floor'?'Click around each shelf or gathering area, then finish the polygon. Configure as many named zones as needed.':'Video remains available; AI analysis is disabled.';
      list();
    }
    function setImage(src){
      loaded=false;canvas.hidden=true;
      picture.onload=()=>{if(!canvas.isConnected)return;canvas.width=picture.naturalWidth;canvas.height=picture.naturalHeight;canvas.hidden=false;loaded=true;status.textContent='Camera still image ready. Draw zones directly on it.';draw();};
      picture.onerror=()=>{if(canvas.isConnected)status.textContent='No camera snapshot available. Start the connector or select an image from this camera.';};
      picture.src=src;
    }
    $('srg-role').onchange=e=>{
      const next=e.target.value;
      if(next!==role&&zones.length&&!confirm('Changing the camera role removes the existing marked zones. Continue?')){e.target.value=role;return;}
      role=next;zones=[];reset();roleUI();
    };
    $('srg-zone-type').onchange=()=>{reset();draw();};
    $('srg-zone-file').onchange=e=>{const f=e.target.files[0];if(f){if(f.size>12*1024*1024){error.textContent='Choose an image under 12 MB.';return;}const reader=new FileReader();reader.onload=()=>setImage(String(reader.result));reader.readAsDataURL(f);}};
    canvas.onclick=e=>{
      if(!loaded||role==='off')return;
      const r=canvas.getBoundingClientRect(),v=[Math.max(0,Math.min(1,(e.clientX-r.left)/r.width)),Math.max(0,Math.min(1,(e.clientY-r.top)/r.height))];
      if(waiting){inside=v;waiting=false;draw();return;}
      if(points.length>=20){error.textContent='Finish the current polygon first.';return;}
      if(role==='cashier'&&points.length===2)points=[];
      points.push(v);draw();
    };
    $('srg-zone-add').onclick=()=>{
      if(!loaded){error.textContent='Load a camera still first.';return;}
      const t=$('srg-zone-type').value,name=$('srg-zone-name').value.trim();
      if(!name){error.textContent='Enter a zone name.';return;}
      if(role==='cashier'&&points.length!==2){error.textContent='Click two opposite rectangle corners.';return;}
      if(role!=='cashier'&&points.length<3){error.textContent='Click at least three polygon corners.';return;}
      if(role==='entrance'&&!inside){waiting=true;error.textContent='Now click the inside-shop side of the doorway, outside the polygon; then press Finish zone again.';return;}
      let pts=points.slice();
      if(role==='cashier'){
        const [a,b]=pts,x=Math.min(a[0],b[0]),xx=Math.max(a[0],b[0]),y=Math.min(a[1],b[1]),yy=Math.max(a[1],b[1]);
        pts=[[x,y],[xx,y],[xx,yy],[x,yy]];
      }
      const z={id:'z'+crypto.randomUUID().replaceAll('-',''),name,type:t,points:pts};
      if(inside)z.inside_point=inside;
      zones.push(z);reset();$('srg-zone-name').value='';error.textContent='';list();
    };
    $('srg-zone-list').onclick=e=>{const b=e.target.closest('[data-zone-remove]');if(b){zones=zones.filter(z=>z.id!==b.dataset.zoneRemove);list();}};
    $('srg-zone-undo').onclick=()=>{if(inside)inside=null;else points.pop();waiting=false;draw();};
    $('srg-zone-clear').onclick=()=>{reset();draw();};
    $('srg-zone-save').onclick=async()=>{
      if(points.length||waiting){error.textContent='Finish or clear the unsaved drawing first.';return;}
      const b=$('srg-zone-save');b.disabled=true;
      try{await api('ai/config',{camera_id:id,role,zones});modal.close();toast('Camera role and zones saved. AI will reload automatically.');}catch(e){error.textContent=e.message;}finally{b.disabled=false;}
    };
    roleUI();setImage('/frame/'+encodeURIComponent(id)+'?v='+Date.now());
  }
  function renderAnalytics(r){
    const target=$('srg-live-analytics');if(!target)return;
    const count=r.people_visible==null?'—':fmt(r.people_visible)+(r.measured_cameras<r.active_cameras?' (partial)':'');
    const peak=r.peak_occupancy?new Date(r.peak_occupancy.time).toLocaleTimeString('en-LK',{timeZone:'Asia/Colombo',hour:'2-digit',minute:'2-digit',second:'2-digit'})+' · '+fmt(r.peak_occupancy.people):'—';
    const metrics=[['People visible',count],['Most crowded camera',r.crowded_camera?r.crowded_camera.name+' · '+fmt(r.crowded_camera.people):'—'],['Most crowded zone',r.crowded_zone?r.crowded_zone.name+' · avg '+fmt(r.crowded_zone.average):'—'],['Observed occupancy peak (SL time)',peak],['Customers in queue',fmt(r.queue_people)],['Recommended cashiers',fmt(r.recommended_cashiers)],['AI cameras measured',fmt(r.measured_cameras)+' / '+fmt(r.active_cameras)],['Doorway entries',fmt(r.total_entries)],['Doorway exits',fmt(r.total_exits)],['Peak entry hour',r.peak_entry_period||'—'],['Busiest observed shelf',r.busiest_zones[0]||'—']];
    const queue=r.cameras.filter(c=>c.role==='cashier');
    const marks=r.cameras.filter(c=>c.role==='floor'&&c.zones?.length).map(c=>{
      const pol=c.zones.map(z=>{
        const m=r.zone_statistics.find(v=>v.camera_id===c.id&&v.id===z.id);
        const level=m?.activity_level||'Not measured';
        const col=({Hot:'#ef4444',Cold:'#3b82f6',Moderate:'#f59e0b','Similar traffic':'#64748b'})[level]||'#94a3b8';
        const pts=z.points.map(([x,y])=>[x*320,y*180]);
        const cx=pts.reduce((a,p)=>a+p[0],0)/pts.length,cy=pts.reduce((a,p)=>a+p[1],0)/pts.length;
        return `<polygon points="${pts.map(p=>p.join(',')).join(' ')}" fill="${col}" fill-opacity=".55" stroke="${col}" stroke-width="2"><title>${esc(z.name)} · ${esc(level)}</title></polygon><text x="${cx}" y="${cy}" text-anchor="middle" font-size="8" fill="#0f172a">${esc(z.name.slice(0,24))}</text>`;
      }).join('');
      return `<section><b>${esc(c.name)}</b><svg class="srg-zone-map" viewBox="0 0 320 180" role="img" aria-label="Measured shelf activity map">${pol}</svg></section>`;
    }).join('');

    return `<section class="card"><div class="spread"><h2>Live store analytics</h2><div class="row"><button type="button" data-srg-days="1" ${days===1?'class="primary"':''}>Today</button><button type="button" data-srg-days="7" ${days===7?'class="primary"':''}>7 days</button><button type="button" data-srg-print>Print / PDF</button></div></div><small>${esc(r.basis)} People visible is a sum of camera views, not unique shoppers. Peak uses complete observed five-second windows; cashier recommendation assumes three waiting customers per cashier.</small></section>
    <div class="srg-analysis-grid">${metrics.map(([k,v])=>`<section class="card"><small>${k}</small><h2>${esc(v)}</h2></section>`).join('')}</div>
    <section class="card"><h2>Camera processing coverage</h2>${r.cameras.filter(c=>c.active!==false).map(c=>`<div class="spread srg-analysis-row"><span><b>${esc(c.name)}</b><small> · ${esc(roles[c.role]||c.role)}</small></span><span>${c.fresh?esc(c.coverage)+' · '+fmt(c.observed_seconds/60)+' min observed'+(c.due_samples!=null?' · '+fmt(c.analyzed_samples)+'/'+fmt(c.due_samples)+' samples · '+fmt(c.analysis_delay_s)+'s local delay':''):'Not currently measured'}</span></div>`).join('')||'<p>No cameras registered.</p>'}</section>
    <section class="card"><h2>Cashier queue</h2>${queue.map(c=>`<p><b>${esc(c.name)}:</b> ${c.fresh&&c.queue_now!==null?fmt(c.queue_now)+' people now':'No recent measurement'}<br><small>Drawer class: ${c.capabilities.has_drawer===true?'available':c.fresh?'unverified':'not measured'} · Banknote class: ${c.capabilities.has_cash===true?'available':c.capabilities.has_cash===false?'not available':'not measured'}</small>${c.queue_recommendation_recent?'<br>'+esc(c.queue_recommendation_recent)+' ('+fmt(c.queue_average_recent)+' recent average)':''}</p>`).join('')||'<p>Configure a dedicated cashier and queue zone.</p>'}</section>
    <section class="card"><h2>Hourly doorway traffic</h2>${r.hourly_traffic.map(h=>`<div class="spread srg-analysis-row"><span>${esc(h.period)}</span><span class="srg-traffic-bar" style="--traffic:${Math.max(0,Math.min(100,100*h.entered/Math.max(1,...r.hourly_traffic.map(x=>x.entered))))}%"><span>In: ${fmt(h.entered)} · Out: ${fmt(h.exited)}</span></span></div>`).join('')||'<p>No observed entries or exits yet.</p>'}</section>
    <section class="card"><h2>Shelf activity map</h2><small>Relative hot/cold classification within each camera, based on measured average occupancy. Grey = unclassified.</small><div class="srg-analysis-grid">${marks||'<p>Mark shelf zones to see the activity map.</p>'}</div></section>
    <section class="card"><h2>Named zone activity</h2><div style="overflow-x:auto"><table class="srg-zone-table"><thead><tr><th>Zone</th><th>Average people</th><th>Person-minutes</th><th>Activity / queue</th></tr></thead><tbody>${r.zone_statistics.map(z=>`<tr><td>${esc(z.name)}</td><td>${fmt(z.average_detected_people)}</td><td>${fmt(z.person_minutes)}</td><td>${esc(z.level||z.activity_level)}</td></tr>`).join('')}</tbody></table></div></section>
    <section class="card"><h2>Recommendations</h2>${r.business_recommendations.map(x=>`<div class="srg-analysis-row"><b>${esc(x.finding)}</b><p>${esc(x.recommendation)}</p><small>${esc(x.basis)}</small></div>`).join('')||'<p>No measured recommendations yet.</p>'}</section>`;
  }
  async function refresh(force=false){
    const target=$('srg-live-analytics');
    if(!target||busy||(!force&&Date.now()-lastRefresh<10000))return;
    busy=true;const requestedDays=days;
    try{const r=await api('ai/analytics?days='+requestedDays);if($('srg-live-analytics')&&requestedDays===days){$('srg-live-analytics').innerHTML=renderAnalytics(r);lastRefresh=Date.now();}}
    catch(e){if($('srg-live-analytics'))$('srg-live-analytics').textContent='Live analytics unavailable: '+e.message;}
    finally{busy=false;}
  }
  async function evidence(id){
    if(!/^[a-f0-9]{64}$/.test(id))return;
    const node=document.createElement('div');node.className='srg-incident-image';node.textContent='Checking AI evidence…';
    const form=modal.querySelector('#review');if(!form)return;form.prepend(node);
    try{
      const r=await fetch('/ai/evidence/'+id);
      if(!r.ok){node.textContent='No AI snapshot is attached to this incident.';return;}
      const blob=await r.blob();
      if(!node.isConnected)return;
      const reader=new FileReader();
      reader.onload=()=>{
        if(!node.isConnected)return;
        const img=new Image();img.alt='AI review snapshot';img.src=String(reader.result);
        const del=document.createElement('button');del.type='button';del.textContent='Delete remote snapshot';
        del.onclick=async()=>{if(!confirm('Remove this stored website snapshot? The local evidence is not removed.'))return;
          try{await api('ai/evidence/delete',{event_id:id});node.textContent='Remote snapshot removed.';}catch(err){alert(err.message);}};
        node.replaceChildren(img,del);
      };
      reader.readAsDataURL(blob);
    }catch(e){node.textContent='Snapshot could not be loaded.';}
  }
  document.addEventListener('click',e=>{
    const zone=e.target.closest('[data-srg-zone]'),period=e.target.closest('[data-srg-days]');
    if(zone){e.preventDefault();configure(zone.dataset.srgZone).catch(err=>alert(err.message));}
    if(period){days=Number(period.dataset.srgDays);lastRefresh=0;refresh(true);}
    if(e.target.closest('[data-srg-print]'))window.print();
  });
  window.SRGLiveAI={onRender:()=>refresh(true),evidence};
  setInterval(()=>refresh(),10000);
  refresh(true);
})();
