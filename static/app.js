let legacyMode=false,setupDraft=null
const $=id=>document.getElementById(id),root=$('root'),modal=$('popup')
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';')
const paths=['M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z','M3 5h18v12H3z M8 21h8 M12 17v4','M12 3L2 20h20z M12 9v4 M12 16v1','M3 3v18h18 M8 16V9 M13 16V5 M18 16v-4','M2 6h14v12H2z M16 10l6-4v12l-6-4','M5 2h10l4 4v16H5z M9 11h6 M9 16h6','M4 6h16 M4 12h16 M4 18h16 M8 4v4 M16 10v4 M10 16v4','M4 17h16l-2-4V9a6 6 0 0 0-12 0v4z M10 20q2 3 4 0','M12 2l9 4v6q0 6-9 10Q3 18 3 12V6z M8 12l3 3 5-6']
const icon=i=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8"><path d="'+paths[i]+'"/></svg>'
const brand='<div class="brand"><span class="mark">'+icon(8)+'</span><span>Smart<b>Retail</b>Guard</span></div>'
const pages=['Dashboard','Live monitoring','Alerts & incidents','Analytics','Cameras & zones','Reports','Settings','Video tests']
let sent=new Set(),data,page=0,cam='',filter='All',search='',since='',until='',timer,busy=false
const button=(a,t,c='')=>`<button class="${c}" data-a="${esc(a)}">${t}</button>`
const options=(xs,v)=>xs.map(x=>`<option ${x===v?'selected':''}>${esc(x)}</option>`).join('')
const field=(t,k,v='',type='text')=>`<label>${t}<input name="${k}" type="${type}" value="${esc(v)}" required></label>`
const day=t=>new Date(t*1000+19800000).toISOString().slice(0,10)
const date=t=>new Date(t*1000).toLocaleString('en-GB',{timeZone:'Asia/Colombo',dateStyle:'medium',timeStyle:'short'})
const openEvents=()=>data.events.filter(x=>['New','Reviewing'].includes(x.status))
function toast(t){clearTimeout(timer);$('toast').textContent=t;$('toast').hidden=false;timer=setTimeout(()=>$('toast').hidden=true,5500)}
async function api(path,d){
 const r=await fetch('/'+path,d?{method:'POST',headers:{'Content-Type':'application/json','X-SRG':'1'},body:JSON.stringify(d)}:{})
 if(!r.ok){let msg;try{msg=(await r.json()).error}catch{}throw Error(msg||({400:'Check the ID or report format.',401:'Check your login or sign in again.',429:'Wait one minute before retrying.',413:'File too large. Maximum 6 MB.'})[r.status]||'Server error '+r.status)}
 return r.json()
}
function theftAlert(e){
 return e.kind==='Shop floor' && /\b(?:possible\s+(?:product\s+)?concealment|possible\s+theft(?:\s+detected)?)\b/i.test(String(e.title||''))
}
const behaviourRules=[
 [/\bSAM5\b|\b(?:bending|squatting)\b/i,'Repeated bending or squatting detected (+3)'],
 [/\bSAM10\b|holding.*(?:looking|look).*?(?:away|elsewhere)/i,'Holding a product while looking away (+2)'],
 [/head\s+(?:swinging|movements?|turns?)|shoulder\s+(?:orientation|movements?|turns?)/i,'Repeated head or shoulder movements detected (+2)'],
 [/over[ -]?patrolling|repeated movement around the same area/i,'Repeated movement around the same area (+2)']
]
function alertReasons(e){
 if(e.kind!=='Shop floor'||theftAlert(e))return []
 const parts=[String(e.title||''),...String(e.details||'').split(/\s*·\s*|\r?\n|;/)]
 return behaviourRules.filter(([pattern])=>parts.some(t=>pattern.test(t)&&!/\b(?:inactive|not detected|false|disabled|no evidence|not observed)\b/i.test(t)&&!/(?:\(\+0\)|:\s*0\s*$)/.test(t))).map(([,label])=>label)
}
function alertTitle(e){
 if(theftAlert(e))return 'Possible theft detected'
 if(e.kind==='Shop floor'&&(alertReasons(e).length||/suspicious|behaviour|behavior|\bSBS\b/i.test(e.title||'')))return 'Suspicious behaviour detected'
 return String(e.title||'Alert')
}
function alertScore(e){
 const m=String(e.details||'').match(/(?:Suspect Behaviour Score|\bSBS\b)\s*[:=]?\s*(\d+(?:\.\d+)?)/i)
 return !theftAlert(e)&&e.kind==='Shop floor'&&m?'Suspect Behaviour Score: '+m[1]+' points':''
}
function alertDetails(e){
 if(theftAlert(e))return 'An item may have been hidden in a bag, pocket or clothing. Review CCTV footage before confirming theft.'
 if(alertTitle(e)==='Suspicious behaviour detected')return [alertScore(e),...alertReasons(e),'Review CCTV footage before drawing conclusions.'].filter(Boolean).join(' · ')
 return String(e.details||'No additional details.')
}
function reviewText(e){
 const reasons=alertReasons(e)
 if(!reasons.length)return '<p>'+esc(alertDetails(e))+'</p>'
 return (alertScore(e)?'<p>'+esc(alertScore(e))+'</p>':'')+'<ul style="padding-left:20px">'+reasons.map(t=>'<li>'+esc(t)+'</li>').join('')+'</ul><p>Review CCTV footage before drawing conclusions.</p>'
}
function eventList(es){return es.map(e=>{
 const reasons=alertReasons(e), title=alertTitle(e)
 const sub=theftAlert(e)?['An item may have been hidden in a bag, pocket or clothing.','Urgent — Review CCTV footage']:[alertScore(e),...reasons].filter(Boolean)
 return button('event:'+e.id,`<span class="tile ${e.kind==='Cashier'||e.risk==='Urgent'||theftAlert(e)?'pink':''}">${icon(e.kind==='Cashier'?2:8)}</span><span>${esc(title)}${sub.map(t=>'<small style="display:block;color:#314968;margin:4px 0">'+esc(t)+'</small>').join('')}<small>${/^(Upload:|.*\.(mp4|avi|mov|mkv|webm|m4v))$/i.test(e.source)||/^Upload:/i.test(e.source)?'Recorded footage':esc(e.source)} · ${esc(e.kind)} · ${date(e.created)}</small></span><span class="pill ${e.status==='New'?'pink':'green'}">${esc(e.status)}</span>`,'event')
}).join('')||'<p>No matching incidents.</p>'}
function chart(es){
 let end=new Date((until||day(Date.now()/1000))+'T00:00:00Z').getTime()
 let days=Array.from({length:7},(_,i)=>new Date(end-(6-i)*86400000).toISOString().slice(0,10))
 let nums=days.map(d=>es.filter(x=>day(x.created)===d).length)
 return '<section class=card><h2>Alerts received · 7 days</h2><div class=bars>'+nums.map((n,i)=>`<div class=bar style="height:${85*n/Math.max(1,...nums)}%"><b>${n}</b><small>${days[i].slice(5)}</small></div>`).join('')+'</div></section>'
}
function aiText(c){
 if(data.hosted)return "AI analysis runs on the local shop computer";
 const a=c.analysis||{mode:'off',warnings:[]}, name=({shop:'Shop floor',cashier:'Cashier',both:'Both detectors',off:'Paused'})[a.mode]
 return name+' · '+(a.mode==='off'?'Analysis off':!c.online?'Waiting for frames':a.info+' · '+a.processed+' frames processed')+' '+(a.warnings||[]).join(' ')
}
function preview(c){
 if(!c)return '<section class=card><h2>Camera preview</h2><div class=view><div>'+icon(4)+'<br>No camera connected</div></div>'+button('connect','+ Connect camera','primary')+'</section>'
 return `<section class=card><div class=spread><b>${esc(c.name)}</b><span class="pill ${c.online?'green':''}" data-rate="${esc(c.id)}">${data.hosted?'Connecting live video…':c.online?'● Live':'Offline'}</span></div><div class=view>${data.hosted?'<div class="rtc-wait" data-cam="'+esc(c.id)+'" role="status">Connecting live video…</div>':c.online?'<img alt="Camera preview" data-cam="'+esc(c.id)+'" src="/frame/'+c.id+'?v='+c.ts+'">':'Waiting for the shop connector'}</div><div class=spread><small>${esc(c.zone||'No zone')} · ${esc(c.id)}</small>${button('edit:'+c.id,'Edit camera','link')}</div><p data-ai="${c.id}">${esc(aiText(c))}</p><button type="button" data-srg-zone="${esc(c.id)}">Configure AI zones</button>${data.hosted?'':`<button type=button data-tune="${c.id}">Camera analysis</button>`}</section>`
}
// Live monitoring uses the receiver's actual currently-online camera inventory.
const mobileLiveLayout=window.matchMedia('(max-width: 800px)');
let liveCam='';
function liveMonitoring(cameras){
 const active=data.hosted?cameras:cameras.filter(c=>c.online);
 if(!active.length)return `<section class="card live-empty"><span class="live-empty-icon">${icon(4)}</span><h2>No cameras connected</h2><p>Start sharing cameras from your shop connector. Detected feeds appear here automatically.</p>${button('go:4','Manage cameras','link')}</section>`;
 if(!active.some(c=>c.id===liveCam))liveCam=active[0].id;
 const count=active.length;
 const summary=`<div class="live-summary"><span class="live-dot"></span><strong>${data.hosted?count+' cameras selected':active.filter(c=>c.online).length+'/'+count+' cameras connected'}</strong></div>`;
 if(!mobileLiveLayout.matches){
   return summary+`<div class="focus-grid" style="--small-columns:${Math.min(4,Math.max(1,count-1))}">${active.map(c=>`<div class="focus-card ${c.id===liveCam?'is-focused':''}" data-focus-card="${esc(c.id)}">${preview(c)}<button class="focus-select" data-a="focus-camera:${esc(c.id)}" aria-label="View ${esc(c.name)} in large panel">Open ${esc(c.name)}</button></div>`).join('')}</div>`;
 }
 const selected=active.find(c=>c.id===liveCam);
 const tiles=count>1?`<section class="live-selector" aria-label="Choose camera"><h2>Switch camera</h2><div class="live-tiles">${active.map(c=>`<button type="button" class="live-tile ${c.id===liveCam?'is-selected':''}" data-a="focus-camera:${esc(c.id)}" aria-pressed="${c.id===liveCam}"><span class="live-thumb">${icon(4)}${data.hosted?'':`<img data-thumb="${esc(c.id)}" alt="" decoding="async">`}</span><span class="live-tile-info"><span class="live-tile-name">${esc(c.name)}</span><small>${c.id===liveCam?'Viewing now':esc(c.zone||'Camera')}</small></span><span class="live-tile-indicator" aria-hidden="true">${c.id===liveCam?'✓':'›'}</span></button>`).join('')}</div></section>`:'';
 return summary+`<div class="live-focus" id="live-focus">${preview(selected)}</div>`+tiles;
}
mobileLiveLayout.addEventListener('change',()=>{if(data?.store&&page===1)render()});
document.addEventListener('click',event=>{
 const tile=event.target.closest?.('.focus-card:not(.is-focused) .view');
 if(tile)tile.closest('.focus-card')?.querySelector('.focus-select')?.click();
});
function metrics(es){return '<div class=metrics>'+[[4,'Online cameras',data.cams.filter(c=>c.online).length+'/'+data.cams.length],[2,'Open reviews',es.filter(x=>['New','Reviewing'].includes(x.status)).length],[8,'Shop floor',es.filter(x=>x.kind==='Shop floor').length],[5,'Cashier',es.filter(x=>x.kind==='Cashier').length]].map(([i,t,n])=>`<section class=card><span class=tile>${icon(i)}</span><div><small>${t}</small><strong>${n}</strong></div></section>`).join('')+'</div>'}
function filtered(){return data.events.filter(x=>(!since||day(x.created)>=since)&&(!until||day(x.created)<=until)&&(['All',x.kind,x.status,x.risk].includes(filter))&&[...Object.values(x),alertTitle(x),alertDetails(x)].join(' ').toLowerCase().includes(search.toLowerCase()))}
let analyticsReport=null;
function analyticsPage(){
 const r=analyticsReport, z=r?.zone_statistics||[], h=r?.hourly_traffic||[], q=z.filter(x=>x.type==='Cashier Queue Zone');
 const fmt=n=>n==null?'—':Number(n).toLocaleString('en-GB',{maximumFractionDigits:2});
 const cards=[['Entry count',fmt(r?.total_entries)],['Exit count',fmt(r?.total_exits)],['Estimated occupancy',fmt(r?.estimated_inside_at_end)],['Peak entry period',r?.peak_entry_period||'—'],['Average queue length',q.length?fmt(q.reduce((s,x)=>s+Number(x.average_detected_people||0),0)):'—'],['Busiest zone',r?.busiest_zones?.join(', ')||'—']];
 const plot=(rows,key,line)=>{if(!rows.length)return '<p>No measurements available.</p>';const max=Math.max(1,...rows.map(x=>Number(x[key])||0)), w=600, base=180, step=550/rows.length;const pts=rows.map((x,i)=>[30+step*(i+.5),base-150*(Number(x[key])||0)/max]);return `<svg viewBox="0 0 600 230" style="width:100%;height:auto" role="img" aria-label="${line?'Entry traffic':'Average queue by zone'}">${[0,1,2,3].map(i=>`<line x1="30" x2="580" y1="${base-i*50}" y2="${base-i*50}" stroke="#e2e8f0"/><text x="25" y="${base-i*50+4}" text-anchor="end" font-size="10" fill="#64748b">${fmt(max*i/3)}</text>`).join('')}${line?`<polygon points="${pts[0][0]},${base} ${pts.map(p=>p.join(',')).join(' ')} ${pts.at(-1)[0]},${base}" fill="#dbeafe"/><polyline points="${pts.map(p=>p.join(',')).join(' ')}" fill="none" stroke="#2563eb" stroke-width="3"/>`:''}${rows.map((x,i)=>`<g><title>${esc(x.period||x.name)}: ${fmt(x[key])}</title>${line?`<circle cx="${pts[i][0]}" cy="${pts[i][1]}" r="4" fill="#2563eb"/>`:`<rect x="${pts[i][0]-Math.min(22,step*.35)}" y="${pts[i][1]}" width="${Math.min(44,step*.7)}" height="${base-pts[i][1]}" fill="${Number(x[key])<=2?'#22c55e':Number(x[key])<=4?'#eab308':'#f97316'}"/>`}${i%Math.max(1,Math.ceil(rows.length/6))===0?`<text x="${pts[i][0]}" y="200" text-anchor="middle" font-size="10" fill="#64748b">${esc(String(x.period||x.name).replace(/^\d{4}-\d{2}-\d{2} /,'').slice(0,22))}</text>`:''}</g>`).join('')}</svg>`};
 return `<section class="card"><div class="spread"><div><h2>Store optimization insights</h2><p>${r?esc(r.source_video_filename||'Imported analysis')+' · '+esc(r.recording_start_local||'Recording time unknown'):'Import the zone analytics report to view measured results.'}</p></div><label>Import analytics JSON<input id="analytics-file" type="file" accept=".json,application/json"></label></div>${r&&!r.complete_video?'<p>Partial recording — results cover processed footage only.</p>':''}</section><div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:16px 0">${cards.map(([t,v])=>`<section class="card"><small>${esc(t)}</small><h2 style="color:#2563eb;margin:8px 0;overflow-wrap:anywhere">${esc(v)}</h2></section>`).join('')}</div><div class="grid"><section class="card"><h2>Customer traffic · recorded hours</h2>${plot(h,'entered',true)}<small>Doorway entries, not unique customers.</small></section><section class="card"><h2>Queue analysis</h2>${plot(q,'average_detected_people',false)}<small>Average detected people per queue zone over the recording.</small></section><section class="card"><h2>Zone activity summary</h2><div style="overflow-x:auto"><table style="width:100%;text-align:left;border-spacing:0 12px"><thead><tr><th>Zone</th><th>Activity</th><th>Person-minutes</th><th>Share</th></tr></thead><tbody>${z.map(x=>`<tr><td>${esc(x.name)}</td><td>${esc(x.activity_level||'—')}</td><td>${fmt(x.person_minutes)}</td><td><div style="background:#e2e8f0;border-radius:5px;width:85px;height:6px"><div style="background:#2563eb;height:6px;border-radius:5px;width:${Math.max(0,Math.min(100,Number(x.activity_share_percent)||0))}%"></div></div>${fmt(x.activity_share_percent)}%</td></tr>`).join('')}</tbody></table></div><small>Share of marked-zone person-time, not unique visitors.</small></section><section class="card"><h2>Recommendations</h2>${(r?.business_recommendations||[]).map(x=>`<div style="padding:12px 0;border-bottom:1px solid #e2e8f0"><b>${esc(x.finding)}</b><p>${esc(x.recommendation)}</p><small>${esc(x.basis)}</small></div>`).join('')||'<p>No recommendations available.</p>'}</section></div>`;
}
document.addEventListener('change',async e=>{if(e.target.id!=='analytics-file'||!e.target.files[0])return;try{const r=JSON.parse(await e.target.files[0].text());if(r.format!=='SmartRetailGuard-Analytics-v3'||!Array.isArray(r.zone_statistics)||!Array.isArray(r.hourly_traffic))throw Error('Choose Analytics_Summary.json from the zone analyzer.');analyticsReport=r;render();toast('Analytics report loaded')}catch(err){alert(err.message)}});

