const name='performax-shell-2'
const shell=['/','/leaflet.css','/leaflet.js','/pro.svg','/manifest.webmanifest']
self.addEventListener('install',e=>e.waitUntil(caches.open(name).then(c=>c.addAll(shell)).then(()=>self.skipWaiting())))
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()))
self.addEventListener('fetch',e=>{
 const u=new URL(e.request.url)
 if(e.request.method!=='GET'||u.origin!==location.origin||u.search||!shell.includes(u.pathname))return
 e.respondWith(fetch(e.request).catch(()=>caches.match(u.pathname)))
})
self.addEventListener('push',event=>{
 let payload
 try{payload=event.data.json()}catch{return}
 if(payload?.data?.type!=='inbox')return
 event.waitUntil(self.registration.showNotification('Performax Pro',{
  body:'Ada pesan baru. Buka aplikasi untuk melihat detail.',icon:'/pro.svg',tag:'pro-inbox'
 }))
})
self.addEventListener('notificationclick',event=>{
 event.notification.close()
 event.waitUntil(self.clients.openWindow('/#mail'))
})
