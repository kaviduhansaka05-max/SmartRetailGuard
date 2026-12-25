/* Account-scoped push subscription settings. All permissions require a user action. */
(() => {
  'use strict';
  const supports = () => window.isSecureContext && 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
  const standalone = () => matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
  const ios = () => /iPhone|iPad|iPod/i.test(navigator.userAgent) || (navigator.platform==='MacIntel' && navigator.maxTouchPoints>1);
  let installPrompt=null, registration=null, regPromise=null, state=null, account=null, browserSub=null, matched=false;
  let lastFetch=0, loading=null, action=false, result='', resultError=false, token=0;
  const box=()=>document.getElementById('mobile-push');
  const prefs=()=>Object.fromEntries(['shopfloor','cashier','offline'].map(f=>[f,!!document.getElementById('push-'+f)?.checked]));
  async function request(path,obj={}){
    const r=await fetch('/push/'+path,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-SRG':'1'},body:JSON.stringify(obj)});
    let d={};try{d=await r.json()}catch{}
    if(!r.ok)throw Error(d.error||'Server returned '+r.status+'. Please sign in again if needed.');
    return d;
  }
  function reg(){
    if(!navigator.serviceWorker||!isSecureContext)return Promise.reject(Error('A secure HTTPS website is required.'));
    if(!regPromise){
      regPromise=navigator.serviceWorker.register('/sw.js',{scope:'/'}).then(()=>Promise.race([
        navigator.serviceWorker.ready,new Promise((_,reject)=>setTimeout(()=>reject(Error('App service worker is not ready. Refresh and try again.')),12000))
      ])).then(r=>registration=r).catch(e=>{regPromise=null;throw e});
    }
    return regPromise;
  }
  function bytes(s){const v=atob(s.replace(/-/g,'+').replace(/_/g,'/')+'='.repeat((4-s.length%4)%4));return Uint8Array.from(v,c=>c.charCodeAt(0));}
  async function hash(s){return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(s))),v=>v.toString(16).padStart(2,'0')).join('');}
  function say(s,err=false){result=s;resultError=err;paint();}
  function statusText(){
    if(!data?.hosted)return ['Hosted website required',''];
    if(ios()&&!standalone())return ['Install on Home Screen first',''];
    if(!supports())return ['Not supported on this browser','error'];
    if(!state)return ['Checking…',''];
    if(!state.configured)return ['Server setup required','error'];
    if(Notification.permission==='denied')return ['Blocked by device permission','error'];
    if(matched)return ['Enabled on this device','active'];
    if(state.subscribed)return ['Reconnect this device','error'];
    return ['Not enabled',''];
  }
  function paint(){
    const el=box();if(!el)return;
    const [message,style]=statusText();
    const badge=el.querySelector('#push-state');badge.textContent=message;badge.className='push-state '+style;
    const usable=!!(data?.hosted&&state?.configured&&supports()&&!(ios()&&!standalone())&&registration);
    for(const b of el.querySelectorAll('[data-push]')){
      const a=b.dataset.push;
      if(a==='install')continue;
      b.disabled=action || (a==='enable'?!usable:a==='disable'?!state?.subscribed&&!browserSub:!usable||!matched);
      if(a==='enable')b.textContent=matched?'Refresh subscription':'Enable on this device';
    }
    for(const f of ['shopfloor','cashier','offline']){
      const input=el.querySelector('#push-'+f);input.disabled=action||!usable;
      if(!input.dataset.touched)input.checked=state?.preferences?.[f]!==false;
    }
    const messageBox=el.querySelector('#push-result');
    const test=state?.last_test;
    let last='';
    if(test){
      const labels={queued:'Test queued for delivery.',sending:'Sending test…',accepted:'Push service accepted the test. Check your phone.',failed:'Test failed: '+test.detail,expired:'Test delivery window expired.',cancelled:'Test cancelled.'};
      last=labels[test.status]||'';
    }
    messageBox.textContent=result||last;
    messageBox.dataset.error=String(resultError||(!result&&['failed','expired'].includes(test?.status)));
    const master=el.querySelector('#push-master');master.textContent=data?.notify?'Alerts are enabled in Store & notifications.':'Turn on “Notify me about new alerts” above to receive actual incident notifications. The test button still works.';
    el.querySelector('#push-install').hidden=standalone();
  }
  async function refresh(force=false){
    if(!data?.store||!data.hosted){state=null;matched=false;paint();return;}
    const user=data.email;
    if(account!==user){account=user;state=null;matched=false;browserSub=null;lastFetch=0;token++;result='';resultError=false;loading=null;}
    if(!force&&state&&Date.now()-lastFetch<15000){paint();return;}
    if(loading)return loading;
    const mine=token;
    const task=(async()=>{
      try{
        const next=await request('status');if(mine!==token)return;
        state=next;lastFetch=Date.now();
        if(supports()&&!(ios()&&!standalone())){
          try{const r=await reg();const s=await r.pushManager.getSubscription();if(mine!==token)return;browserSub=s;matched=!!(s&&next.subscribed&&next.endpoint_id===await hash(s.endpoint));}catch{matched=false;}
        }else {browserSub=null;matched=false;}
        if(mine===token)paint();
      }catch(e){if(mine===token&&box()){result=e.message;resultError=true;paint();}}
    })();
    loading=task;try{await task}finally{if(loading===task)loading=null;}
  }
  function installHelp(){
    if(standalone()){toast('SmartRetailGuard is already installed.');return;}
    if(installPrompt){const prompt=installPrompt;installPrompt=null;prompt.prompt();prompt.userChoice.finally(()=>onRender());return;}
    show('Install SmartRetailGuard',`<div class="push-install-help">${ios()?'<p><b>iPhone / iPad</b></p><ol><li>Open this HTTPS website in Safari.</li><li>Tap Share, then <b>Add to Home Screen</b>.</li><li>Open the SmartRetailGuard icon and sign in.</li><li>Go to Settings → Mobile notifications and enable alerts.</li></ol><p>Web Push requires iOS / iPadOS 16.4 or later.</p>':'<p><b>Android / Chrome</b></p><ol><li>Open this HTTPS website in Chrome.</li><li>Tap the browser menu (⋮), then <b>Install app</b> or Add to Home screen.</li><li>Open the installed app and sign in.</li><li>Go to Settings → Mobile notifications and enable alerts.</li></ol>'}<p>Notifications appear on the phone only when permission and system notification settings allow them.</p></div>`);
  }
  function onRender(){
    document.querySelectorAll('[data-push="install"]').forEach(b=>b.hidden=standalone());
    if(data?.store&&data.hosted){refresh();}else paint();
  }
  function resetInputs(){box()?.querySelectorAll('.push-options input').forEach(i=>delete i.dataset.touched);}
  async function subscribe(){
    if(!state?.configured||!registration||!supports())throw Error('Open the installed app on HTTPS and wait for setup to finish.');
    if(Notification.permission==='denied')throw Error('Notifications are blocked. Allow them in your phone or browser settings, then try again.');
    const desired=prefs();
    const publicKey=bytes(state.public_key);
    let sub=browserSub;
    if(sub){
      const oldKey=sub.options?.applicationServerKey;
      const correct=oldKey&&new Uint8Array(oldKey).length===publicKey.length&&new Uint8Array(oldKey).every((v,i)=>v===publicKey[i]);
      if(!matched||!correct){
        await sub.unsubscribe();browserSub=null;matched=false;
        // A fresh click preserves the user activation required on iOS.
        say('Old subscription removed. Tap Enable on this device again.');return;
      }
    }
    if(!sub){
      // subscribe() is invoked directly from the click when there is no old subscription.
      // The browser handles its permission prompt; do not ask permission at page load.
      sub=await registration.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:publicKey});
    }
    await request('subscribe',{subscription:sub.toJSON(),preferences:desired});
    matched=true;browserSub=sub;resetInputs();await refresh(true);say('Phone notifications enabled. Try sending a test.');
  }
  async function disable(){
    await request('disable');
    if(browserSub){try{await browserSub.unsubscribe()}catch{}}
    matched=false;browserSub=null;resetInputs();await refresh(true);say('Notifications disabled on this device.');
  }
  async function save(){await request('preferences',prefs());resetInputs();await refresh(true);say('Notification preferences saved.');}
  async function test(){
    await request('test');say('Test queued. You can lock your phone now.');await refresh(true);
    // Delivery status is recorded by the server, not inferred from a successful request.
    const until=Date.now()+45000;
    const poll=async()=>{
      if(Date.now()>until||!data?.store)return;
      await refresh(true);
      if(state?.last_test?.status==='accepted'){say('Push service accepted the test. Check your phone.');return;}
      if(!state?.subscribed){say('Subscription expired. Enable notifications again.',true);return;}
      if(['failed','expired','cancelled'].includes(state?.last_test?.status)){say(state.last_test.detail||'Test not sent.',true);return;}
      setTimeout(poll,2500);
    };
    setTimeout(poll,2000);
  }
  async function afterLogout(){
    token++;account=null;state=null;matched=false;
    if(registration){
      try{const s=await registration.pushManager.getSubscription();if(s)await s.unsubscribe();const ns=await registration.getNotifications();ns.forEach(n=>n.close());}catch{}
    }
  }
  window.addEventListener('beforeinstallprompt',e=>{e.preventDefault();installPrompt=e;onRender();});
  window.addEventListener('appinstalled',()=>{installPrompt=null;onRender();toast('SmartRetailGuard installed. Open Settings to enable notifications.');});
  document.addEventListener('change',e=>{if(e.target.matches('.push-options input'))e.target.dataset.touched='1';});
  document.addEventListener('click',e=>{
    const b=e.target.closest('[data-push]');if(!b)return;
    e.preventDefault();const a=b.dataset.push;
    if(a==='install'){installHelp();return;}
    if(action||b.disabled)return;
    if(!(a in {enable:1,disable:1,save:1,test:1}))return;
    action=true;result='';resultError=false;paint();
    const handler={enable:subscribe,disable,save,test}[a];
    // Call synchronously to retain notification permission user activation.
    handler().catch(e=>say(e.name==='NotAllowedError'?'Notification permission was not granted. Check your device settings.':e.message,true)).finally(()=>{action=false;paint();});
  });
  document.addEventListener('visibilitychange',()=>{if(!document.hidden&&data?.store)refresh(true);});
  window.SRGPush={onRender,afterLogout};
  if(isSecureContext&&navigator.serviceWorker)reg().catch(()=>{});
  if(typeof data!=='undefined')onRender();
  setInterval(()=>{if(box()&&!document.hidden&&!action)refresh(true);},8000);
})();
