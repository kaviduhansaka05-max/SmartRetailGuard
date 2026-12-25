// Same-PC WebRTC playback. Existing JPEG preview remains the fallback.
(() => {
 const peers = new Map(), retry = new Map();
 let iceServers = [], available = new Set(), statusTime=0, statusBusy=false;
 const pause = ms => new Promise(resolve => setTimeout(resolve,ms));
 async function post(path, body) {
   const ctrl=new AbortController(), timeout=setTimeout(()=>ctrl.abort(),5000);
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
 function close(p, failed=false) {
   if(p.closed)return;
   p.closed=true;peers.delete(p.id);
   restore(p);
   p.pc.close();
   if(p.video){p.video.srcObject=null;}
   if(p.sid)post('/rtc/close',{id:p.sid}).catch(()=>{});
   if(failed){retry.set(p.id,Date.now()+12000);label(p.id,'● JPEG fallback');}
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
       if(!p.closed)mount(p,elements(p.id));
     });
   }
   if(p.video.parentElement!==img.parentElement)img.after(p.video);
   p.video.hidden=!p.playing;
   img.hidden=p.playing;
   if(p.playing)img.dataset.rtc='1';else delete img.dataset.rtc;
   if(p.video.paused)p.video.play().catch(()=>{});
 }
 async function gather(pc) {
   if(pc.iceGatheringState==='complete')return;
   await new Promise((resolve,reject)=>{
     const cleanup=()=>{clearTimeout(t);pc.removeEventListener('icegatheringstatechange',check);};
     const check=()=>{if(pc.iceGatheringState==='complete'){cleanup();resolve();}};
     const t=setTimeout(()=>{cleanup();reject(Error('ICE gathering timeout'));},15000);
     pc.addEventListener('icegatheringstatechange',check);check();
   });
 }
 async function start(id) {
   const pc=new RTCPeerConnection({iceServers});
   const p={id,pc,closed:false,playing:false,started:Date.now(),lastVisible:Date.now(),lastLease:0,leaseBusy:false};
   peers.set(id,p);
   label(id,'Connecting video…');
   pc.ontrack=e=>{
     if(p.closed)return;
     p.stream=e.streams[0]||new MediaStream([e.track]);
     e.track.onended=()=>close(p,true);
     mount(p,elements(id));
   };
   pc.onconnectionstatechange=()=>{
     if(['failed','closed'].includes(pc.connectionState))close(p,true);
   };
   try {
     pc.addTransceiver('video',{direction:'recvonly'});
     await pc.setLocalDescription(await pc.createOffer());
     await gather(pc);
     if(p.closed)return;
     const offer=await post('/rtc/offer',{camera:id,sdp:pc.localDescription.sdp});
     p.sid=offer.id;
     if(p.closed){post('/rtc/close',{id:p.sid}).catch(()=>{});return;}
     for(let j=0;j<75&&!p.closed;j++){
       const a=await post('/rtc/answer',{id:p.sid});
       if(a.status==='answered'){
         if(!p.closed)await pc.setRemoteDescription({type:'answer',sdp:a.sdp});
         p.lastLease=Date.now();p.answered=true;return;
       }
       if(['failed','expired'].includes(a.status))throw Error(a.status);
       await pause(400);
     }
     if(!p.closed)throw Error('Answer timeout');
   }catch(e){if(!p.closed)close(p,true);}
 }
 function lease(p) {
   if(!p.answered||p.leaseBusy||Date.now()-p.lastLease<5000)return;
   p.leaseBusy=true;
   post('/rtc/answer',{id:p.sid}).then(r=>{
     if(r.status!=='answered')close(p,true);
     else p.lastLease=Date.now();
   }).catch(()=>{if(Date.now()-p.lastLease>18000)close(p,true);})
   .finally(()=>p.leaseBusy=false);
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
   if(!statusBusy&&now-statusTime>2000){
     statusBusy=true;statusTime=now;
     post('/rtc/status',{}).then(r=>{available=new Set(r.available||[]);iceServers=r.iceServers||[]}).catch(()=>available=new Set()).finally(()=>statusBusy=false);
   }
   const shown=new Map(images.filter(visible).map(im=>[im.dataset.cam,im]));
   for(const p of [...peers.values()]){
     const img=shown.get(p.id);
     if(!img){
       if(now-p.lastVisible>1200)close(p);
       continue;
     }
     p.lastVisible=now;
     mount(p,img);lease(p);
     if(!p.playing&&now-p.started>50000){close(p,true);continue;}
     if(p.playing){
       const frames=p.video.getVideoPlaybackQuality?.().totalVideoFrames;
       if(Number.isFinite(frames)){
         if(p.previousFrames===null||p.previousFrames===undefined){p.previousFrames=frames;p.sampleTime=now;p.lastFrame=now;}
         if(now-p.sampleTime>=1000){
           const count=frames-p.previousFrames, fps=count*1000/(now-p.sampleTime);
           if(count>0)p.lastFrame=now;
           label(p.id,'● WebRTC · '+fps.toFixed(1)+' fps');
           p.previousFrames=frames;p.sampleTime=now;
         }
         if(now-p.lastFrame>6000){close(p,true);continue;}
       }else label(p.id,'● WebRTC live');
     }
   }
   // Start at most one new negotiation per tick to avoid CPU spikes.
   for(const [id] of shown){
     if(peers.size>=8)break;
     if(available.has(id)&&!peers.has(id)&&now>(retry.get(id)||0)){
       start(id).catch(()=>retry.set(id,Date.now()+12000));break;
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
 setInterval(tick,500);
 addEventListener('pagehide',()=>{for(const p of [...peers.values()])close(p);});
 document.addEventListener('visibilitychange',tick);
})();
