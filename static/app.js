const LegacyURL=URL.createObjectURL(new Blob([Uint8Array.from(atob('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'),c=>c.charCodeAt(0))],{type:'application/zip'}))
const HikvisionURL=URL.createObjectURL(new Blob([Uint8Array.from(atob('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'),c=>c.charCodeAt(0))],{type:'application/zip'}))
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
 [/head\s+(?:swinging|movements?)|shoulder\s+(?:orientation|movements?)/i,'Repeated head or shoulder movements detected (+2)'],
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
 return `<section class=card><div class=spread><b>${esc(c.name)}</b><span class="pill ${c.online?'green':''}" data-rate="${esc(c.id)}">${c.online?'● Live':'Offline'}</span></div><div class=view>${c.online?'<img alt="Camera preview" data-cam="'+c.id+'" src="/frame/'+c.id+'?v='+c.ts+'">':'Waiting for the shop connector'}</div><div class=spread><small>${esc(c.zone||'No zone')} · ${esc(c.id)}</small>${button('edit:'+c.id,'Edit camera','link')}</div><p data-ai="${c.id}">${esc(aiText(c))}</p>${data.hosted?'':`<button type=button data-tune="${c.id}">Camera analysis</button>`}</section>`
}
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
 if(page===1)body='<div class=grid>'+(cs.map(preview).join('')||preview())+'</div>'
 if(page===2||page===5){
 const rows=filtered()
 body=`<section class=card><div class="row actions"><select id=filter>${options(['All','New','Reviewing','Resolved','Dismissed','Cashier','Shop floor','Priority','Urgent','High','Review'],filter)}</select><label>From <input type=date id=since value="${since}"></label><label>To <input type=date id=until value="${until}"></label>${button('reset','Reset')}${page===5?button('csv','Export CSV')+button('print','Print / PDF'):button('import','Import report','primary')}</div><p>${rows.length} results · Received time in Sri Lanka · Latest 2,000 events</p>${page===5?metrics(rows):''}${eventList(rows)}</section>`
 }
 if(page===3)body=(data.hosted?'<div class="row"><button class="primary" data-vt-create>Upload video for testing</button>'+button('go:7','View test analytics')+'</div>':'')+analyticsPage()
 if(page===7)body=data.hosted?'<section class="card"><div class="spread"><div><h2>Recorded-video testing</h2><p>Test results stay separate from live incidents and shop statistics.</p></div><button class="primary" data-vt-create>Upload video for testing</button></div></section><div id="video-test-list">Loading tests…</div>':'<section class="card"><p>Open your hosted SmartRetailGuard dashboard to start a phone-notification video test.</p></section>'
 if(page===4)body='<div class=grid>'+cs.map(preview).join('')+'</div>'+button('connect','+ Connect camera','primary')
 if(page===6)body=`<div class=grid><form class=card id=settings><h2>Store & notifications</h2>${field('Store name','store',data.store)}<p>${esc(data.email)} · ${data.db}</p><label><input type=checkbox name=notify ${data.notify?'checked':''}> Notify me about new alerts</label><p>${data.hosted?'Enable mobile Web Push in the next panel.':'Browser notifications require permission and an open dashboard.'} Email delivery ${data.mail?'configured':data.email_verified?'requires SMTP setup':'is disabled until email verification is available'}.</p><div class=row><button class=primary>Save settings</button>${data.hosted?'':button('allow','Enable browser alerts')}</div></form>${data.hosted?mobilePushCard():''}<section class=card><h2>Camera connections</h2><p>Pair a shop computer, download the connector or set up a legacy DVR.</p>${button('connect','Connect camera','primary')}<hr><h2>Device access</h2><p>${data.paired?'Replacing the token disconnects existing devices.':'Create a private token for the shop connector and report uploader.'}</p>${button('token',data.paired?'Replace token':'Create token')}</section><section class=card><h2>Detection reports</h2><p>Import cashier_report.json or FINAL_SUMMARY.json. The connector download includes Report Sync for automatic uploads.</p>${button('import','Import JSON')}</section></div>`
 root.innerHTML=`<aside>${brand}<nav>${pages.map((x,i)=>button('go:'+i,icon(i)+x,page===i?'current':'')).join('')}</nav><div class=shop>${esc(data.store)}<br><small>Asia / Colombo</small></div></aside><main><header><input id=search placeholder="Search incidents and sources…" value="${esc(search)}"><div class=row>${button('new',icon(7)+es.filter(x=>x.status==='New').length)}<span class=avatar>${esc(data.email[0].toUpperCase())}</span>${button('logout','Sign out')}</div></header><article><div class=spread><div><h1>${pages[page]}</h1><p>${page===2?'Review each cue before drawing conclusions.':esc(data.store)}</p></div>${page<2?button('connect','+ Connect camera','primary'):''}</div><br>${body}</article></main>`
 window.SRGPush?.onRender()
 window.SRGVideoTests?.refresh(true)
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
 if(!setupDraft)setupDraft=freshSetup(legacyMode)
 const d=setupDraft,c=data.cams.find(x=>x.id===d.id)
 const viewer=legacyMode?`
 <h3>1. Install or open the DVR viewer</h3>
 <p>NetViewer, SurveillanceClient or the Windows client supplied with your recorder. Use the version compatible with your DVR model.</p>
 <div class=row><a class="btn" target="_blank" rel="noopener noreferrer" href="https://support.defendercameras.com/hc/en-us/articles/4403181984013-21000-Series-Netviewer-Remote-Viewing">Get NetViewer (Defender 21000 series)</a></div>
 <p>Other recorders: download the viewer from the manufacturer's support page or the recorder's own local web page. If you already have a working viewer, skip the download.</p>
 <p>Connect the shop PC to the DVR network, enter its local IP, client port (often 9000), and DVR credentials in the viewer. Open the live camera grid and keep that window visible at a fixed size.</p>
 <hr><h3>2. Install the SmartRetailGuard connector</h3>
 <a class="btn primary" href="${LegacyURL}" download="SmartRetailGuard_Legacy_WebRTC_Connector.zip">Download legacy connector</a>
 <p>Extract the ZIP and double-click Start.cmd. Choose the DVR viewer, select its grid layout and channel count, then click Detect and connect cameras. Confirm the automatically proposed video grid locally, or adjust it in the connector if needed. Each channel receives a separate camera ID. No screenshots need to be sent to support. Keep the DVR viewer open in the same grid layout. On the shop PC, the dashboard automatically uses WebRTC video when available, with JPEG fallback.</p>`:`
 <h3>1. Download the Hikvision connector</h3>
 <p>Enter the recorder IP, username and password in the Windows connector. Check RTSP port 554 and channel count. Click Detect, choose a channel or 0 for all, then pick substream or main stream.</p>
 <a class="btn primary" href="${HikvisionURL}" download="Hikvision.zip">Download Hikvision connector</a>
 <p>Extract the ZIP and run Start.cmd. Verify the preview.</p>`
 show('Connect camera',`<p>Choose the recorder on your shop network.</p>
 <div class=row>${button('hik','Hikvision / HiLook',legacyMode?'':'primary')}${button('legacy','Legacy DVR',legacyMode?'primary':'')}</div>
 <div id=guide>${viewer}</div><hr>
 <h3>${legacyMode?'3':'2'}. Register the camera</h3>
 <form id=connect-camera>${field('Camera ID · same in connector','id',d.id)}${field('Display name','name',d.name)}${field('Zone','zone',d.zone)}<button class=primary>Save camera</button></form>
 <p>${c?'✓ Camera saved: '+esc(c.id):'For Hikvision, save the camera before sharing. The legacy multi-camera connector registers enabled channels automatically.'}</p>
 <hr><h3>${legacyMode?'4':'3'}. Pair and share the live feed</h3>
 <p>${data.paired?'Use your existing device token. Replace it only if lost; this disconnects previously paired devices.':'Create a private device token to pair the connector.'}</p>
 ${button('token',data.paired?'Replace lost token':'Create token')}
 <p>${legacyMode?'In the legacy connector click <b>Share all enabled cameras</b>. The connector automatically registers each enabled channel with its own ID. Use a unique ID prefix per recorder.':'In the Hikvision connector click <b>Share selected camera</b> and enter camera ID <b>'+esc(d.id)+'</b>.'} Enter website address <b>${esc(setupReceiver())}</b> and your device token. Keep the connector and DVR viewer running.</p>
 <hr><h3>${legacyMode?'5':'4'}. Verify the feed</h3>
 <p>${c?.online?'● Live — frames received by SmartRetailGuard.':c?'Waiting for the connector to send frames.':'Register the camera first.'}</p>
 <div class=row>${button('setup-check','Check connection')}${button('setup-live','Open live monitoring','primary')}${button('setup-new','Add another camera')}</div>
 <p>Open Camera analysis for the desired mode. For shop-floor use select shoplifting analysis; for cashier analysis set the cashier and queue zones. The owner reviews all AI alerts.</p>`)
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
 let next=await api('state')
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

 }catch{document.querySelectorAll(".view img").forEach(x=>x.removeAttribute("src"));toast('Dashboard unavailable. Refresh to reconnect.')}finally{busy=false}
}
modal.onclose=()=>{if(!modal.open)modal.innerHTML=''}
// Smooth live transport v2: one request for all visible cameras.
let batchBusy=false,batchFailure=0,nextBatchRetry=0;
const previewRates=new Map();
async function refreshLivePreviews(){
 if(batchBusy||document.hidden||!data?.store||Date.now()<nextBatchRetry)return
 const visible=[...document.querySelectorAll('img[data-cam]')].filter(im=>{
  if(im.dataset.rtc==='1')return false
  const box=im.getBoundingClientRect()
  return box.bottom>0&&box.top<window.innerHeight&&box.right>0&&box.left<window.innerWidth
 }).slice(0,16)
 if(!visible.length)return
 const known=Object.fromEntries(visible.map(im=>[im.dataset.cam,im.dataset.seq||'']))
 batchBusy=true
 const controller=new AbortController(), timeout=setTimeout(()=>controller.abort(),2500)
 try{
  const response=await fetch('/preview-batch',{method:'POST',headers:{'Content-Type':'application/json','X-SRG':'1'},body:JSON.stringify({known}),signal:controller.signal})
  if(!response.ok)throw Error('HTTP '+response.status)
  const result=await response.json()
  if(result.transport!=='batch-v2')throw Error('Unexpected preview transport')
  batchFailure=0
  const now=Date.now()
  for(const im of visible){
   if(!im.isConnected||im.dataset.rtc==='1')continue
   const id=im.dataset.cam,f=result.frames[id]
   let rate=previewRates.get(id)||{start:now,count:0}
   if(f&&im.complete){
    im.dataset.seq=f.seq
    im.src='data:image/jpeg;base64,'+f.jpeg
    rate.count++
   }
   if(now-rate.start>=1000){
    const n=rate.count*1000/(now-rate.start)
    const label=[...document.querySelectorAll('[data-rate]')].find(el=>el.dataset.rate===id)
    if(label)label.textContent='● Live · '+n.toFixed(1)+' fps'
    rate={start:now,count:0}
   }
   previewRates.set(id,rate)
  }
 }catch(err){
  // A stale server or lost owner session must not cause overlapping requests.
  nextBatchRetry=Date.now()+1000
  if(++batchFailure===3)toast('Live preview unavailable. Restart the updated server and refresh.')
 }finally{clearTimeout(timeout);batchBusy=false}
}
sync(true);setInterval(()=>{if(data?.store)sync()},2500)
setInterval(refreshLivePreviews,80)
