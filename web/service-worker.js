// Generated hashes are the same entries as FILE_HASHES.json, bound at build time.
const VERSION='nte-2B-2-@@VERSION@@';
const FILES=@@FILES@@;
const CSP=@@CSP@@;
const ROOT=new URL(self.registration.scope);
async function digest(response){return [...new Uint8Array(await crypto.subtle.digest('SHA-256',await response.arrayBuffer()))].map(x=>x.toString(16).padStart(2,'0')).join('');}
async function verified(name,cache){
 const url=new URL(name,ROOT);
 // Reuse a browser HTTP-cache response only after exact version hash verification.
 let response=await fetch(url,{cache:'force-cache'});
 if(!response.ok||await digest(response.clone())!==FILES[name])response=await fetch(url,{cache:'reload'});
 if(!response.ok||await digest(response.clone())!==FILES[name])throw Error('Datei passt nicht zur geladenen Version: '+name);
 await cache.put(url,response.clone());return response;
}
self.addEventListener('install',event=>event.waitUntil((async()=>{const cache=await caches.open(VERSION);const names=Object.keys(FILES);let next=0;await Promise.all(Array.from({length:4},async()=>{while(next<names.length){const name=names[next++];await verified(name,cache);}}));})()));
// No skipWaiting/claim: old clients keep their complete version; new navigation adopts next.
self.addEventListener('fetch',event=>{
 if(event.request.method!=='GET'||new URL(event.request.url).origin!==ROOT.origin)return;
 let name=new URL(event.request.url).pathname.slice(ROOT.pathname.length);if(!name)name='index.html';
 if(!(name in FILES))return;
 event.respondWith((async()=>{
  const cache=await caches.open(VERSION);const saved=await cache.match(new URL(name,ROOT));if(saved)return saved;
  try{return await verified(name,cache);}catch(error){
   if(event.request.mode==='navigate')return new Response('<!doctype html><html lang="de"><meta charset="utf-8"><title>NTE – Datei fehlt</title><h1>Offline-Datei fehlt</h1><p>Bitte die Verbindung prüfen und erneut versuchen.</p><a href="./">Erneut versuchen</a></html>',{status:503,headers:{'Content-Type':'text/html; charset=utf-8','Content-Security-Policy':CSP}});
   return new Response('App-Datei fehlt oder passt nicht zur Version. Bitte Verbindung prüfen und erneut versuchen.',{status:503,headers:{'Content-Type':'text/plain'}});
  }
 })());
});
