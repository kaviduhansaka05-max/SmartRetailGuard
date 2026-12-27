'use strict';
const by=id=>document.getElementById('vt-'+id);
const args=new URLSearchParams(location.hash.slice(1));
const spec={origin:args.get('origin')||'',id:args.get('id')||'',ticket:args.get('ticket')||''};
history.replaceState(null,'','/');
let valid=false;
try{const u=new URL(spec.origin);valid=u.protocol==='https:'&&u.origin===spec.origin&&/^[a-f0-9]{32}$/.test(spec.id)&&/^[A-Za-z0-9_-]{43}$/.test(spec.ticket);}catch{}
by('destination').textContent=valid?'Results destination: '+spec.origin:'Open this page from Upload video for testing on your hosted SmartRetailGuard dashboard.';
by('start').disabled=!valid;
if(valid)by('back').href=spec.origin+'/?view=video-tests';
const player=by('player'),canvas=by('canvas'),ctx=canvas.getContext('2d');
let zones={},image=null,drag=null,blob=null;
const analytics=()=>by('analytics').checked||by('mode').value==='analytics';
function required(){const r=[];if(['cashier','both'].includes(by('mode').value))r.push('cashier','queue');if(analytics())for(const k of ['entrance','shelf','queue'])if(!r.includes(k))r.push(k);return r;}
function paint(){
  if(image){ctx.drawImage(image,0,0,canvas.width,canvas.height);
    const all={...zones};if(drag)all[drag.k]=drag.box;
    for(const [k,b] of Object.entries(all)){ctx.strokeStyle=({cashier:'#38bdf8',queue:'#4ade80',entrance:'#fbbf24',shelf:'#e879f9'})[k];ctx.lineWidth=3;ctx.strokeRect(b[0]*canvas.width,b[1]*canvas.height,(b[2]-b[0])*canvas.width,(b[3]-b[1])*canvas.height);ctx.font='bold 16px sans-serif';ctx.fillStyle=ctx.strokeStyle;ctx.fillText(k,b[0]*canvas.width+5,Math.max(18,b[1]*canvas.height+18));}}
  const next=required().find(k=>!zones[k]);
  by('hint').textContent=next?'Draw the '+next+' rectangle on the preview.':'All required zones marked. Ready to analyse.';
  by('dir-box').hidden=!analytics();canvas.hidden=!required().length;
}
function grab(){if(!player.videoWidth)return;const im=document.createElement('canvas');const scale=Math.min(1,1000/player.videoWidth);im.width=Math.round(player.videoWidth*scale);im.height=Math.round(player.videoHeight*scale);im.getContext('2d').drawImage(player,0,0,im.width,im.height);canvas.width=im.width;canvas.height=im.height;image=im;paint();}
by('file').onchange=()=>{if(blob)URL.revokeObjectURL(blob);zones={};image=null;const f=by('file').files[0];if(!f)return;blob=URL.createObjectURL(f);player.src=blob;by('preview').hidden=false;by('error').textContent='';paint();};
player.onloadeddata=grab;player.onerror=()=>by('error').textContent='Preview codec not supported. Use H.264 MP4 when marking zones.';
by('grab').onclick=grab;by('reset').onclick=()=>{zones={};paint();};
by('mode').onchange=by('analytics').onchange=()=>{zones={};paint();};
function pos(e){const r=canvas.getBoundingClientRect();return [(e.clientX-r.left)/r.width,(e.clientY-r.top)/r.height].map(x=>Math.max(0,Math.min(1,x)));}
canvas.onpointerdown=e=>{const k=required().find(k=>!zones[k]);if(k&&image){const p=pos(e);drag={k,p,box:[...p,...p]};canvas.setPointerCapture(e.pointerId);}};
canvas.onpointermove=e=>{if(!drag)return;const p=pos(e),a=drag.p;drag.box=[Math.min(p[0],a[0]),Math.min(p[1],a[1]),Math.max(p[0],a[0]),Math.max(p[1],a[1])];paint();};
canvas.onpointerup=e=>{if(!drag)return;canvas.onpointermove(e);const b=drag.box;if(b[2]-b[0]>.015&&b[3]-b[1]>.015)zones[drag.k]=b;drag=null;paint();};
canvas.onpointercancel=()=>{drag=null;paint();};
by('start').onclick=async()=>{const file=by('file').files[0];if(!valid||!file||file.size>512*1024*1024||required().some(k=>!zones[k])||!by('consent').checked){by('error').textContent='Choose a video, mark required zones, and confirm test result sharing.';return;}by('start').disabled=true;by('error').textContent='Starting local analysis…';player.pause();
  const f=new FormData();f.append('video',file);f.append('spec',JSON.stringify({...spec,mode:by('mode').value,analytics:analytics(),zones,direction:by('direction').value}));
  try{const r=await fetch('/start',{method:'POST',headers:{'X-SRG':'1'},body:f});const d=await r.json();if(!r.ok)throw Error(d.error||'Could not start.');by('error').textContent='';by('form').hidden=true;by('progress').hidden=false;poll();}
  catch(e){by('error').textContent=e.message;by('start').disabled=false;}
};
async function poll(){try{const r=await fetch('/status/'+spec.id);if(!r.ok)throw Error('Local runner is unavailable.');const s=await r.json();by('bar').value=s.progress;by('status').textContent=s.message;by('phase').textContent=s.phase==='completed'?'Analysis complete':s.phase==='failed'?'Analysis stopped':'Analysing recorded video';if(s.phase==='running')setTimeout(poll,1500);}catch(e){by('status').textContent=e.message;}}
