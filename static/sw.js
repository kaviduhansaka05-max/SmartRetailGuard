/* No authenticated pages, CCTV frames or API responses are cached. */
'use strict';
self.addEventListener('install',event=>event.waitUntil(self.skipWaiting()));
self.addEventListener('activate',event=>event.waitUntil(self.clients.claim()));
// A network-only navigation keeps private responses out of offline storage.
self.addEventListener('fetch',event=>{
  if(event.request.mode==='navigate' && new URL(event.request.url).origin===self.location.origin){
    event.respondWith(fetch(event.request).catch(()=>new Response('SmartRetailGuard is offline. Reconnect to the internet and open the app again.',{status:503,headers:{'Content-Type':'text/plain; charset=utf-8','Cache-Control':'no-store'}})));
  }
});
function destination(value){
  try{
    const u=new URL(value||'/',self.location.origin);
    if(u.origin!==self.location.origin||u.pathname!=='/')return '/';
    const view=u.searchParams.get('view');
    if(!['alerts','cameras','settings','video-tests'].includes(view))return '/';
    let path='/?view='+view;
    const id=u.searchParams.get('event');
    if(view==='alerts'&&/^[a-f0-9]{32,64}$/.test(id||''))path+='&event='+id;
    return path;
  }catch{return '/';}
}
self.addEventListener('push',event=>{
  let msg={};try{msg=event.data?.json()||{}}catch{}
  const title=typeof msg.title==='string'?msg.title.slice(0,100):'SmartRetailGuard alert';
  const body=typeof msg.body==='string'?msg.body.slice(0,250):'Open SmartRetailGuard to review.';
  const tag=typeof msg.tag==='string'&&/^srg-[a-f0-9]{48}$/.test(msg.tag)?msg.tag:'srg-notice';
  event.waitUntil(self.registration.showNotification(title,{
    body,icon:'/static/app-icon-192.png',tag,data:{url:destination(msg.url)},renotify:false
  }));
});
self.addEventListener('notificationclick',event=>{
  event.notification.close();
  const url=new URL(destination(event.notification.data?.url),self.location.origin).href;
  event.waitUntil((async()=>{
    const clients=await self.clients.matchAll({type:'window',includeUncontrolled:true});
    // Never navigate a different origin. Reopen through normal authentication.
    for(const client of clients){
      if(new URL(client.url).origin===self.location.origin){
        try{const opened=await client.navigate(url);if(opened){await opened.focus();return;}}catch{}
      }
    }
    await self.clients.openWindow(url);
  })());
});
