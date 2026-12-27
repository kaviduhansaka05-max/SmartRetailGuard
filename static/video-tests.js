/* Hosted test workbench: no video bytes cross the internet. */
(() => {
  let busy=false,last=0;
  const container=()=>document.getElementById('video-test-list');
  const safe=v=>esc(v??'—');
  function card(r){
    const s=r.summary||{}, events=Array.isArray(r.events)?r.events:[];
    const metrics=s.analytics?[['Entries',s.entries],['Exits',s.exits],['Net crossing count',s.net_flow],['Average tracked people',s.avg_people],['Peak tracked people',s.peak_people],['Busiest marked zone',s.busiest_zone]]:[];
    return '<section class="card vt-test-card"><div class="spread"><div><b>'+safe(({shop:'Shop-floor detection',cashier:'Cashier detection',both:'Shop floor and cashier',analytics:'Shop analytics'})[r.mode]||'Waiting for video')+'</b><br><small>'+safe(date(r.created))+' · Test only</small></div><span class="pill">'+safe(r.phase)+'</span></div><progress max="100" value="'+Number(r.progress||0)+'"></progress><p>'+events.length+' review cues'+(s.frames?' · '+safe(s.frames)+' frames':'')+'</p>'+((r.phase==='ready'||r.phase==='running')?'<button data-vt-cancel="'+safe(r.id)+'">Cancel test</button>':'')+(s.error?'<p>'+safe(s.error)+'</p>':'')+(Array.isArray(s.warnings)&&s.warnings.length?'<p>'+s.warnings.map(safe).join(' · ')+'</p>':'')+(metrics.length?'<div class="vt-test-metrics">'+metrics.map(([k,v])=>'<div><small>'+safe(k)+'</small><strong>'+safe(v)+'</strong></div>').join('')+'</div><p>Doorway crossings are estimates, not unique visitors or total occupancy.</p>':'')+(Array.isArray(s.zones)?s.zones.map(z=>'<p>'+safe(z.name)+' · Average: '+safe(z.average)+' · Peak: '+safe(z.peak)+'</p>').join(''):'')+(events.length?'<details open><summary>Test review cues</summary>'+events.map(e=>'<div class="event"><span><b>'+safe(alertTitle(e))+'</b><small>'+safe(alertDetails(e))+'</small><small>TEST · '+safe(e.kind)+' · '+safe(e.seconds)+'s into recording · '+safe(e.risk)+'</small></span></div>').join('')+'</details>':'')+'</section>';
  }
  async function refresh(force=false){
    const el=container();if(!el||busy||!data?.hosted||!data.store||(!force&&Date.now()-last<2000))return;busy=true;
    try{const res=await api('video-tests/list');if(container()!==el)return;const html=res.runs.map(card).join('')||'<p>No recorded-video tests yet.</p>';if(el.dataset.content!==html){el.innerHTML=html;el.dataset.content=html;}last=Date.now();}
    catch(e){el.textContent=e.message;}finally{busy=false;}
  }
  async function create(){
    show('Upload video for testing','<p>Run the existing AI models on your Windows laptop. No CCTV is required.</p><ol><li>Open the project folder and double-click <b>Start_Video_Test.cmd</b>. Keep the window open.</li><li>Open the local test page below and select a video.</li><li>Choose the analysis module and start. Test notifications go to subscribed phones.</li></ol><p id="vt-link">Preparing a secure test session…</p>');
    try{const r=await api('video-tests/create',{});const link='http://127.0.0.1:8767/#'+new URLSearchParams({origin:location.origin,id:r.id,ticket:r.ticket});const p=document.getElementById('vt-link');if(!p)return;const a=document.createElement('a');a.href=link;a.target='_blank';a.rel='noopener noreferrer';a.className='btn primary';a.textContent='Open local video tester';p.replaceChildren(a);}
    catch(e){const p=document.getElementById('vt-link');if(p)p.textContent=e.message;}
  }
  document.addEventListener('click',async e=>{
    const b=e.target.closest('[data-vt-create],[data-vt-cancel]');if(!b)return;e.preventDefault();
    if(b.hasAttribute('data-vt-create')){await create();return;}
    if(!confirm('Cancel this test? The local worker stops at its next update.'))return;
    try{await api('video-tests/cancel',{id:b.dataset.vtCancel});refresh(true);}catch(e){toast(e.message);}
  });
  window.SRGVideoTests={refresh};
  setInterval(refresh,2500);
})();
