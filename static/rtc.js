// Local/remote WebRTC playback with JPEG fallback and transport diagnostics.
(() => {
 const peers = new Map(), retry = new Map(), failures = new Map(), reasons = new Map();
 const MAX_PEERS = 16; // Per dashboard safety budget, not a fixed camera count.
 const START_INTERVAL = 500;
 let lastStart = 0;
 let iceServers = [], available = new Set(), statusTime=0, statusBusy=false, lastStatus=0, turnConfigured=false, hosted=false;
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
   for(const el of document.querySelectorAll('[data-rate]'))if(el.dataset.rate===id)el.textContent=text;
 }
 function elements(id) {
   return [...document.querySelectorAll('img[data-cam]')].find(el=>el.dataset.cam===id);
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
     const suffix=hosted&&!turnConfigured?' · TURN not configured':'';
     reasons.set(p.id,reason+suffix);
     if(img)img.dataset.rtcReason=reason+suffix;
     label(p.id,'● JPEG fallback · '+reason+suffix);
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
   p.video.hidden=!p.playing;
   img.hidden=p.playing;
   if(p.playing){img.dataset.rtc='1';delete img.dataset.rtcReason;}else delete img.dataset.rtc;
   if(p.video.paused)p.video.play().catch(()=>{});
 }
 async function gather(pc) {
   if(pc.iceGatheringState==='complete')return;
   await new Promise((resolve,reject)=>{
     const cleanup=()=>{clearTimeout(t);pc.removeEventListener('icegatheringstatechange',check);};
     const check=()=>{if(pc.iceGatheringState==='complete'){cleanup();resolve();}};
     const t=setTimeout(()=>{cleanup();reject(Error('ICE gathering timeout'));},25000);
     pc.addEventListener('icegatheringstatechange',check);check();
   });
 }
 async function start(id) {
   const pc=new RTCPeerConnection({iceServers});
   const p={id,pc,closed:false,playing:false,started:Date.now(),lastVisible:Date.now(),lastLease:0,leaseBusy:false,route:'',statsBusy:false,statsTime:0,disconnectSince:0};
   peers.set(id,p);
   reasons.set(id,'connecting WebRTC');
   label(id,'Connecting WebRTC…');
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
     await gather(pc);
     if(p.closed)return;
     const offer=await post('/rtc/offer',{camera:id,sdp:pc.localDescription.sdp});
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
         p.lastLease=Date.now();p.answered=true;return;
       }
       if(['failed','expired'].includes(a.status))throw Error(a.status);
       await pause(1000);
     }
     if(!p.closed)throw Error('Answer timeout');
   }catch(e){if(!p.closed)close(p,true,e.message==='ICE gathering timeout'?'ICE gathering timeout':e.message==='Answer timeout'?'signaling timeout':(/^HTTP \d+$/.test(e.message||'')?e.message:'negotiation failed'));}
 }
 function lease(p) {
   if(!p.answered||p.leaseBusy||Date.now()-p.lastLease<12000)return;
   p.leaseBusy=true;
   post('/rtc/answer',{id:p.sid}).then(r=>{
     if(r.status!=='answered')close(p,true,'session expired');
     else p.lastLease=Date.now();
   }).catch(()=>{if(Date.now()-p.lastLease>45000)close(p,true,'signaling interrupted');})
   .finally(()=>p.leaseBusy=false);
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
   if(document.hidden||!window.RTCPeerConnection||!window.isSecureContext){
     for(const p of [...peers.values()])close(p);
     return;
   }
   const images=[...document.querySelectorAll('img[data-cam]')];
   if(!images.length){for(const p of [...peers.values()])close(p);return;}
   const now=Date.now();
   if(!statusBusy&&now-statusTime>5000){
     statusBusy=true;statusTime=now;
     post('/rtc/status',{}).then(r=>{available=new Set(r.available||[]);iceServers=r.iceServers||[];turnConfigured=!!r.turnConfigured;hosted=!!r.hosted;lastStatus=Date.now();}).catch(()=>{if(Date.now()-lastStatus>20000)available=new Set();}).finally(()=>statusBusy=false);
   }
   const all=new Map(images.map(im=>[im.dataset.cam,im]));
   const onscreen=new Map(images.filter(visible).map(im=>[im.dataset.cam,im]));
   // Small grids keep all their camera streams, even during scrolling.
   // Large grids prioritize visible tiles and retain spare capacity for existing streams.
   const shown=all.size<=MAX_PEERS?all:new Map([...onscreen].slice(0,MAX_PEERS));
   for(const p of [...peers.values()]){
     const img=shown.get(p.id);
     if(!img){
       if(!all.has(p.id)||now-p.lastVisible>10000)close(p);
       continue;
     }
     p.lastVisible=now;
     mount(p,img);lease(p);
     if(!p.playing){img.dataset.rtcReason='connecting WebRTC';label(p.id,'Connecting WebRTC…');}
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
         if(now-p.lastFrame>10000){close(p,true,'video stalled');continue;}
       }else label(p.id,videoLabel(p,p.statsFps));
     }
   }
   // Stagger starts, but never let two stalled handshakes block every other camera.
   for(const [id,img] of shown){
     if(peers.has(id))continue;
     if(!available.has(id)&&lastStatus){img.dataset.rtcReason='connector not ready';continue;}
     if(reasons.has(id))img.dataset.rtcReason=reasons.get(id);
     else if(available.has(id))img.dataset.rtcReason='waiting for WebRTC';
     if(peers.size>=MAX_PEERS){img.dataset.rtcReason='dashboard stream capacity';continue;}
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
   cameraCount:new Set([...document.querySelectorAll('img[data-cam]')].map(im=>im.dataset.cam)).size,
   readyCount:available.size, turnConfigured, hosted,
   streams:[...document.querySelectorAll('img[data-cam]')].map((img,index)=>{
     const p=peers.get(img.dataset.cam);
     return {camera:index+1,ready:available.has(img.dataset.cam),
       state:p?.playing?'WebRTC':p?'connecting':'JPEG / waiting',
       connection:p?.pc.connectionState||null,ice:p?.pc.iceConnectionState||null,
       route:p?.route||null,fps:p?.displayFps??p?.statsFps??null,reason:p?.playing?null:reasons.get(img.dataset.cam)||img.dataset.rtcReason||null};
   })
 });
 setInterval(tick,500);
 addEventListener('pagehide',()=>{for(const p of [...peers.values()])close(p);});
 document.addEventListener('visibilitychange',()=>{if(!document.hidden){statusTime=0;retry.clear();tick();}else tick();});
 addEventListener('online',()=>{statusTime=0;retry.clear();tick();});
})();
