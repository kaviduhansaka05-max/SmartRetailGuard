(() => {
  'use strict';
  const root = document.getElementById('root');
  const panel = document.createElement('section');
  panel.id = 'srg-footage';
  panel.className = 'card';
  panel.hidden = true;
  panel.innerHTML = `
    <div class="spread"><h2>Analyse recorded footage</h2><button type="button" id="ft-close" class="link">Close</button></div>
    <p>Upload a recorded CCTV video and run your existing AI detectors.</p>
    <div id="ft-choose">
      <label>Analysis type<select id="ft-mode"><option value="shop">Shop-floor theft-risk detection</option><option value="cashier">Cashier-side anomaly detection</option><option value="both">Both detectors</option></select></label>
      <label>Select CCTV footage<input id="ft-file" type="file" accept=".mp4,.avi,.mov,.mkv,.m4v,.webm,.wmv,.mpeg,.mpg"></label>
      <small>Up to 512 MiB. Uploaded videos create review records in this store.</small>
      <div class="ft-buttons"><button type="button" id="ft-upload" class="primary">Upload &amp; preview</button></div>
    </div>
    <div id="ft-preview" hidden>
      <div class="ft-frame"><canvas id="ft-canvas"></canvas></div>
      <p id="ft-zone-hint"></p>
      <details id="ft-play"><summary>Play original footage</summary><video id="ft-player" controls preload="metadata"></video><small id="ft-play-error" hidden>Browser cannot play this codec. The analysis preview above is decoded separately.</small></details>
      <div class="ft-buttons">
        <button type="button" id="ft-reset" hidden>Reset zones</button>
        <button type="button" id="ft-run" class="primary">Run analysis</button>
      </div>
    </div>
    <div id="ft-progress" hidden><progress id="ft-bar" max="100"></progress><p id="ft-status" role="status"></p></div>
    <div id="ft-result" hidden>
      <div class="ft-frame"><img id="ft-final" alt="Annotated footage frame" hidden></div>
      <h3 id="ft-count"></h3><p id="ft-summary"></p><p id="ft-warnings" class="ft-warning" hidden></p>
      <div class="ft-buttons">
        <a id="ft-report" class="btn" download>Download JSON report</a>
        <a id="ft-video" class="btn primary" download>Download annotated video</a>
        <button type="button" id="ft-again">Add another video</button>
      </div>
    </div>
    <p id="ft-error" class="ft-warning" role="alert" hidden></p>
    <button type="button" id="ft-retry" hidden>Choose another video</button>
  `;
  const el = id => panel.querySelector('#ft-'+id);
  const canvas = el('canvas'), ctx = canvas.getContext('2d');
  let panelOpen=false,  id = '', mode = '', zones = {}, image = null, start = null, drag = null, timer = null, inRequest = false, phase = '';
  try {const saved=JSON.parse(sessionStorage.getItem('srg_v3')||'null');if(saved){id=saved.id;mode=saved.mode;}} catch {}
  const save=()=>{try {sessionStorage.setItem('srg_v3',JSON.stringify({id,mode}));}catch{}};
  function showError(message) {el('error').textContent=message;el('error').hidden=false;}
  function clearError(){el('error').hidden=true;}
  async function api(path,body){
    const opts=body===undefined?{}:{method:'POST',headers:{'X-SRG':'1'},body};
    if(body!==undefined && !(body instanceof FormData)){opts.headers['Content-Type']='application/json';opts.body=JSON.stringify(body);}
    const r=await fetch(path,opts);
    let data;
    try{data=await r.json();}catch{data={};}
    if(!r.ok)throw Error(data.error||({401:'Sign in to SmartRetailGuard again.',413:'Footage exceeds 512 MB.',403:'This feature runs only on your local website.'}[r.status])||'Server error '+r.status);
    return data;
  }
  const asset=k=>'/footage/job/'+id+'/asset/'+k;
  function enhance(){
    if(typeof data==='undefined'||!data?.store||data.hosted)return;
    const views=root.querySelectorAll('.card .view');
    for(const view of views){
      const card=view.closest('.card');
      if(!card || card.querySelector('.ft-open'))continue;
      const b=document.createElement('button');b.type='button';b.className='ft-open';b.textContent='+ Add footage';
      b.addEventListener('click',open);card.append(b);
    }
    const article=views.length?views[0].closest('article'):null;
    if(article && panel.parentNode!==article){
      const grid=article.querySelector('.grid');
      article.insertBefore(panel,grid||article.firstChild);
    }
    panel.hidden=!panelOpen;
  }
  new MutationObserver(enhance).observe(root,{childList:true,subtree:true});
  enhance();
  function open(){
    panelOpen=true;enhance();panel.scrollIntoView({behavior:'smooth',block:'start'});
    if(id)poll();
  }
  el('close').onclick=()=>{panelOpen=false;panel.hidden=true;el('player').pause();};
  el('player').onerror=()=>el('play-error').hidden=false;
  function reset(){
    clearTimeout(timer);id='';phase='';save();
    image=null;zones={};drag=null;start=null;el('player').pause();el('player').removeAttribute('src');el('play-error').hidden=true;
    el('choose').hidden=false;el('preview').hidden=true;el('progress').hidden=true;el('result').hidden=true;el('retry').hidden=true;
    el('upload').disabled=false;el('run').disabled=false;el('file').value='';clearError();
  }
  el('again').onclick=reset;el('retry').onclick=reset;
  el('upload').onclick=async()=>{
    clearError();
    const file=el('file').files[0];
    if(!file){showError('Choose a video file first.');return;}
    if(file.size>512*1024*1024){showError('Maximum file size is 512 MB.');return;}
    el('upload').disabled=true;el('choose').hidden=true;el('progress').hidden=false;el('bar').removeAttribute('value');el('status').textContent='Uploading footage…';
    mode=el('mode').value;
    const form=new FormData();form.append('mode',mode);form.append('footage',file);
    try{const r=await api('/footage/upload',form);id=r.id;save();poll();}
    catch(e){showError(e.message);el('choose').hidden=false;el('progress').hidden=true;el('upload').disabled=false;}
  };
  function draw(){
    if(!image||!image.naturalWidth)return;
    ctx.drawImage(image,0,0,canvas.width,canvas.height);
    for(const k of ['cashier','queue']){
      const box=zones[k] || (drag?.key===k?drag.rect:null);
      if(!box)continue;
      const [x,y,x2,y2]=box;
      ctx.strokeStyle=k==='cashier'?'#55aaff':'#45e4a4';ctx.lineWidth=3;
      ctx.strokeRect(x*canvas.width,y*canvas.height,(x2-x)*canvas.width,(y2-y)*canvas.height);
      ctx.fillStyle=ctx.strokeStyle;ctx.font='bold 15px Arial';
      ctx.fillText(k.toUpperCase(),x*canvas.width+4,Math.max(y*canvas.height+18,19));
    }
    el('run').disabled=mode!=='shop'&&!(zones.cashier&&zones.queue);
    el('zone-hint').textContent=mode==='shop'?'Preview ready.':!zones.cashier?'Drag a rectangle over the cashier and register area.':!zones.queue?'Drag a rectangle over the customer checkout / queue area.':'Both zones marked. Ready for analysis.';
  }
  function point(e){const rect=canvas.getBoundingClientRect();return [Math.max(0,Math.min(1,(e.clientX-rect.left)/rect.width)),Math.max(0,Math.min(1,(e.clientY-rect.top)/rect.height))];}
  const rect=(a,b)=>[Math.min(a[0],b[0]),Math.min(a[1],b[1]),Math.max(a[0],b[0]),Math.max(a[1],b[1])];
  canvas.onpointerdown=e=>{
    if(mode==='shop'||!image||zones.queue)return;
    start=point(e);drag={key:zones.cashier?'queue':'cashier',rect:rect(start,start)};
    canvas.setPointerCapture(e.pointerId);draw();
  };
  canvas.onpointermove=e=>{if(drag){drag.rect=rect(start,point(e));draw();}};
  canvas.onpointerup=e=>{if(drag){const r=rect(start,point(e));if(r[2]-r[0]>.015&&r[3]-r[1]>.015)zones[drag.key]=r;drag=null;start=null;draw();}};
  canvas.onpointercancel=()=>{drag=null;start=null;draw();};
  el('reset').onclick=()=>{zones={};draw();};
  el('run').onclick=async()=>{
    clearError();el('player').pause();el('run').disabled=true;
    try{await api('/footage/job/'+id+'/run',{zones});phase='';poll();}
    catch(e){showError(e.message);el('run').disabled=false;}
  };
  async function poll(){
    if(!id||inRequest)return;
    clearTimeout(timer);inRequest=true;
    try{
      const s=await api('/footage/job/'+id);
      el('choose').hidden=true;
      if(s.phase==='ready'){
        el('progress').hidden=true;el('preview').hidden=false;el('reset').hidden=mode==='shop';
        el('run').disabled=true;
        if(phase!=='ready'||!image){
          el('player').src=asset('input');
          image=new Image();
          image.onload=()=>{canvas.width=image.naturalWidth;canvas.height=image.naturalHeight;draw();};
          image.onerror=()=>showError('Could not display the preview. Upload another video.');
          image.src=asset('preview');
        } else draw();
        if(!panelOpen)return;
      }else if(['preparing','running'].includes(s.phase)){
        el('preview').hidden=true;el('progress').hidden=false;
        const p=s.progress||{};
        el('status').textContent=s.phase==='preparing'?'Decoding first frame…':(p.message||'Loading models…')+(typeof p.percent==='number'?' · '+p.percent+'%':'');
        if(typeof p.percent==='number')el('bar').value=Math.min(100,p.percent);else el('bar').removeAttribute('value');
        timer=setTimeout(poll,1600);
      }else if(['completed','import_failed'].includes(s.phase)){
        el('preview').hidden=true;el('progress').hidden=true;el('result').hidden=false;
        el('count').textContent=s.events+' review cue'+(s.events===1?'':'s')+' detected';
        el('summary').textContent=s.phase==='completed'?s.added+' new alerts imported into the dashboard. Review cues require human verification.':'Analysis finished; '+s.added+' alerts imported before a database error. '+s.message;
        el('warnings').hidden=!(s.warnings||[]).length;el('warnings').textContent=(s.warnings||[]).join(' • ');
        el('report').href=asset('report');el('video').hidden=!s.annotated;if(s.annotated)el('video').href=asset('annotated');
        const img=el('final');img.onload=()=>img.hidden=false;img.onerror=()=>img.hidden=true;img.src=asset('marked');
        if(typeof sync==='function')sync(true);
      }else{
        el('progress').hidden=true;el('preview').hidden=true;showError(s.message||'Analysis failed.');el('retry').hidden=false;
      }
      phase=s.phase;
    }catch(e){showError(e.message);el('retry').hidden=false;el('progress').hidden=true;}
    finally{inRequest=false;}
  }
})();

