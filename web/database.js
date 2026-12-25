// I/O only: raw native-store files. No schema, checksum or merge logic in JS.
export const databaseName='nte-gear-optimizer:'+new URL('./',import.meta.url).pathname;
export function openDatabase(){return new Promise((resolve,reject)=>{
 let request;try{request=indexedDB.open(databaseName,1);}catch(error){reject(error);return;}
 let rejected=false;
 request.onupgradeneeded=()=>{if(!request.result.objectStoreNames.contains('files'))request.result.createObjectStore('files',{keyPath:'name'});};
 request.onerror=()=>{rejected=true;reject(request.error);};
 request.onblocked=()=>{rejected=true;reject(Error('Lokaler Speicher ist in einem anderen Tab geöffnet. Bitte den anderen Tab schließen.'));};
 request.onsuccess=()=>{const db=request.result;if(rejected){db.close();return;}db.onversionchange=()=>db.close();resolve(db);};
});}
export function readFiles(db){return new Promise((resolve,reject)=>{
 const tx=db.transaction('files','readonly'),request=tx.objectStore('files').getAll();let rows=[];
 request.onsuccess=()=>{rows=request.result;};tx.oncomplete=()=>resolve(Object.fromEntries(rows.map(row=>[row.name,row.text])));
 tx.onabort=()=>reject(tx.error||Error('Lesen abgebrochen'));tx.onerror=()=>{};
});}
export function writeFiles(db,changes,observe){return new Promise((resolve,reject)=>{
 let tx,conflict=null;
 try{
  tx=db.transaction('files','readwrite');if(observe)observe(tx);
  const store=tx.objectStore('files');
  const apply=()=>{for(const [name,text]of Object.entries(changes.files))store.put({name,text});for(const name of changes.removed)store.delete(name);};
  if(changes.expected){
   const request=store.getAll();
   request.onsuccess=()=>{try{const rows=request.result,current=Object.fromEntries(rows.map(row=>[row.name,row.text])),expected=changes.expected;
    if(Object.keys(current).length!==Object.keys(expected).length||Object.entries(expected).some(([name,text])=>current[name]!==text)){
     conflict=Error('In einem anderen Tab geändert. Bitte neu laden.');tx.abort();return;
    }apply();}catch(error){try{tx.abort();}catch{}reject(error);}};
  }else apply();
 }catch(error){if(tx)try{tx.abort();}catch{}reject(error);return;}
 tx.oncomplete=()=>resolve();tx.onabort=()=>reject(conflict||tx.error||Error('Speichern abgebrochen'));tx.onerror=()=>{};
});}
