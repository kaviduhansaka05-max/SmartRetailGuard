// Persistent WebRTC playback. Hosted live tiles never use JPEG fallback.
(() => {
 const peers = new Map(), retry = new Map(), failures = new Map(), reasons = new Map();
 const MAX_PEERS = 5; // Current validated SmartRetailGuard camera limit.
 const START_INTERVAL = 650;
 let lastStart = 0;
 let iceServers = [], registered = new Set(), available = new Set(), connected = new Set(), statusTime=0, statusBusy=false, lastStatus=0, turnConfigured=false, turnStatus="checking", storeId=null, hosted=false, serverVersion=null, lastTarget="";
 const pause = ms => new Promise(resolve => setTimeout(resolve,ms));
 async function post(path, body) {
   const ctrl=new AbortController(), timeout=setTimeout(()=>ctrl.abort(),8000);
   try {
     const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-SRG':'1'},body:JSON.stringify(body),signal:ctrl.signal});
     if(!r.ok)throw Error('HTTP '+r.status);
     return await r.json();
   } finally {clearTimeout(timeout);}
 }
 function label(id, text) {
   for(const el of document.querySelectorAll('[data-rate]'))if(el.dataset.rate===id){el.textContent=text;el.classList.toggle('green',text.startsWith('● WebRTC'));}
 }
 function elements(id) {
   return [...document.querySelectorAll('[data-cam]')].find(el=>el.dataset.cam===id);
 }
 function waiting(id, message) {
   const el=elements(id);
   if(el){el.dataset.rtcReason=message;if(el.classList.contains('rtc-wait')){el.hidden=false;el.textContent=message;}}
   label(id,message);
 }
 function restore(p) {
   if(p.video)p.video.remove();
   const img=elements(p.id);
   if(img){img.hidden=false;img.removeAttribute('data-rtc');}
 }
 function close(p, failed=false, reason="connection interrupted") {
   if(p.closed)return;
   p.closed=true;peers.delete(p.id);
   restore(p);
   p.pc.close();
   if(p.video){p.video.srcObject=null;}
   if(p.sid)post('/rtc/close',{id:p.sid}).catch(()=>{});
   if(failed){
     const n=(failures.get(p.id)||0)+1;failures.set(p.id,n);
     retry.set(p.id,Date.now()+Math.min(30000,3000*2**Math.min(n-1,4)));
     const img=elements(p.id);
     const suffix=hosted&&!turnConfigured&&/ICE|network|startup/.test(reason)?' · TURN not configured':'';
     reasons.set(p.id,reason+suffix);
     if(img)img.dataset.rtcReason=reason+suffix;
     waiting(p.id,'Reconnecting · '+reason+suffix);
   }
 }
 function mount(p,img) {
   if(!p.stream||!img||p.closed)return;
   if(!p.video){
     p.video=document.createElement('video');
     p.video.autoplay=true;p.video.muted=true;p.video.playsInline=true;
     p.video.setAttribute('aria-label','Live camera video');
     p.video.srcObject=p.stream;
     p.video.addEventListener('playing',()=>{
       p.playing=true;p.lastFrame=Date.now();p.previousFrames=null;
       failures.delete(p.id);retry.delete(p.id);reasons.delete(p.id);
       if(!p.closed)mount(p,elements(p.id));
     });
   }
   if(p.video.parentElement!==img.parentElement)img.after(p.video);
   p.video.hidden=!p.playing||!!p.switching;
   img.hidden=p.playing&&!p.switching;
   if(p.playing&&!p.switching){img.dataset.rtc='1';delete img.dataset.rtcReason;}else delete img.dataset.rtc;
   if(p.video.paused)p.video.play().catch(()=>{});
 }
 // Desktop first attempts the direct LAN/STUN route without waiting on every TURN URL.
 // If it fails, alternate with all configured ICE servers. Mobile stays on the
 // already working full ICE configuration; remote desktop can use TURN too.
 function iceForAttempt(servers, directOnly) {
   if(!directOnly)return servers.map(entry=>{
     const urls=[...new Set(Array.isArray(entry.urls)?entry.urls:[entry.urls])].filter(u=>typeof u==='string');
     if(!entry.username)return {...entry,urls:urls.slice(0,1)};
     // Prefer one UDP route and one TCP/TLS fallback, rather than allocating
     // several equivalent Cloudflare endpoints for every camera at once.
     if(!urls.every(u=>u.includes('turn.cloudflare.com')))return {...entry,urls};
     const udp=urls.find(u=>/turn:.*:3478.*transport=udp/i.test(u))||urls.find(u=>/^turn:.*transport=udp/i.test(u));
     const tcp=urls.find(u=>/^turns:.*:443/i.test(u))||urls.find(u=>/^turns:/i.test(u))||urls.find(u=>/transport=tcp/i.test(u));
     const chosen=[udp,tcp].filter(Boolean);
     return {...entry,urls:chosen.length?chosen:urls};
   });
   return servers.flatMap(entry=>{
     const urls=(Array.isArray(entry.urls)?entry.urls:[entry.urls]).filter(u=>typeof u==='string'&&/^stuns?:/i.test(u));
     return urls.length?[{urls}]:[];
   });
 }
 function directAttemptFor(desktop, configured, failedCount) {
   return desktop&&configured&&failedCount%2===0;
 }
 function hasCandidate(pc, types='host|srflx|prflx|relay') {
   return new RegExp('^a=candidate:.*\\btyp ('+types+')\\b','m').test(pc.localDescription?.sdp||'');
 }
 async function gather(pc, desktop, directOnly) {
   if(pc.iceGatheringState==='complete')return;
   await new Promise((resolve,reject)=>{
     let early=null;
     const cleanup=()=>{clearTimeout(t);clearTimeout(early);pc.removeEventListener('icegatheringstatechange',check);pc.removeEventListener('icecandidate',check);};
     const check=()=>{
       if(pc.iceGatheringState==='complete'){cleanup();resolve();return;}
       // Non-trickle signaling: once a relay exists, send it with gathered
       // candidates instead of waiting for an unreachable alternate TURN URL.
       if(!directOnly&&hasCandidate(pc,'relay')&&early===null)
         early=setTimeout(()=>{cleanup();resolve();},500);
     };
     const t=setTimeout(()=>{
       cleanup();
       if(hasCandidate(pc,directOnly?'host|srflx|prflx':'relay|srflx|prflx') || (desktop&&hasCandidate(pc)))resolve();
       else reject(Error('ICE gathering timeout'));
     },directOnly?2500:18000);
     pc.addEventListener('icegatheringstatechange',check);
     pc.addEventListener('icecandidate',check);check();
   });
 }
 function profileFor(id){
   const card=elements(id)?.closest('[data-focus-card]');
   return card&&!card.classList.contains('is-focused')?'preview':'focus';
 }
 async function start(id) {
   const desktop=!window.matchMedia('(max-width: 800px)').matches;
   const directOnly=directAttemptFor(desktop,turnConfigured,failures.get(id)||0);
   const pc=new RTCPeerConnection({iceServers:iceForAttempt(iceServers,directOnly)});
   const p={id,pc,iceMode:directOnly?'direct-first':'full ICE',closed:false,playing:false,started:Date.now(),lastVisible:Date.now(),lastLease:0,leaseBusy:false,route:'',profile:profileFor(id),statsBusy:false,statsTime:0,disconnectSince:0};
   peers.set(id,p);
   reasons.set(id,'connecting WebRTC');
   waiting(id,'Connecting WebRTC…');
   pc.ontrack=e=>{
     if(p.closed)return;
     p.stream=e.streams[0]||new MediaStream([e.track]);
     e.track.onended=()=>close(p,true,'video ended');
     mount(p,elements(id));
   };
   pc.onconnectionstatechange=()=>{
     if(['failed','closed'].includes(pc.connectionState))close(p,true,'ICE connection failed');
     else if(pc.connectionState==='disconnected')p.disconnectSince=Date.now();
     else p.disconnectSince=0;
   };
   try {
     pc.addTransceiver('video',{direction:'recvonly'});
     await pc.setLocalDescription(await pc.createOffer());
     await gather(pc,desktop,directOnly);
     if(p.closed)return;
     const offer=await post('/rtc/offer',{camera:id,sdp:pc.localDescription.sdp,profile:p.profile,iceMode:directOnly?'direct':'full'});
     p.sid=offer.id;
     if(p.closed){post('/rtc/close',{id:p.sid}).catch(()=>{});return;}
     let errors=0;
     const deadline=Date.now()+55000;
     while(Date.now()<deadline&&!p.closed){
       let a;
       try{a=await post('/rtc/answer',{id:p.sid});errors=0;}
       catch(e){if(++errors>=3)throw e;await pause(1200);continue;}
       if(a.status==='answered'){
         if(!p.closed)await pc.setRemoteDescription({type:'answer',sdp:a.sdp});
         p.lastLease=Date.now();p.answered=true;p.switchable=!!a.switchable;return;
       }
       if(['failed','expired'].includes(a.status))throw Error(a.status);
       await pause(1000);
     }
     if(!p.closed)throw Error('Answer timeout');
   }catch(e){if(!p.closed)close(p,true,e.message==='ICE gathering timeout'?'ICE gathering timeout':e.message==='Answer timeout'?'signaling timeout':(/^HTTP \d+$/.test(e.message||'')?e.message:'negotiation failed'));}
 }
 function lease(p) {
   const profile=profileFor(p.id);
   if(!p.answered||p.switching||p.leaseBusy||(profile===p.profile&&Date.now()-p.lastLease<12000))return;
   p.leaseBusy=true;
   post('/rtc/answer',{id:p.sid,lease:true,profile}).then(r=>{
     if(r.status!=='answered')close(p,true,'session expired');
     else {p.lastLease=Date.now();p.profile=profile;}
   }).catch(()=>{if(Date.now()-p.lastLease>75000)close(p,true,'signaling interrupted');})
   .finally(()=>p.leaseBusy=false);
 }
 async function switchPeer(p,id){
   const old=p.id;
   peers.delete(old);
   p.id=id;
   peers.set(id,p);
   p.switching={started:Date.now()};
   p.profile='focus';
   p.previousFrames=null;
   if(p.video)p.video.hidden=true;
   waiting(id,'Switching camera…');
   mount(p,elements(id));
   try {
     const first=await post('/rtc/answer',{id:p.sid,lease:true,profile:'focus',switchCamera:id});
     if(p.closed)return;
     if(first.status!=='answered'||first.camera!==id||!first.switchable)throw Error('switch unavailable');
     const rev=first.revision;
     let state=first;
     const deadline=Date.now()+14000;
     while(state.applied!==rev&&Date.now()<deadline){
       await pause(500);
       if(p.closed)return;
       state=await post('/rtc/answer',{id:p.sid,lease:true});
       if(state.status!=='answered'||state.camera!==id||state.revision!==rev)throw Error('switch interrupted');
     }
     if(state.applied!==rev)throw Error('camera switch timeout');
     // The sender confirms a fresh frame from the target; allow the short
     // decoder/jitter buffer to drain before revealing the new camera.
     await pause(750);
     if(p.closed)return;
     p.switching=null;
     p.lastLease=Date.now();p.lastFrame=Date.now();p.previousFrames=null;
     failures.delete(id);retry.delete(id);reasons.delete(id);
     mount(p,elements(id));
     label(id,videoLabel(p,p.displayFps));
   }catch{
     if(!p.closed){
       close(p,false);
       statusTime=0;
       retry.set(id,Date.now()+500);
       reasons.set(id,'opening new camera connection');
       waiting(id,'Opening camera connection…');
     }
   }
 }
 async function updateRoute(p){
   if(p.closed||p.statsBusy||Date.now()-p.statsTime<4000)return;
   p.statsBusy=true;p.statsTime=Date.now();
   try{
     const stats=await p.pc.getStats();
     let pair=null;
     for(const r of stats.values()){
       if(r.type==='transport'&&r.selectedCandidatePairId){pair=stats.get(r.selectedCandidatePairId);break;}
     }
     if(!pair)for(const r of stats.values())if(r.type==='candidate-pair'&&r.state==='succeeded'&&(r.selected||r.nominated)){pair=r;break;}
     if(pair){
       const local=stats.get(pair.localCandidateId),remote=stats.get(pair.remoteCandidateId);
       const kinds=[local?.candidateType,remote?.candidateType];
       p.route=kinds.includes('relay')?'TURN relay':kinds.includes('srflx')||kinds.includes('prflx')?'direct (STUN)':'direct';
     }
     for(const r of stats.values())if(r.type==='inbound-rtp'&&(r.kind==='video'||r.mediaType==='video')&&Number.isFinite(r.framesPerSecond))p.statsFps=r.framesPerSecond;
   }catch{}finally{p.statsBusy=false;}
 }
 function videoLabel(p, fps){
   return '● WebRTC'+(p.route?' · '+p.route:'')+(Number.isFinite(fps)?' · '+fps.toFixed(1)+' fps':' · live');
 }
 function visible(img) {
   // The parent remains measurable while the JPEG element is hidden.
   const r=img.parentElement.getBoundingClientRect();
   return r.bottom>0&&r.top<innerHeight&&r.right>0&&r.left<innerWidth;
 }
 function tick(){
   if(!window.RTCPeerConnection||!window.isSecureContext){
     for(const p of [...peers.values()])close(p);
     for(const el of document.querySelectorAll('.rtc-wait[data-cam]'))waiting(el.dataset.cam,'WebRTC requires a secure, supported browser');
     return;
   }
   const images=[...document.querySelectorAll('[data-cam]')];
   if(!images.length){for(const p of [...peers.values()])close(p);return;}
   const now=Date.now();
   const target=images.map(im=>im.dataset.cam).join('|');
   if(target!==lastTarget){lastTarget=target;statusTime=0;}
   if(!statusBusy&&now-statusTime>5000){
     statusBusy=true;statusTime=now;
     post('/rtc/status',{}).then(r=>{if(storeId!==null&&r.storeId!==storeId){for(const p of [...peers.values()])close(p);retry.clear();failures.clear();}registered=new Set(r.registered||r.connected||[]);available=new Set(r.available||[]);connected=new Set(r.connected||r.available||[]);serverVersion=r.transportVersion||null;iceServers=r.iceServers||[];turnConfigured=!!r.turnConfigured;turnStatus=r.turnStatus||"unknown";storeId=r.storeId||null;hosted=!!r.hosted;lastStatus=Date.now();}).catch(()=>{}).finally(()=>statusBusy=false);
   }
   const summary=document.querySelector?.('.live-summary strong');
   if(summary&&hosted&&lastStatus){
     summary.textContent=now-lastStatus>45000?'Connection status unavailable · retrying':connected.size+'/'+registered.size+' cameras sharing · '+available.size+' ready';
   }
   const all=new Map(images.map(im=>[im.dataset.cam,im]));
   const onscreen=new Map(images.filter(visible).map(im=>[im.dataset.cam,im]));
   // Small grids keep all their camera streams, even during scrolling.
   // Large grids prioritize visible tiles and retain spare capacity for existing streams.
   const shown=all.size<=MAX_PEERS?all:new Map([...onscreen].slice(0,MAX_PEERS));
   // A mobile user has exactly one active video. Reuse its working peer
   // on the same connector instead of allocating new ICE/TURN on every tap.
   if(window.matchMedia('(max-width: 800px)').matches&&shown.size===1&&peers.size===1&&!document.hidden){
     const id=shown.keys().next().value,p=peers.values().next().value;
     if(p.id!==id&&p.playing&&p.answered&&p.switchable&&!p.switching&&available.has(id)&&now-lastStatus<20000){
       switchPeer(p,id);
     }
   }
   for(const p of [...peers.values()]){
     const img=shown.get(p.id);
     if(!img){
       if(!all.has(p.id)||now-p.lastVisible>10000)close(p);
       continue;
     }
     p.lastVisible=now;
     mount(p,img);lease(p);
     if(p.switching){waiting(p.id,'Switching camera…');if(now-p.switching.started>22000)close(p,true,'camera switch timeout');continue;}
     if(!p.playing){waiting(p.id,'Connecting WebRTC…');}
     else delete img.dataset.rtcReason;
     if(p.disconnectSince&&now-p.disconnectSince>12000){close(p,true,'network changed');continue;}
     if(!p.playing&&now-p.started>85000){close(p,true,'video startup timeout');continue;}
     if(p.playing){
       updateRoute(p);
       const quality=p.video.getVideoPlaybackQuality?.();
       const frames=quality?quality.totalVideoFrames-quality.droppedVideoFrames:undefined;
       if(Number.isFinite(frames)){
         if(p.previousFrames===null||p.previousFrames===undefined){p.previousFrames=frames;p.sampleTime=now;p.lastFrame=now;}
         if(now-p.sampleTime>=3000){
           const count=Math.max(0,frames-p.previousFrames), fps=count*1000/(now-p.sampleTime);
           p.displayFps=fps;
           if(count>0)p.lastFrame=now;
           label(p.id,videoLabel(p,fps));
           p.previousFrames=frames;p.sampleTime=now;
         }
         if(!document.hidden&&now-p.lastFrame>12000){close(p,true,'video stalled');continue;}
       }else label(p.id,videoLabel(p,p.statsFps));
     }
   }
   // Do not start new streams in a background tab; existing peers retain their leases.
   if(document.hidden)return;
   // Stagger starts, but never let two stalled handshakes block every other camera.
   for(const [id,img] of [...shown].sort((a,b)=>Number(profileFor(b[0])==='focus')-Number(profileFor(a[0])==='focus'))){
     if(peers.has(id))continue;
     if(!lastStatus){waiting(id,'Checking shop connection…');continue;}
     if(now-lastStatus>45000){waiting(id,'Signaling unavailable · retrying');continue;}
     if(!available.has(id)){
       waiting(id,connected.has(id)?'Waiting for camera frames…':registered.has(id)?'Waiting for connector heartbeat…':'Camera not in active selection · check Connector');
       continue;
     }
     if(reasons.has(id))waiting(id,'Reconnecting · '+reasons.get(id));
     else waiting(id,'Waiting for WebRTC…');
     if(peers.size>=MAX_PEERS){waiting(id,'Dashboard stream capacity');continue;}
     if(now-lastStart<START_INTERVAL)continue;
     if(now-lastStatus<20000&&available.has(id)&&now>(retry.get(id)||0)){
       lastStart=now;
       start(id).catch(()=>{retry.set(id,Date.now()+12000);reasons.set(id,'WebRTC configuration error');});
     }
   }
 }
 // Dashboard metadata updates may replace its cards. Reattach the same stream
 // immediately rather than renegotiating or waiting for the next timer tick.
 const root=document.getElementById('root');
 if(root)new MutationObserver(()=>{
   for(const p of peers.values()){
     const img=elements(p.id);
     if(img&&p.video&&p.video.parentElement!==img.parentElement)mount(p,img);
   }
 }).observe(root,{childList:true,subtree:true});
 // Read-only local diagnostics. No credentials, SDP or IP candidates are returned.
 window.srgStreamingDiagnostics=()=>({
   cameraCount:new Set([...document.querySelectorAll('[data-cam]')].map(im=>im.dataset.cam)).size,
   readyCount:available.size, connectedCount:connected.size, signalingAgeSeconds:lastStatus?Math.round((Date.now()-lastStatus)/1000):null, turnConfigured, turnStatus, storeId, transportVersion:"final-live-v4", serverVersion, hosted, registeredCount:registered.size, inventory:[...registered].map(id=>({id,connected:connected.has(id),ready:available.has(id)})),
   streams:[...document.querySelectorAll('[data-cam]')].map((img,index)=>{
     const p=peers.get(img.dataset.cam);
     return {camera:index+1,id:img.dataset.cam,switching:!!p?.switching,switchable:!!p?.switchable,ready:available.has(img.dataset.cam),
       state:p?.playing?'WebRTC':p?'connecting':'waiting / reconnecting',
       connection:p?.pc.connectionState||null,ice:p?.pc.iceConnectionState||null,iceGathering:p?.pc.iceGatheringState||null,iceMode:p?.iceMode||null,
       route:p?.route||null,profile:p?.profile||profileFor(img.dataset.cam),fps:p?.displayFps??p?.statsFps??null,reason:p?.playing?null:reasons.get(img.dataset.cam)||img.dataset.rtcReason||null};
   })
 });
 setInterval(tick,500);
 addEventListener('pagehide',()=>{for(const p of [...peers.values()])close(p);});
 document.addEventListener('visibilitychange',()=>{if(!document.hidden){statusTime=0;retry.clear();for(const p of peers.values()){p.lastFrame=Date.now();p.previousFrames=null;}tick();}});
 addEventListener('online',()=>{statusTime=0;retry.clear();tick();});
})();
