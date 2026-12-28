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
// Live monitoring uses the receiver's actual currently-online camera inventory.
const mobileLiveLayout=window.matchMedia('(max-width: 800px)');
let liveCam='';
function liveMonitoring(cameras){
 const active=cameras.filter(c=>c.online);
 if(!active.length)return `<section class="card live-empty"><span class="live-empty-icon">${icon(4)}</span><h2>No cameras connected</h2><p>Start sharing cameras from your shop connector. Detected feeds appear here automatically.</p>${button('go:4','Manage cameras','link')}</section>`;
 if(!active.some(c=>c.id===liveCam))liveCam=active[0].id;
 const count=active.length;
 const summary=`<div class="live-summary"><span class="live-dot"></span><strong>${count} connected camera${count===1?'':'s'}</strong></div>`;
 if(!mobileLiveLayout.matches){
   const columns=count===1?1:count===2?2:count<=6?3:4;
   return summary+`<div class="live-grid live-grid-${columns}">${active.map(preview).join('')}</div>`;
 }
 const selected=active.find(c=>c.id===liveCam);
 const tiles=count>1?`<section class="live-selector" aria-label="Choose camera"><h2>Switch camera</h2><div class="live-tiles">${active.map(c=>`<button type="button" class="live-tile ${c.id===liveCam?'is-selected':''}" data-a="focus-camera:${esc(c.id)}" aria-pressed="${c.id===liveCam}"><span class="live-thumb">${icon(4)}<img data-thumb="${esc(c.id)}" alt="" decoding="async"></span><span class="live-tile-info"><span class="live-tile-name">${esc(c.name)}</span><small>${c.id===liveCam?'Viewing now':esc(c.zone||'Live')}</small></span><span class="live-tile-indicator" aria-hidden="true">${c.id===liveCam?'✓':'›'}</span></button>`).join('')}</div></section>`:'';
 return summary+`<div class="live-focus" id="live-focus">${preview(selected)}</div>`+tiles;
}
mobileLiveLayout.addEventListener('change',()=>{if(data?.store&&page===1)render()});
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
 <p>Extract the ZIP and double-click Start.cmd. Choose the DVR viewer, select its grid layout and channel count, then click Detect and connect cameras. Confirm the automatically proposed video grid locally, or adjust it in the connector if needed. Each channel receives a separate camera ID. No screenshots need to be sent to support. Keep the DVR viewer open in the same grid layout. The dashboard uses WebRTC locally and remotely when a direct or TURN-relayed connection is available. JPEG fallback remains available if WebRTC cannot connect.</p>`:`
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
 if(a==='focus-camera'){
   if(page!==1||!data.cams.some(c=>c.id===id&&c.online))return;
   if(liveCam!==id){liveCam=id;render();}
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
 const primary=[...document.querySelectorAll('img[data-cam]')].filter(im=>im.dataset.rtc!=='1'&&isVisible(im)).slice(0,16);
 // Thumbnail tiles are snapshots, not extra WebRTC peers. Request them at most every 3s.
 const thumbs=now-lastThumbBatch>=3000?[...document.querySelectorAll('img[data-thumb]')].filter(isVisible).slice(0,16):[];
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
  if(++batchFailure===3)toast('Live preview interrupted. Reconnecting automatically.')
 }finally{clearTimeout(timeout);batchBusy=false}
}
sync(true);setInterval(()=>{if(data?.store&&!document.hidden)sync()},5000)
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&data?.store)sync()})
setInterval(refreshLivePreviews,80)
