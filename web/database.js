// Raw persistence only. One global revision protects all file domains.
export const databaseName='nte-gear-optimizer:'+new URL('./',import.meta.url).pathname;
export function openDatabase(){return new Promise((resolve,reject)=>{
 let request;try{request=indexedDB.open(databaseName,2);}catch(error){reject(error);return;}
 let rejected=false;
 request.onupgradeneeded=()=>{for(const name of ['files','meta'])if(!request.result.objectStoreNames.contains(name))request.result.createObjectStore(name,{keyPath:'name'});};
 request.onerror=()=>{rejected=true;reject(request.error);};
 request.onblocked=()=>{rejected=true;reject(Error('Lokaler Speicher ist in einem anderen Tab geöffnet. Bitte den anderen Tab schließen.'));};
 request.onsuccess=()=>{const db=request.result;if(rejected){db.close();return;}db.onversionchange=()=>db.close();resolve(db);};
});}
export function readSnapshot(db){return new Promise((resolve,reject)=>{
 const tx=db.transaction(['files','meta'],'readonly'),request=tx.objectStore('files').getAll(),revisionRequest=tx.objectStore('meta').get('revision');let rows=[],revision=null;
 request.onsuccess=()=>{rows=request.result;};revisionRequest.onsuccess=()=>{revision=revisionRequest.result?.value??null;};
 tx.oncomplete=()=>resolve({files:Object.fromEntries(rows.map(row=>[row.name,row.text])),revision});
 tx.onabort=()=>reject(tx.error||Error('Lesen abgebrochen'));tx.onerror=()=>{};
});}
export async function readFiles(db){return(await readSnapshot(db)).files;}
export function writeFiles(db,changes,observe){return new Promise((resolve,reject)=>{
 let tx,conflict=null,newRevision;
 try{
  tx=db.transaction(['files','meta'],'readwrite');if(observe)observe(tx);
  const store=tx.objectStore('files'),meta=tx.objectStore('meta');
  const fail=()=>{conflict=Object.assign(Error('In einem anderen Tab geändert. Bitte neu laden. Letzte Änderung hier nicht gespeichert.'),{code:'NTE_STALE_STORAGE'});tx.abort();};
  const apply=()=>{newRevision=crypto.randomUUID();for(const [name,text]of Object.entries(changes.files))store.put({name,text});for(const name of changes.removed)store.delete(name);meta.put({name:'revision',value:newRevision});};
  if(Object.hasOwn(changes,'expected_revision')){
   const request=meta.get('revision');request.onsuccess=()=>{try{if((request.result?.value??null)!==changes.expected_revision){fail();return;}apply();}catch(error){try{tx.abort();}catch{}reject(error);}};
  }else if(changes.expected){
   // Existing CI fixture/corruption writers retain their exact full-state CAS.
   // Product writes always use expected_revision, never this expensive path.
   const request=store.getAll();request.onsuccess=()=>{try{const current=Object.fromEntries(request.result.map(row=>[row.name,row.text])),expected=changes.expected;
    if(Object.keys(current).length!==Object.keys(expected).length||Object.entries(expected).some(([name,text])=>current[name]!==text)){fail();return;}apply();}catch(error){try{tx.abort();}catch{}reject(error);}};
  }else{throw Error('Speicherstand fehlt. Bitte neu laden; die letzte Änderung wurde nicht gespeichert.');}
 }catch(error){if(tx)try{tx.abort();}catch{}reject(error);return;}
 tx.oncomplete=()=>resolve(newRevision);tx.onabort=()=>reject(conflict||tx.error||Error('Speichern abgebrochen'));tx.onerror=()=>{};
});}