// Configure only camera roles and spatial zones. Model loading stays on the server.
document.addEventListener('click', e=>{
 const trigger=e.target.closest('[data-tune]');if(!trigger)return
 const c=data.cams.find(v=>v.id===trigger.dataset.tune)
 if(!c)return
 if(!c.online){toast('Share a live camera first so you can check the view.');return}
 show('Camera analysis',`<p>${esc(c.name)} · ${esc(c.id)}</p>
 <label>Monitor<select id="aiMode"><option value="shop">Shop floor</option><option value="cashier">Cashier</option><option value="both">Both detectors</option><option value="off">Pause analysis</option></select></label>
 <p id="aiHint"></p><canvas id="aiCanvas" style="width:100%;touch-action:none;border-radius:8px"></canvas>
 <div class="row"><button id="aiReset">Clear zones</button><button class="primary" id="aiSave">Save analysis</button></div><p id="aiError" role="alert"></p>`)
 const m=$('aiMode'),cv=$('aiCanvas'),g=cv.getContext('2d'),img=new Image(),save=$('aiSave'),hint=$('aiHint'),reset=$('aiReset'),error=$('aiError')
 let z={...c.analysis.zones},start=null
 m.value=c.analysis.mode
 function draw(extra){
   const needs=['cashier','both'].includes(m.value)
   save.disabled=needs&&(!img.naturalWidth||!z.queue||!z.cashier)
   reset.hidden=cv.hidden=!needs
   hint.textContent=needs?(!z.cashier?'Drag over the cashier and register.':!z.queue?'Drag over the customer queue.':'Blue covers the cashier. Green covers customers.'):m.value==='off'?'Video preview stays available.':'The shop-floor detector runs while the camera shares frames.'
   if(!img.naturalWidth)return
   g.drawImage(img,0,0)
   for(const [k,b] of Object.entries({...z,...extra})){
     g.strokeStyle=k==='cashier'?'#58baff':'#48edaa';g.lineWidth=4
     g.strokeRect(b[0]*cv.width,b[1]*cv.height,(b[2]-b[0])*cv.width,(b[3]-b[1])*cv.height)
   }
 }
 function pos(e){const r=cv.getBoundingClientRect();return [(e.clientX-r.left)/r.width,(e.clientY-r.top)/r.height].map(x=>Math.min(1,Math.max(0,x)))}
 function box(e){const [x,y]=pos(e);return [Math.min(x,start[0]),Math.min(y,start[1]),Math.max(x,start[0]),Math.max(y,start[1])]}
 cv.onpointerdown=e=>{if(!z.queue&&img.naturalWidth){start=pos(e);cv.setPointerCapture(e.pointerId)}}
 cv.onpointermove=e=>{if(start)draw({[z.cashier?'queue':'cashier']:box(e)})}
 cv.onpointerup=e=>{if(!start)return;const b=box(e);start=null;if(b[2]-b[0]>.015&&b[3]-b[1]>.015)z[z.cashier?'queue':'cashier']=b;draw()}
 cv.onpointercancel=()=>{start=null;draw()}
 reset.onclick=()=>{z={};draw()};m.onchange=()=>draw()
 img.onload=()=>{cv.width=img.width;cv.height=img.height;draw()};img.onerror=()=>error.textContent='Frame unavailable. Reconnect the camera.'
 img.src='/frame/'+c.id+'?t='+Date.now();draw()
 save.onclick=async()=>{try{save.disabled=true;await api('analysis/'+c.id,{mode:m.value,zones:z});modal.close();await sync(true);toast('Camera settings saved')}catch(err){error.textContent=err.message;draw()}}
})
