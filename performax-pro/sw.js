const name='performax-shell-11'
const shell=['/','/leaflet.css','/leaflet.js','/pro.svg','/manifest.webmanifest']
self.addEventListener('install',e=>e.waitUntil(caches.open(name).then(c=>c.addAll(shell)).then(()=>self.skipWaiting())))
self.addEventListener('activate',e=>e.waitUntil(Promise.all([self.clients.claim(),caches.delete('performax-shell-10-zai2'),caches.delete('performax-shell-10-zai'),caches.delete('performax-shell-10'),caches.delete('performax-shell-9'),caches.delete('performax-shell-8'),caches.delete('performax-shell-2'),caches.delete('performax-shell-4'),caches.delete('performax-shell-6')])))
self.addEventListener('fetch',e=>{
 const u=new URL(e.request.url)
 if(e.request.method!=='GET'||u.origin!==location.origin||u.search||!shell.includes(u.pathname))return
 e.respondWith(fetch(e.request).catch(()=>caches.match(u.pathname)))
})
self.addEventListener('push',event=>{
 let payload
 try{payload=event.data.json()}catch{return}
 if(payload?.data?.type==='browser-probe'){
  const {proof,mode}=payload.data
  if(!['web','pwa'].includes(mode)||!proof)return
  event.waitUntil((async()=>{
   const label=mode==='pwa'?'PWA':'Web'
   await self.registration.showNotification('Performax Pro · '+label,{
    body:'Tes notifikasi Owner berhasil diterima.',icon:'/pro.svg',tag:'pro-test-'+mode})
   const r=await fetch('/api/browser-shown',{method:'POST',credentials:'same-origin',
    headers:{'Content-Type':'application/json'},body:JSON.stringify({proof})})
   if(r.ok)for(const client of await self.clients.matchAll({type:'window',includeUncontrolled:true}))
    client.postMessage({type:'pro-shown',mode})
  })())
  return
 }
 if(payload?.data?.type!=='inbox')return
 event.waitUntil(self.registration.showNotification('Performax Pro',{
  body:'Ada pesan baru. Buka aplikasi untuk melihat detail.',icon:'/pro.svg',tag:'pro-inbox'
 }))
})
self.addEventListener('notificationclick',event=>{
 event.notification.close()
 event.waitUntil(self.clients.openWindow('/#mail'))
})
