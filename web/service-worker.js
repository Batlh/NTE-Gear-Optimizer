const VERSION='nte-2B-3-@@VERSION@@';
const FILES=@@FILES@@;
const CSP=@@CSP@@;
const ROOT=new URL(self.registration.scope);
const REPAIR=new URL('__nte_redirect_repair',ROOT);
async function digest(response){return [...new Uint8Array(await crypto.subtle.digest('SHA-256',await response.arrayBuffer()))].map(x=>x.toString(16).padStart(2,'0')).join('');}
let received=0,lastByteNotice=0;
async function normalized(response,name){
 if(!response.ok||!response.url||new URL(response.url).origin!==ROOT.origin)throw Error('Dateiherkunft oder Antwort ungültig: '+name);
 const reader=response.body.getReader(),chunks=[];
 while(true){const {done,value}=await reader.read();if(done)break;chunks.push(value);received+=value.byteLength;if(Date.now()-lastByteNotice>100){lastByteNotice=Date.now();await progress(0,Object.keys(FILES).length);}}
 const clean=new Response(new Blob(chunks),{status:response.status,statusText:response.statusText,headers:response.headers});
 if(await digest(clean.clone())!==FILES[name])throw Error('Datei passt nicht zur geladenen Version: '+name);
 return clean;
}
async function verified(name,cache){
 const url=new URL(name==='index.html'?'./':name,ROOT);
 let response;
 try{response=await normalized(await fetch(url,{cache:'force-cache'}),name);}catch{response=await normalized(await fetch(url,{cache:'reload'}),name);}
 await cache.put(new URL(name,ROOT),response.clone());return response;
}
async function progress(completed,total){for(const client of await self.clients.matchAll({type:'window',includeUncontrolled:true})){if(client.url.startsWith(ROOT.href))client.postMessage({type:'nte_cache_progress',completed,total,bytes_received:received,version:VERSION});}}
self.addEventListener('install',event=>event.waitUntil((async()=>{
 try{
 let repair=false;
 const existing=await caches.keys(),alreadyMigrated=existing.some(name=>name.startsWith('nte-2B-3-')&&name!==VERSION);
 for(const name of existing){if(!alreadyMigrated&&name.startsWith('nte-2B-2-')){const old=await(await caches.open(name)).match(new URL('index.html',ROOT));if(old?.redirected)repair=true;}}
 const cache=await caches.open(VERSION),names=Object.keys(FILES);let next=0,completed=0;
 await Promise.all(Array.from({length:4},async()=>{while(next<names.length){const name=names[next++];await verified(name,cache);await progress(++completed,names.length);}}));
 if(repair){await cache.put(REPAIR,new Response('complete'));await self.skipWaiting();}
 }catch(error){for(const client of await self.clients.matchAll({type:'window',includeUncontrolled:true})){if(client.url.startsWith(ROOT.href))client.postMessage({type:'nte_cache_error',message:String(error),stack:error.stack});}throw error;}
})()));
self.addEventListener('activate',event=>event.waitUntil((async()=>{
 const cache=await caches.open(VERSION);if(!await cache.match(REPAIR))return;
 await self.clients.claim();for(const client of await self.clients.matchAll({type:'window'})){if(client.url.startsWith(ROOT.href))client.navigate(client.url).catch(error=>client.postMessage({type:'nte_cache_error',message:String(error),stack:error.stack}));}
})()));
self.addEventListener('fetch',event=>{
 const url=new URL(event.request.url);
 if(event.request.method!=='GET'||url.origin!==ROOT.origin||!url.pathname.startsWith(ROOT.pathname))return;
 let name=url.pathname.slice(ROOT.pathname.length);if(!name)name='index.html';if(!(name in FILES))return;
 event.respondWith((async()=>{
  const cache=await caches.open(VERSION),key=new URL(name,ROOT),saved=await cache.match(key);
  if(saved){if(!saved.redirected)return saved;try{return await normalized(saved,name);}catch{}}
  try{return await verified(name,cache);}catch{
   if(event.request.mode==='navigate')return new Response('<!doctype html><html lang="de"><meta charset="utf-8"><title>NTE – Datei fehlt</title><h1>Offline-Datei fehlt</h1><p>Bitte die Verbindung prüfen und erneut versuchen.</p><a href="./">Erneut versuchen</a></html>',{status:503,headers:{'Content-Type':'text/html; charset=utf-8','Content-Security-Policy':CSP}});
   return new Response('App-Datei fehlt oder passt nicht zur Version. Bitte Verbindung prüfen und erneut versuchen.',{status:503,headers:{'Content-Type':'text/plain'}});
  }
 })());
});
