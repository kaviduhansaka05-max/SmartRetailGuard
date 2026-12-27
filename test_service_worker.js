const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const origin = 'https://retail.example';
const handlers = {};
const notices = [];
const opened = [];
const self = {
  location: {origin},
  addEventListener: (name, handler) => { handlers[name] = handler; },
  registration: {showNotification: async (title, options) => notices.push({title, ...options})},
  clients: {matchAll: async () => [], openWindow: async url => opened.push(url)},
  skipWaiting: async () => {},
};
vm.runInNewContext(fs.readFileSync('static/sw.js', 'utf8'), {self, URL, Response, fetch});
async function dispatch(type, event) {
  let result;
  handlers[type]({...event, waitUntil: promise => {result=promise;}});
  await result;
}
(async()=>{
  await dispatch('push', {data:{json:()=>({title:'Review requested',body:'Open the app',url:'/?view=alerts&event='+'a'.repeat(32)})}});
  assert.equal(notices[0].data.url,'/?view=alerts&event='+'a'.repeat(32));
  await dispatch('push', {data:{json:()=>({url:'https://other.example/?view=alerts'})}});
  assert.equal(notices[1].data.url,'/');
  await dispatch('push', {data:{json:()=>({url:'/?view=settings&event=bad'})}});
  assert.equal(notices[2].data.url,'/?view=settings');
  await dispatch('push', {data:{json:()=>({url:'/?view=video-tests'})}});
  assert.equal(notices[3].data.url,'/?view=video-tests');
  await dispatch('notificationclick', {notification:{close(){},data:{url:notices[0].data.url}}});
  assert.equal(opened[0],origin+notices[0].data.url);
  await dispatch('notificationclick', {notification:{close(){},data:{url:'https://other.example/'}}});
  assert.equal(opened[1],origin+'/');
  console.log('Service worker push and safe notification navigation passed');
})().catch(e=>{console.error(e);process.exitCode=1});