function mobilePushCard(){
 return `<section class="card" id="mobile-push"><div class="push-summary"><h2>${icon(7)} Mobile notifications</h2><span class="push-state" id="push-state">Checking…</span></div><p>Receive phone alerts even when the app is closed. Install SmartRetailGuard on your phone, then enable notifications here.</p><small id="push-master"></small><div class="push-options"><label><input id="push-shopfloor" type="checkbox" checked> Theft-risk alerts</label><label><input id="push-cashier" type="checkbox" checked> Cashier anomalies</label><label><input id="push-offline" type="checkbox" checked> Camera feed interruptions</label></div><div class="push-actions"><button type="button" class="primary" data-push="enable" disabled>Enable on this device</button><button type="button" data-push="test" disabled>Send test notification</button><button type="button" data-push="save" disabled>Save preferences</button><button type="button" data-push="disable" disabled>Disable on this device</button><button type="button" id="push-install" data-push="install">Install app</button></div><p class="push-result" id="push-result" role="status" aria-live="polite"></p><p class="push-privacy">Lock-screen alerts contain no footage or customer names. Tap to sign in and review details. Signing out disables notifications for this device.</p></section>`
}
function render(){
 if(!data.store){login();return}
 const es=data.events,cs=data.cams,active=cs.find(x=>x.id===cam)||cs.find(x=>x.online)||cs[0]
 const recent='<section class=card><div class=spread><h2>Recent alerts</h2>'+button('go:2','View all →','link')+'</div>'+eventList(es.slice(0,4))+button('import','Import detector report','link')+'</section>'
 const summary='<section class=card><h2>Review progress</h2>'+['New','Reviewing','Resolved','Dismissed'].map(s=>'<div class=spread><p>'+s+'</p><b>'+es.filter(x=>x.status===s).length+'</b></div>').join('')+'</section>'
 let body=''
 if(page===0)body=(data.hosted?'<div class="row"><button class="primary" data-vt-create>Upload video for testing</button>'+button('go:7','View test results')+'</div>':'')+metrics(es)+'<div class=grid>'+preview(active)+recent+chart(es)+summary+'</div>'
 if(page===1)body=liveMonitoring(cs)
 if(page===2||page===5){
 const rows=filtered()
 body=`<section class=card><div class="row actions"><select id=filter>${options(['All','New','Reviewing','Resolved','Dismissed','Cashier','Shop floor','Priority','Urgent','High','Review'],filter)}</select><label>From <input type=date id=since value="${since}"></label><label>To <input type=date id=until value="${until}"></label>${button('reset','Reset')}${page===5?button('csv','Export CSV')+button('print','Print / PDF'):button('import','Import report','primary')}</div><p>${rows.length} results · Received time in Sri Lanka · Latest 2,000 events</p>${page===5?metrics(rows):''}${eventList(rows)}</section>`
 }
 if(page===3)body='<div id="srg-live-analytics">Loading live analytics…</div><details><summary>Recorded video analytics import</summary>'+(data.hosted?'<div class="row"><button class="primary" data-vt-create>Upload video for testing</button>'+button('go:7','View test analytics')+'</div>':'')+analyticsPage()+'</details>'
 if(page===7)body=data.hosted?'<section class="card"><div class="spread"><div><h2>Recorded-video testing</h2><p>Test results stay separate from live incidents and shop statistics.</p></div><button class="primary" data-vt-create>Upload video for testing</button></div></section><div id="video-test-list">Loading tests…</div>':'<section class="card"><p>Open your hosted SmartRetailGuard dashboard to start a phone-notification video test.</p></section>'
 if(page===4)body='<div class=grid>'+cs.map(preview).join('')+'</div>'+button('connect','+ Connect camera','primary')
 if(page===6)body=`<div class=grid><form class=card id=settings><h2>Store & notifications</h2>${field('Store name','store',data.store)}<p>${esc(data.email)} · ${data.db}</p><label><input type=checkbox name=notify ${data.notify?'checked':''}> Notify me about new alerts</label><p>${data.hosted?'Enable mobile Web Push in the next panel.':'Browser notifications require permission and an open dashboard.'} Email delivery ${data.mail?'configured':data.email_verified?'requires SMTP setup':'is disabled until email verification is available'}.</p><div class=row><button class=primary>Save settings</button>${data.hosted?'':button('allow','Enable browser alerts')}</div></form>${data.hosted?mobilePushCard():''}<section class=card><h2>Camera connections</h2><p>Pair a shop computer, download the connector or set up a legacy DVR.</p>${button('connect','Connect camera','primary')}<hr><h2>Device access</h2><p>${data.paired?'Replacing the token disconnects existing devices.':'Create a private token for the shop connector and report uploader.'}</p>${button('token',data.paired?'Replace token':'Create token')}</section><section class=card><h2>Detection reports</h2><p>Import cashier_report.json or FINAL_SUMMARY.json. The connector download includes Report Sync for automatic uploads.</p>${button('import','Import JSON')}</section></div>`
 root.innerHTML=`<aside>${brand}<nav>${pages.map((x,i)=>button('go:'+i,icon(i)+x,page===i?'current':'')).join('')}</nav><div class=shop>${esc(data.store)}<br><small>Asia / Colombo</small></div></aside><main><header><input id=search placeholder="Search incidents and sources…" value="${esc(search)}"><div class=row>${button('new',icon(7)+es.filter(x=>x.status==='New').length)}<span class=avatar>${esc(data.email[0].toUpperCase())}</span>${button('logout','Sign out')}</div></header><article><div class=spread><div><h1>${pages[page]}</h1><p>${page===2?'Review each cue before drawing conclusions.':esc(data.store)}</p></div>${page<2?button('connect','+ Connect camera','primary'):''}</div><br>${body}</article></main>`
 window.SRGPush?.onRender()
 window.SRGVideoTests?.refresh(true)
 window.SRGLiveAI?.onRender()
}
function show(title,html){modal.innerHTML='<div class=spread><h2>'+title+'</h2>'+button('close','Close','link')+'</div>'+html;if(!modal.open)modal.showModal()}
function freshSetup(mode){
 const prefix=mode?'legacy':'hik';let n=1
 while(data.cams.some(c=>c.id===prefix+n))n++
 return {id:prefix+n,name:'',zone:''}
}
function rememberSetup(){
 const f=$('connect-camera')
 if(f)setupDraft=Object.fromEntries(new FormData(f))
}
function setupReceiver(){
 if(['localhost','127.0.0.1'].includes(location.hostname))return '127.0.0.1:8766'
 if(location.protocol==='https:'&&!location.port)return location.hostname
 return '127.0.0.1:8766 (when the website runs on the same PC)'
}
function showCameraSetup(){
 if(!setupDraft)setupDraft=freshSetup(false)
 const d=setupDraft,c=data.cams.find(x=>x.id===d.id)

 show('Connect camera',`
 <p>Connect your existing CCTV system using the SmartRetailGuard Universal Connector.</p>

 <h3>1. Download Universal Connector · Native Adaptive</h3>
 <p>One connector for RTSP, ONVIF, Hikvision, HiLook and supported legacy DVR systems.</p>

 <a class="btn primary" href="/download" download="SmartRetailGuard_Universal_Connector_NativeAdaptive.zip">Download Universal Connector · Native Adaptive</a>

 <p>Extract the downloaded ZIP file and double-click <b>Start.cmd</b>. Enable at most five cameras and configure AI roles and zones on this website. AI needs the existing local GPU environment and models.</p>

 <hr>
 <h3>2. Detect and connect your cameras</h3>
 <p>Connect your Windows computer to the same local network as your DVR.</p>
 <ol>
 <li>Select your shop network.</li>
 <li>Find CCTV IP addresses or enter your DVR IP manually.</li>
 <li>Detect the available DVR ports.</li>
 <li>Select Automatic connection method.</li>
 <li>Enter your DVR username and password.</li>
 <li>Select the preferred stream and channel count.</li>
 <li>Click <b>Detect and connect cameras</b>.</li>
 <li>Verify the camera previews.</li>
 </ol>

 <hr>
 <h3>3. Register the camera</h3>
 <form id=connect-camera>
 ${field('Camera ID - same in connector','id',d.id)}
 ${field('Display name','name',d.name)}
 ${field('Zone','zone',d.zone)}
 <button class=primary>Save camera</button>
 </form>

 <p>${c?'Camera saved: '+esc(c.id):'Use a unique camera ID matching the ID in your Universal Connector.'}</p>

 <hr>
 <h3>4. Pair and share the live feed</h3>

 <p>${data.paired?'Use your existing device token. Replace it only if lost; this disconnects previously paired devices.':'Create a private device token to pair the connector.'}</p>

 ${button('token',data.paired?'Replace lost token':'Create token')}

 <p>Website address:</p>
 <p><b>${esc(setupReceiver())}</b></p>

 <p>Enter the website address and device token in the Universal Connector. Share your enabled cameras and keep the connector running on the shop computer.</p>

 <p>Live video uses WebRTC. If the connection fails, the tile reconnects instead of displaying snapshots as live video. Camera zone configuration still uses snapshots.</p>

 <hr>
 <h3>5. Verify the feed</h3>

 <p>${c?.online?'Live - frames received by SmartRetailGuard.':c?'Waiting for the connector to send frames.':'Register or connect your camera first.'}</p>

 <div class=row>
 ${button('setup-check','Check connection')}
 ${button('setup-live','Open live monitoring','primary')}
 ${button('setup-new','Add another camera')}
 </div>

 <p>Open Camera analysis to configure shoplifting detection, cashier analysis or shop analytics. The owner reviews all AI alerts.</p>
 `)
}
function reset(){search=since=until='';filter='All'}
document.addEventListener('click',async e=>{
 const el=e.target.closest('[data-a]');if(!el)return;e.preventDefault()
 const [a,id]=el.dataset.a.split(':')
 try{
 if(a==='home'){showLanding();window.scrollTo(0,0);return}
 if(a==='section'){if(!$(id))showLanding();$(id)?.scrollIntoView({behavior:window.matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'});return}
 if(a==='auth'){login(id);window.scrollTo(0,0);return}
 if(a==='close')return modal.close()
 if(a==='logout'){await api('auth',{logout:true});await Promise.race([window.SRGPush?.afterLogout(),new Promise(r=>setTimeout(r,1500))]);location.reload();return}
 if(a==='go'||a==='new'||a==='reset'){reset();if(a==='go')page=+id;if(a==='new'){page=2;filter='New'}render();return}
 if(a==='event'){
 const x=data.events.find(x=>x.id===id)
 show('Review incident',`<form id=review>${!data.hosted&&/^[0-9a-f]{32}$/.test(id)?'<img style="width:100%;border-radius:8px" alt="Review snapshot" src="/evidence/'+id+'">':''}<input type=hidden name=id value="${id}"><h2>${esc(alertTitle(x))}</h2><small>${date(x.created)} · ${/^Upload:/i.test(x.source)||/\.(mp4|avi|mov|mkv|webm|m4v)$/i.test(x.source)?'Recorded footage':esc(x.source)} · ${esc(x.risk)}</small>${reviewText(x)}<label>Decision<select name=status>${options(['New','Reviewing','Resolved','Dismissed'],x.status)}</select></label><label>Review notes<textarea rows=4 name=notes>${esc(x.notes)}</textarea></label><button class=primary>Save review</button></form>`)
 }
 if(a==='event')window.SRGLiveAI?.evidence(id)
 if(a==='focus-camera'){
   if(page!==1||!data.cams.some(c=>c.id===id&&(data.hosted||c.online)))return;
   if(liveCam!==id){
      liveCam=id;
      const cards=[...document.querySelectorAll('[data-focus-card]')];
      if(cards.length){
        // CSS ordering swaps the layout, preserving each existing video/peer.
        for(const card of cards)card.classList.toggle('is-focused',card.dataset.focusCard===id);
        cards.find(c=>c.dataset.focusCard===id)?.scrollIntoView({block:'start',behavior:'auto'});
      }else render();
   }
   $('live-focus')?.scrollIntoView({block:'start',behavior:mobileLiveLayout.matches&&!window.matchMedia('(prefers-reduced-motion: reduce)').matches?'smooth':'auto'});
   return;
 }
 if(a==='connect'){showCameraSetup();return}
 if(a==='hik'||a==='legacy'){
  rememberSetup();const mode=a==='legacy'
  if(mode!==legacyMode){legacyMode=mode;setupDraft=freshSetup(mode)}
  showCameraSetup();return
 }
 if(a==='setup-new'){setupDraft=freshSetup(legacyMode);showCameraSetup();return}
 if(a==='setup-check'){rememberSetup();await sync(true);showCameraSetup();return}
 if(a==='setup-live'){rememberSetup();modal.close();page=1;render();return}
 if(a==='edit'){let x=data.cams.find(x=>x.id===id);cam=id;show('Edit camera',`<form id=camera><input name=id type=hidden value="${id}">${field('Display name','name',x.name)}${field('Zone','zone',x.zone)}<button class=primary>Save changes</button></form>`)}
 if(a==='token'){
 rememberSetup()
 if(data.paired&&!confirm('Revoke the old device token for every connector?'))return
 let r=await api('manage',{token:true});data.paired=true
 show('Private device token','<p>Copy now. Keep this out of screenshots and chats.</p><input readonly id=secret value="'+r.token+'"><p>Use it only with your own server at '+esc(location.host)+'.</p>'+button('connect','Return to setup'));$('secret').select()
 }
 if(a==='allow'){if(!window.Notification)throw Error('Browser notifications unavailable');toast('Permission: '+await Notification.requestPermission())}
 if(a==='import')show('Import detector report','<p>Choose a cashier or shop-floor JSON output. Repeated events are ignored.</p><input id=file type=file accept=".json">')
 if(a==='print')window.print()
 if(a==='csv'){
 const csv=[['Received','Detector','Source','Cue','Details','Status','Notes'],...filtered().map(x=>[date(x.created),x.kind,x.source,alertTitle(x),alertDetails(x),x.status,x.notes])].map(r=>r.map(v=>'"'+String(v).replace(/^([\s]*[=+@-])/,"'$1").replaceAll('"','""')+'"').join(',')).join('\r\n')
 const link=document.createElement('a');link.href=URL.createObjectURL(new Blob([csv],{type:'text/csv'}));link.download='incidents.csv';link.click()
 }
 }catch(err){alert(err.message)}
})
document.addEventListener('change',async e=>{
 let x=e.target
 if(x.id==='file'&&x.files[0]){try{let r=await api('import',JSON.parse(await x.files[0].text()));modal.close();await sync(true);toast(r.added+' alerts imported')}catch(err){alert(err.message)}return}
 if(x.id==='filter')filter=x.value;else if(x.id==='since')since=x.value;else if(x.id==='until')until=x.value;else return
 render()
})
document.addEventListener('keydown',e=>{if(e.target.id==='search'&&e.key==='Enter'){reset();search=e.target.value;page=2;render()}})
document.addEventListener('submit',async e=>{
 e.preventDefault();let f=e.target,d=Object.fromEntries(new FormData(f))
 try{
 if(f.id==='connect-camera'){
  await api('manage',d);setupDraft=d;await sync(true);showCameraSetup();toast('Camera saved');return
 }
 if(f.id==='settings')d.notify=!!d.notify
 if(f.id==='auth'){d.setup=data.setup===true;d.signup=d.auth_mode==='signup'&&data.signup===true;if((d.signup||d.setup)&&d.password!==d.confirm)throw Error('Passwords do not match.');const submit=f.querySelector('button[type=submit]');submit.disabled=true;try{await api('auth',d)}finally{submit.disabled=false}}
 else {await api('manage',d);modal.close();toast('Saved')}
 await sync(true)
 }catch(err){if($('error'))$('error').textContent=err.message;else alert(err.message)}
})
async function sync(force=false){
 if(busy&&!force)return
 busy=true
 try{
 const controller=new AbortController(), timeout=setTimeout(()=>controller.abort(),12000);
 let next;
 try{const response=await fetch('/state',{signal:controller.signal});if(!response.ok)throw Error('HTTP '+response.status);next=await response.json()}finally{clearTimeout(timeout)}
 if(!next.store){if(data?.store)location.reload();else if(!data){data=next;showLanding()}return}
 if(data?.store && next.notify){
   const known=new Set(data.events.map(x=>x.id))
   const fresh=next.events.filter(x=>x.status==='New'&&!known.has(x.id)&&!sent.has(x.id))
   if(fresh.length){
     fresh.forEach(x=>sent.add(x.id))
     const e=fresh.find(theftAlert)||fresh.find(x=>x.risk==='Urgent')||fresh.find(x=>x.risk==='High')||fresh[0]
     const why=theftAlert(e)?'Review the footage now':[alertScore(e),...alertReasons(e)].filter(Boolean).join(' · ')
      const title=alertTitle(e)
     const message=title+' · '+(/^Upload:/i.test(e.source)||/\.(mp4|avi|mov|mkv|webm|m4v)$/i.test(e.source)?'Recorded footage':e.source)+(why?' · '+why:'')+(fresh.length>1?' (+'+(fresh.length-1)+' more)':'')
     toast(message)
     if(!next.hosted&&window.Notification?.permission==='granted')try{new Notification(title,{body:message.slice(title.length+3),tag:e.id})}catch{}
     if(sent.size>4000)sent=new Set(next.events.map(x=>x.id))
   }
 }
 let signature=d=>JSON.stringify([d?.events,d?.cams?.map(x=>[x.id,x.name,x.zone,x.online]),d?.store])
 // Keep video elements mounted during alert/count/heartbeat updates. Only
 // a camera inventory, name, zone, account or explicit layout change needs a rebuild.
 const liveIdentity=d=>JSON.stringify([d?.store,d?.email,d?.cams?.map(x=>[x.id,x.name,x.zone])]);
 if(!force&&data?.store&&next.hosted&&page===1&&liveIdentity(next)===liveIdentity(data)&&document.querySelector('.live-summary')){
   data=next;
   const count=document.querySelector('.live-summary strong');
   if(count&&!window.srgStreamingDiagnostics)count.textContent=next.cams.length+' cameras selected';
   const badge=document.querySelector('header [data-a="new"]');
   if(badge)badge.innerHTML=icon(7)+next.events.filter(x=>x.status==='New').length;
   return;
 }
 if(force||signature(next)!==signature(data)){
 if(!force&&(modal.open||document.activeElement.matches('input,textarea,select')))return
 const first=!data?.store;
 data=next;
 let target=null;
 if(first){
   const q=new URLSearchParams(location.search),view=q.get('view'),event=q.get('event');
   if(view==='alerts'){page=2;if(/^[a-f0-9]{32,64}$/.test(event||'')&&next.events.some(x=>x.id===event))target=event;}
   else if(view==='cameras')page=1;else if(view==='settings')page=6;else if(view==='video-tests')page=7;
   if(['alerts','cameras','settings','video-tests'].includes(view))history.replaceState(null,'','/');
 }
 render();if(target)document.querySelector(`[data-a="event:${target}"]`)?.click();
 }
 document.querySelectorAll('[data-ai]').forEach(x=>{const c=next.cams.find(c=>c.id===x.dataset.ai);if(c){x.textContent=aiText(c);const old=data.cams.find(v=>v.id===c.id);if(old)old.analysis=c.analysis}})

 }catch{if(Date.now()-(sync.lastError||0)>20000){sync.lastError=Date.now();toast('Dashboard connection interrupted. Reconnecting automatically.')}}finally{busy=false}
}
modal.onclose=()=>{if(!modal.open)modal.innerHTML=''}
// Smooth live transport v2: one request for all visible cameras.
let batchBusy=false,batchFailure=0,nextBatchRetry=0,lastBatchStart=0,lastThumbBatch=0;
const previewRates=new Map();
async function refreshLivePreviews(){
 if(batchBusy||document.hidden||!data?.store||Date.now()<nextBatchRetry||Date.now()-lastBatchStart<(data.hosted?400:80))return
 const now=Date.now();
 const isVisible=im=>{
  const box=im.getBoundingClientRect();
  return box.bottom>0&&box.top<window.innerHeight&&box.right>0&&box.left<window.innerWidth;
 };
 const primary=(data.hosted?[]:[...document.querySelectorAll('img[data-cam]')]).filter(im=>im.dataset.rtc!=='1'&&isVisible(im)).slice(0,16);
 // Thumbnail tiles are snapshots, not extra WebRTC peers. Request them at most every 3s.
 const thumbs=!data.hosted&&now-lastThumbBatch>=5000?[...document.querySelectorAll('img[data-thumb]')].filter(isVisible).slice(0,16):[];
 const visible=[...primary,...thumbs];
 const known=Object.create(null);
 for(const im of visible){
   const id=im.dataset.cam||im.dataset.thumb,seq=im.dataset.seq||'';
   if(Object.keys(known).length>=16&&!(id in known))continue;
   if(id in known&&known[id]!==seq)known[id]='';else known[id]=seq;
 }
 if(!Object.keys(known).length)return;
 if(thumbs.length)lastThumbBatch=now;
 batchBusy=true;lastBatchStart=now
 const controller=new AbortController(), timeout=setTimeout(()=>controller.abort(),data.hosted?6000:2500)
 try{
  const response=await fetch('/preview-batch',{method:'POST',headers:{'Content-Type':'application/json','X-SRG':'1'},body:JSON.stringify({known}),signal:controller.signal})
  if(!response.ok)throw Error('HTTP '+response.status)
  const result=await response.json()
  if(result.transport!=='batch-v2')throw Error('Unexpected preview transport')
  batchFailure=0
  const now=Date.now()
  for(const im of visible){
   if(!im.isConnected||im.dataset.rtc==='1')continue
   const id=im.dataset.cam||im.dataset.thumb,f=result.frames[id]
   if(im.dataset.thumb){
     if(f&&im.complete){im.dataset.seq=f.seq;im.src='data:image/jpeg;base64,'+f.jpeg;}
     continue;
   }
   let rate=previewRates.get(id)||{start:now,count:0}
   if(f&&im.complete){
    im.dataset.seq=f.seq
    im.src='data:image/jpeg;base64,'+f.jpeg
    rate.count++
   }
   if(now-rate.start>=1000){
    const n=rate.count*1000/(now-rate.start)
    const label=[...document.querySelectorAll('[data-rate]')].find(el=>el.dataset.rate===id)
    if(label)label.textContent='● JPEG fallback · '+n.toFixed(1)+' fps'+(im.dataset.rtcReason?' · '+im.dataset.rtcReason:'')
    rate={start:now,count:0}
   }
   previewRates.set(id,rate)
  }
 }catch(err){
  // A stale server or lost owner session must not cause overlapping requests.
  nextBatchRetry=Date.now()+Math.min(10000,1000*2**Math.min(batchFailure,3))
  if(++batchFailure===3&&!data.hosted)toast('Live preview interrupted. Reconnecting automatically.')
 }finally{clearTimeout(timeout);batchBusy=false}
}
sync(true);setInterval(()=>{if(data?.store&&!document.hidden)sync()},5000)
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&data?.store)sync()})
setInterval(refreshLivePreviews,200)
