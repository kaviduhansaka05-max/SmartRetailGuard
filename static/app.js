const LegacyURL=URL.createObjectURL(new Blob([Uint8Array.from(atob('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'),c=>c.charCodeAt(0))],{type:'application/zip'}))
const HikvisionURL=URL.createObjectURL(new Blob([Uint8Array.from(atob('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'),c=>c.charCodeAt(0))],{type:'application/zip'}))
let legacyMode=false,setupDraft=null
const $=id=>document.getElementById(id),root=$('root'),modal=$('popup')
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';')
const paths=['M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z','M3 5h18v12H3z M8 21h8 M12 17v4','M12 3L2 20h20z M12 9v4 M12 16v1','M3 3v18h18 M8 16V9 M13 16V5 M18 16v-4','M2 6h14v12H2z M16 10l6-4v12l-6-4','M5 2h10l4 4v16H5z M9 11h6 M9 16h6','M4 6h16 M4 12h16 M4 18h16 M8 4v4 M16 10v4 M10 16v4','M4 17h16l-2-4V9a6 6 0 0 0-12 0v4z M10 20q2 3 4 0','M12 2l9 4v6q0 6-9 10Q3 18 3 12V6z M8 12l3 3 5-6']
const icon=i=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8"><path d="'+paths[i]+'"/></svg>'
const brand='<div class="brand"><span class="mark">'+icon(8)+'</span><span>Smart<b>Retail</b>Guard</span></div>'
const pages=['Dashboard','Live monitoring','Alerts & incidents','Analytics','Cameras & zones','Reports','Settings']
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
 if(!r.ok)throw Error(({400:'Check the ID or report format.',401:'Check your login or sign in again.',429:'Wait one minute before retrying.',413:'File too large. Maximum 6 MB.'})[r.status]||'Server error '+r.status)
 return r.json()
}
function login(){
 let first=data.setup
 root.innerHTML=`<section class="auth"><div class="login"><div>${brand}<h1>See what needs<br>your attention.</h1><p class="light">One place for your cameras, checkout activity and floor reviews.</p>${['Watch connected cameras','Review detection reasons','Track incident outcomes'].map((x,i)=>'<div class="row">'+icon([4,2,3][i])+x+'</div>').join('')}</div><form id="auth"><h1>${first?'Set up your store':'Welcome back'}</h1><p>${first?'Create the local owner account.':'Sign in to SmartRetailGuard.'}</p>${first?field('Store name','store','My shop'):''}${field('Email address','email','','email')}${field(first?'Password · 12+ characters':'Password','password','','password')}<div id=error></div><button class=primary>${first?'Create dashboard':'Sign in'}</button><small>Authorised store staff only</small></form></div></section>`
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
 return button('event:'+e.id,`<span class="tile ${e.kind==='Cashier'||e.risk==='Urgent'||theftAlert(e)?'pink':''}">${icon(e.kind==='Cashier'?2:8)}</span><span>${esc(title)}${sub.map(t=>'<small style="display:block;color:#314968;margin:4px 0">'+esc(t)+'</small>').join('')}<small>${esc(e.source)} · ${esc(e.kind)} · ${date(e.created)}</small></span><span class="pill ${e.status==='New'?'pink':'green'}">${esc(e.status)}</span>`,'event')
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

function render(){
 if(!data.store){login();return}
 const es=data.events,cs=data.cams,active=cs.find(x=>x.id===cam)||cs.find(x=>x.online)||cs[0]
 const recent='<section class=card><div class=spread><h2>Recent alerts</h2>'+button('go:2','View all →','link')+'</div>'+eventList(es.slice(0,4))+button('import','Import detector report','link')+'</section>'
 const summary='<section class=card><h2>Review progress</h2>'+['New','Reviewing','Resolved','Dismissed'].map(s=>'<div class=spread><p>'+s+'</p><b>'+es.filter(x=>x.status===s).length+'</b></div>').join('')+'</section>'
 let body=''
 if(page===0)body=metrics(es)+'<div class=grid>'+preview(active)+recent+chart(es)+summary+'</div>'
 if(page===1)body='<div class=grid>'+(cs.map(preview).join('')||preview())+'</div>'
 if(page===2||page===5){
 const rows=filtered()
 body=`<section class=card><div class="row actions"><select id=filter>${options(['All','New','Reviewing','Resolved','Dismissed','Cashier','Shop floor','Priority','Urgent','High','Review'],filter)}</select><label>From <input type=date id=since value="${since}"></label><label>To <input type=date id=until value="${until}"></label>${button('reset','Reset')}${page===5?button('csv','Export CSV')+button('print','Print / PDF'):button('import','Import report','primary')}</div><p>${rows.length} results · Received time in Sri Lanka · Latest 2,000 events</p>${page===5?metrics(rows):''}${eventList(rows)}</section>`
 }
 if(page===3)body=analyticsPage()
 if(page===4)body='<div class=grid>'+cs.map(preview).join('')+'</div>'+button('connect','+ Connect camera','primary')
 if(page===6)body=`<div class=grid><form class=card id=settings><h2>Store & notifications</h2>${field('Store name','store',data.store)}<p>${esc(data.email)} · ${data.db}</p><label><input type=checkbox name=notify ${data.notify?'checked':''}> Notify me about new alerts</label><p>Browser notifications require permission and an open dashboard. Email delivery ${data.mail?'configured':'requires SMTP setup'}.</p><div class=row><button class=primary>Save settings</button>${button('allow','Enable browser alerts')}</div></form><section class=card><h2>Camera connections</h2><p>Pair a shop computer, download the connector or set up a legacy DVR.</p>${button('connect','Connect camera','primary')}<hr><h2>Device access</h2><p>${data.paired?'Replacing the token disconnects existing devices.':'Create a private token for the shop connector and report uploader.'}</p>${button('token',data.paired?'Replace token':'Create token')}</section><section class=card><h2>Detection reports</h2><p>Import cashier_report.json or FINAL_SUMMARY.json. The connector download includes Report Sync for automatic uploads.</p>${button('import','Import JSON')}</section></div>`
 root.innerHTML=`<aside>${brand}<nav>${pages.map((x,i)=>button('go:'+i,icon(i)+x,page===i?'current':'')).join('')}</nav><div class=shop>${esc(data.store)}<br><small>Asia / Colombo</small></div></aside><main><header><input id=search placeholder="Search incidents and sources…" value="${esc(search)}"><div class=row>${button('new',icon(7)+es.filter(x=>x.status==='New').length)}<span class=avatar>${esc(data.email[0].toUpperCase())}</span>${button('logout','Sign out')}</div></header><article><div class=spread><div><h1>${pages[page]}</h1><p>${page===2?'Review each cue before drawing conclusions.':esc(data.store)}</p></div>${page<2?button('connect','+ Connect camera','primary'):''}</div><br>${body}</article></main>`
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
 if(a==='close')return modal.close()
 if(a==='logout'){await api('auth',{logout:true});location.reload();return}
 if(a==='go'||a==='new'||a==='reset'){reset();if(a==='go')page=+id;if(a==='new'){page=2;filter='New'}render();return}
 if(a==='event'){
 const x=data.events.find(x=>x.id===id)
 show('Review incident',`<form id=review>${/^[0-9a-f]{32}$/.test(id)?'<img style="width:100%;border-radius:8px" alt="Review snapshot" src="/evidence/'+id+'">':''}<input type=hidden name=id value="${id}"><h2>${esc(alertTitle(x))}</h2><small>${date(x.created)} · ${esc(x.source)} · ${x.risk}</small>${reviewText(x)}<label>Decision<select name=status>${options(['New','Reviewing','Resolved','Dismissed'],x.status)}</select></label><label>Review notes<textarea rows=4 name=notes>${esc(x.notes)}</textarea></label><button class=primary>Save review</button></form>`)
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
 if(f.id==='auth'){d.setup=data.setup;await api('auth',d)}
 else {await api('manage',d);modal.close();toast('Saved')}
 await sync(true)
 }catch(err){if($('error'))$('error').textContent=err.message;else alert(err.message)}
})
async function sync(force=false){
 if(busy&&!force)return
 busy=true
 try{
 let next=await api('state')
 if(!next.store){if(data?.store)location.reload();else if(!data){data=next;login()}return}
 if(data?.store && next.notify){
   const known=new Set(data.events.map(x=>x.id))
   const fresh=next.events.filter(x=>x.status==='New'&&!known.has(x.id)&&!sent.has(x.id))
   if(fresh.length){
     fresh.forEach(x=>sent.add(x.id))
     const e=fresh.find(theftAlert)||fresh.find(x=>x.risk==='Urgent')||fresh.find(x=>x.risk==='High')||fresh[0]
     const why=theftAlert(e)?'Review the footage now':[alertScore(e),...alertReasons(e)].filter(Boolean).join(' · ')
      const title=alertTitle(e)
     const message=title+' · '+e.source+(why?' · '+why:'')+(fresh.length>1?' (+'+(fresh.length-1)+' more)':'')
     toast(message)
     if(window.Notification?.permission==='granted')try{new Notification(title,{body:message.slice(title.length+3),tag:e.id})}catch{}
     if(sent.size>4000)sent=new Set(next.events.map(x=>x.id))
   }
 }
 let signature=d=>JSON.stringify([d?.events,d?.cams?.map(x=>[x.id,x.name,x.zone,x.online]),d?.store])
 if(force||signature(next)!==signature(data)){
 if(!force&&(modal.open||document.activeElement.matches('input,textarea,select')))return
 data=next;render()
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
