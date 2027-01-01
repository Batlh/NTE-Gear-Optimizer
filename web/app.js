const BUNDLE_COMMIT='__NTE_BUILD_COMMIT__';
import {openDatabase,readSnapshot,writeFiles} from './database.js';
import {Library} from './library.js';
const $=id=>document.getElementById(id);
let worker,state,metadata,sequence=0,waiting=new Map(),events=[],selection=[],startupGeneration=0,db=null,databaseRevision=null,rpcTail=Promise.resolve(),storageNote="",persistent=false,activeTransaction=null,library;
const log=(event,data={})=>{events.push({event,...data,ms:performance.now()});if(events.length>5000)events.shift();};
const text=(tag,value,parent,cls)=>{const e=document.createElement(tag);e.textContent=value;if(cls)e.className=cls;parent.append(e);return e;};
function send(message){return new Promise((resolve,reject)=>{const id=++sequence;waiting.set(id,{resolve,reject});worker.postMessage({...message,request_id:id});});}
function storageStatus(){let stampButton=$('data-stamp-notice');if(!stampButton){stampButton=document.createElement('button');stampButton.id='data-stamp-notice';stampButton.type='button';stampButton.textContent='Mit älteren Daten gespeichert – antippen';$('storage-status').before(stampButton);stampButton.onclick=async()=>{if(confirm('Diesen Vergleich ausdrücklich auf den aktuellen Datenstand übernehmen?')){try{await library.call({op:'store_adopt_stamp',confirmed:true});}catch(error){library.error(error);}}};}stampButton.hidden=!state?.storage?.current_foreign;const notices=state?.storage?.notices||[],messages=[storageNote,...(state?.storage?.warnings||[]),...(notices.length>1?['Weitere Hinweise unter Speichern und Inventar → Hinweise.']:notices)].filter(Boolean);$('storage-status').textContent=([...new Set(messages)].join(' · ')+(messages.length?' · ':'')+(persistent?'Lokal gespeichert. JSON-Export ist die Sicherung.':'Dauerhafte Speicherung nicht zugesagt. Bitte JSON als Sicherung exportieren.'));$('storage-status').classList.toggle('storage-attention',!persistent);}
function rpc(message){
 const operation=rpcTail.catch(()=>{}).then(async()=>{
  let value=await send(message);
  if(value&&typeof value==='object'&&value.files){
   const files=value.files,critical=['store_named','store_new_comparison'].includes(message.op);
   let committed=false;
   try{
    if(!db)throw Error('Lokaler Browserspeicher nicht verfügbar');
    databaseRevision=await writeFiles(db,{...files,expected_revision:databaseRevision},tx=>{activeTransaction=tx;if(library)library.commitBoundary();});
    committed=true;activeTransaction=null;
    try{await send({op:'store_ack',token:files.token});}
    catch(ackError){
     // The transaction already completed: never undo or call it unsaved.
     const confirmed=await readSnapshot(db);
     if(confirmed.revision!==databaseRevision)throw ackError;
     await send({op:'store_confirm_recover',files:confirmed.files});
     log('storage_ack_recovered');
    }
    storageNote='';log('storage_committed',{files:Object.keys(files.files).length});
   }catch(error){
    activeTransaction=null;
    if(committed){
     storageNote='Im Browser gespeichert; die Bestätigung konnte nicht abgeschlossen werden. Bitte neu laden.';
     error.storage_committed=true;
    }else{
     storageNote='Nicht gespeichert. Deine Eingaben sind noch da. '+(error.code==='NTE_STALE_STORAGE'?error.message:(error.message||String(error)));
     if(critical){value=await send({op:'store_reject',token:files.token});state=value;}
    }
    log('storage_error',{message:String(error),stack:error.stack,committed});
    if(critical){
     value.storage.persistence_notice=storageNote;
     error.storage_failure=!committed;error.restoredState=value;
     storageStatus();throw error;
    }
   }
   delete value.files;
  }
  if(value&&typeof value==='object'&&value.storage)value.storage.persistence_notice=storageNote;
  storageStatus();return value;
 });rpcTail=operation;return operation;
}
async function requestPersistence(){try{persistent=!!(navigator.storage?.persist&&await navigator.storage.persist());log('storage_persist',{granted:persistent});}catch(error){persistent=false;log('storage_persist',{granted:false,message:String(error)});}storageStatus();}
async function restartAfterCancel(){startupGeneration++;if(activeTransaction)try{activeTransaction.abort();}catch{}if(worker)worker.terminate();for(const p of waiting.values())p.reject(Error('Import abgebrochen'));waiting.clear();rpcTail=Promise.resolve();await start();}
function download(value,name){const started=performance.now(),url=URL.createObjectURL(new Blob([value],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);log('json_export',{name,duration_ms:performance.now()-started,slow:performance.now()-started>100});}

async function act(message){log('action',message);try{state=await rpc(message);render();}catch(e){log('action_error',{message:String(e),stack:e.stack});$('status').textContent=e.message||'Der Vorgang konnte nicht abgeschlossen werden.';}}
function failure(error){$('next').disabled=true;$('back').disabled=true;log('error',{message:String(error),stack:error.stack});$('status').textContent='Der Rechenkern konnte nicht geladen oder ausgeführt werden. '+(error.message||'Bitte erneut versuchen.');$('retry').hidden=false;}
let automaticReloaded=performance.getEntriesByType('navigation').some(entry=>entry.type==='reload');
let offlineErrorsBound=false;
function offlineUnavailable(error){$('offline-status').hidden=false;$('offline-status').textContent='Offline-Start nicht verfügbar';log('offline_unavailable',{message:String(error),stack:error?.stack});}
function watchUpdate(registration){
 const show=()=>{const label=$('update-status');label.hidden=false;label.textContent='Neue Version bereit. Zum Aktualisieren alle NTE-Tabs schließen und neu öffnen.';log('update_ready');};
 const watch=worker=>{if(!worker)return;const changed=()=>{if(worker.state==='installed'&&navigator.serviceWorker.controller)show();};worker.addEventListener('statechange',changed);changed();};
 if(navigator.serviceWorker.controller&&registration.waiting)show();
 watch(registration.installing);registration.addEventListener('updatefound',()=>watch(registration.installing));
}
async function ensureAppCache(){
 try{if(!navigator.serviceWorker){offlineUnavailable('Service Worker nicht verfügbar');return true;}}catch(error){offlineUnavailable(error);return true;}
 if(!offlineErrorsBound){navigator.serviceWorker.addEventListener('message',event=>{if(event.data?.type==='nte_cache_error')log('offline_package_error',{message:event.data.message,stack:event.data.stack});});offlineErrorsBound=true;}
 $('status').textContent='Lade Dateipaket für den Offline-Start …';
 return await new Promise(resolve=>{
  let settled=false,lastProgress=performance.now(),completed=-1,received=-1;
  const finish=value=>{if(settled)return;settled=true;clearInterval(timer);navigator.serviceWorker.removeEventListener('message',progress);resolve(value);};
  const fallback=error=>{if(settled)return;offlineUnavailable(error);finish(true);};
  const progress=event=>{if(event.data?.type==='nte_cache_error'){fallback(Object.assign(Error(event.data.message),{stack:event.data.stack}));return;}if(event.data?.type==='nte_cache_progress'&&(event.data.completed>completed||event.data.bytes_received>received)){completed=event.data.completed;received=event.data.bytes_received??received;lastProgress=performance.now();log('offline_progress',event.data);}};
  const timer=setInterval(()=>{if(performance.now()-lastProgress>=30000)fallback(Error('Offline-Paket: 30 Sekunden ohne Fortschritt'));},250);
  navigator.serviceWorker.addEventListener('message',progress);
  Promise.resolve().then(()=>navigator.serviceWorker.register('./sw.js')).then(registration=>{
   if(registration)watchUpdate(registration);
   if(settled)return;
   if(!registration){fallback(Error('Offline-Anmeldung vom Browser abgelehnt'));return;}
   if(navigator.serviceWorker.controller){finish(true);return;}
   if(automaticReloaded){fallback(Error('Offline-Paket übernimmt die Seite nach dem Neuladen nicht'));return;}
   const activate=()=>{if(settled)return;automaticReloaded=true;log('offline_auto_reload');finish(false);location.reload();};
   if(registration.active){activate();return;}
   const current=registration.installing||registration.waiting;
   if(!current){fallback(Error('Offline-Anmeldung ohne aktiven Worker'));return;}
   const check=()=>{if(current.state==='activated')activate();else if(current.state==='redundant')fallback(Error('Offline-Dateipaket konnte nicht installiert werden'));};
   current.addEventListener('statechange',check);check();
  }).catch(fallback);
 });
}
async function start(){
 const generation=++startupGeneration;state=undefined;
 $('reload-link').hidden=true;$('library').disabled=true;$('next').disabled=true;$('back').disabled=true;
 if(worker)worker.terminate();for(const p of waiting.values())p.reject(Error('Neustart'));waiting.clear();
 $('retry').hidden=true;$('status').textContent='Lade Rechenkern …';
 try{
  if(!await ensureAppCache())return;
  metadata=await(await fetch('./build.json')).json();if(metadata.commit!==BUNDLE_COMMIT)throw Error('Dateien verschiedener Versionen. Bitte erneut versuchen.');
  let files={};try{if(!db)db=await openDatabase();const snapshot=await readSnapshot(db);files=snapshot.files;databaseRevision=snapshot.revision;}catch(error){db=null;storageNote='Lokaler Speicher nicht verfügbar: '+String(error)+'. Vergleich und JSON-Export bleiben möglich.';log('storage_open_error',{message:String(error),stack:error.stack});}
  await requestPersistence();
  worker=new Worker('./worker.js',{type:'module'});
  worker.onerror=e=>{const error=Error(e.message||'Worker konnte nicht geladen werden');for(const p of waiting.values())p.reject(error);waiting.clear();};
  worker.onmessage=e=>{const m=e.data;if(m.type==='import_progress'){library.progress(m.snapshot);return;}if(m.type==='progress'){$('status').textContent=m.text;return;}log('worker',{type:m.type,duration_ms:m.duration_ms,slow:m.duration_ms>100,stack:m.stack});const p=waiting.get(m.request_id);if(!p)return;waiting.delete(m.request_id);m.type==='error'?p.reject(Object.assign(Error(m.message),{stack:m.stack})):p.resolve(m.value);};
  state=await rpc({op:'init',files});$('status').textContent='';render();storageStatus();
 }catch(e){if(generation===startupGeneration)failure(e);}
}
function choiceText(button,value){const [primary,...secondary]=String(value).split('\n');button.textContent=primary;if(secondary.length){button.append(document.createTextNode('\n'));text('small',secondary.join('\n'),button,'choice-secondary');}}
function choose(parent,label,rows,value,callback){rows.sort((a,b)=>a.label.localeCompare(b.label,'de'));const b=text('button','',parent);choiceText(b,label+': '+(rows.find(r=>r.id===value)?.label??'nicht angegeben'));b.type='button';b.addEventListener('click',()=>{log('selector_open',{label});$('selector-title').textContent=label;selection=[{id:null,label:'nicht angegeben'},...rows];$('search').value='';const update=()=>{const started=performance.now();const q=$('search').value.toLocaleLowerCase('de');$('options').replaceChildren();for(const row of selection.filter(r=>r.label.toLocaleLowerCase('de').includes(q))){const option=text('button','',$('options'));choiceText(option,row.label);option.addEventListener('click',()=>{$('selector').close();log('selection',{label,id:row.id});callback(row.id);});}requestAnimationFrame(()=>log('selector_ready',{label,duration_ms:performance.now()-started,slow:performance.now()-started>100}));};$('search').oninput=update;$('options').replaceChildren();$('selector').showModal();const opened=performance.now();requestAnimationFrame(()=>{log('selector_first_frame',{label,duration_ms:performance.now()-opened});requestAnimationFrame(update);});});}
function number(parent,label,group,field,value,property=false){const wrap=text('label',label,parent);const input=document.createElement('input');input.type='text';input.inputMode='decimal';input.autocomplete='off';input.value=(value??'').replaceAll('.',',');input.dataset.group=group;input.dataset.field=field;wrap.append(input);const hint=text('small','',wrap);input.addEventListener('input',async()=>{log('input',{group,field,raw:input.value});if(group==='level'&&field==='ark_level'){try{state=await rpc({op:'property',field,value:input.value});const p=$('ark-values');if(p)p.textContent=state.ark_values;hint.textContent=state.hints?.level?.ark_level??'';}catch(error){hint.textContent=error.message||'Bitte die Eingabe prüfen.';}}});input.addEventListener('change',async()=>{try{state=await rpc(property?{op:'property',field,value:input.value}:{op:'value',group,field,value:input.value});log('input_committed',{group,field,raw:input.value,normalized:state.normalized?.[group]?.[field]??null});hint.textContent=state.hints?.[group]?.[field]??'';if(group==='level'){const p=$('ark-values');if(p)p.textContent=state.ark_values;}const normalized=state.normalized?.[group]?.[field];if(normalized!==null&&normalized!==undefined)input.value=normalized.replaceAll('.',',');}catch(e){hint.textContent=e.message||'Bitte die Eingabe prüfen.';log('error',{message:String(e),stack:e.stack});}});}
function renderGuide(parent,model){
 if(!model)return;
 const card=text('section','',parent,'card guide-card');card.id='guide-card';text('h3',model.title,card);
 if(model.empty){text('p',model.empty,card,'guide-note');return;}
 text('p',model.source,card,'guide-note');
 const canvas=document.createElement('canvas'),measure=canvas.getContext('2d');
 measure.font='bold '+getComputedStyle(card).fontSize+' '+getComputedStyle(card).fontFamily;
 const words=value=>Math.max(0,...String(value).split(/\s+|(?<=-)/).filter(Boolean).map(word=>measure.measureText(word).width));
 const first=Math.max(words('Wert'),...model.rows.map(row=>words(row.label)))+12;
 const value=Math.max(0,...model.columns.map((col,i)=>Math.max(words(col.label),...model.rows.map(row=>words(row.cells[i].value)))))+12;
 const available=card.clientWidth-parseFloat(getComputedStyle(card).paddingLeft)-parseFloat(getComputedStyle(card).paddingRight);
 const narrow=first+model.columns.length*value>available;
 const columnWidths=narrow?null:[first,...model.columns.map(()=>Math.max(value,(available-first)/model.columns.length))];
 const groups=narrow&&model.columns.length>1?model.columns.map((_,i)=>[i]):[model.columns.map((_,i)=>i)];
 for(const indices of groups){
  if(groups.length>1)text('h4',model.columns[indices[0]].profile_name,card,'guide-profile');
  const table=document.createElement('table');table.className='guide-table';table.setAttribute('aria-label',model.title+(groups.length>1?' – '+model.columns[indices[0]].profile_name:''));
  if(columnWidths){const cols=document.createElement('colgroup');for(const width of columnWidths){const col=document.createElement('col');col.setAttribute('width',String(Math.floor(width)));cols.append(col);}table.append(cols);}
  const head=table.createTHead().insertRow();const stat=document.createElement('th');stat.scope='col';stat.textContent='Wert';head.append(stat);
  for(const i of indices){const h=document.createElement('th');h.scope='col';h.textContent=groups.length>1?'Ziel':model.columns[i].label;h.className='guide-profile';head.append(h);}
  const body=table.createTBody();
  for(const row of model.rows){const tr=body.insertRow(),label=document.createElement('th');label.scope='row';label.textContent=row.label;tr.append(label);
   for(const i of indices){const c=row.cells[i],td=tr.insertCell();text('strong',c.value,td);if(c.note)text('small',c.note,td,'guide-note');if(c.source_note)text('small',c.source_note,td,'guide-note');}
  }
  card.append(table);
 }
 for(const note of model.notes)text('p',note,card,'guide-note');
 text('p',model.footnote,card,'guide-note');
}

function render(){const started=performance.now(),main=$('content');storageStatus();$('library').disabled=false;main.replaceChildren();const t=state.texts;text('h2',t.STEPS[state.step],main);$('back').disabled=state.step===0;$('next').disabled=false;$('next').textContent=state.step===3?t.UI.recalculate:t.NEXT;
if(state.step===0){choose(main,t.UI.character,state.characters.map(r=>({id:r.CharacterID,label:r.CharacterName})),state.character_id,id=>act({op:'choose',field:'character',value:id}));choose(main,t.UI.ark,state.arks.map(r=>({id:r.ArkID,label:state.ark_labels[r.ArkID]})),state.ark_id,id=>act({op:'choose',field:'ark',value:id}));number(main,t.UI.ark_level,'level','ark_level',state.ark_level,true);const arkValues=text('p',state.ark_values,main);arkValues.id='ark-values';choose(main,t.UI.profile,state.profiles.map(r=>({id:r.BuildProfileID,label:r.Name??'Profil'})),state.profile_id,id=>act({op:'choose',field:'profile',value:id}));if(state.branches.length)choose(main,t.UI.branch,state.branches.map(r=>({id:r.ComparisonBranchID,label:r.ScalingMechanismName??(t.TYPE_NAMES[r.ProfileType]+' · '+r.ScalingStat)})),state.branch_id,id=>act({op:'choose',field:'branch',value:id}));for(const [field,label,table]of[['ProfileType',t.UI.type,t.TYPE_NAMES],['ScalingStat',t.UI.scale,t.SCALE_NAMES],['CritEligible',t.UI.crit,t.BOOL_NAMES],['BreakEligible',t.UI.break,t.BOOL_NAMES],['CycleType',t.UI.cycle,t.CYCLE_NAMES]])choose(main,label,Object.entries(table).filter(([id])=>id!=='null').map(([id,label])=>({id,label})),state.profile[field],value=>act({op:'override',field,value}));}
else if(state.step<3){const parts=state.step===2;if(parts){const imports=text('section','',main);for(const [slot,label]of [['x','Aktuelles Teil – aus Inventar'],['y','Neues Teil – aus Inventar']]){const b=text('button',label,imports);b.onclick=()=>library.selectForSlot(slot);}for(const value of Object.values(state.storage?.references||{}))text('p',value,imports);}text('p',parts?t.SWAP_NOTE:t.CURRENT_NOTE,main);for(const [group,fields]of Object.entries(parts?state.part_groups:state.groups)){const section=text('section','',main);text('h3',t.GROUP_NAMES[group],section);const zero=text('button',t.ZERO,section,'zero');zero.addEventListener('click',()=>act({op:'zero',group,parts}));for(const field of fields){if(parts){const pair=text('div','',section,'pair');number(pair,t.PART_X+' · '+t.FIELD_LABELS[field],'x',field,state.x[field]);number(pair,t.PART_Y+' · '+t.FIELD_LABELS[field],'y',field,state.y[field]);}else number(section,t.FIELD_LABELS[field],'current',field,state.current[field]);}}if(state.needs_white_base)number(main,t.FIELD_LABELS.WhitePanelBase,'white','white_panel_base',state.white_panel_base,true);}
else {const card=text('section','',main,'card');const verdict=state.result?.engine?.Verdict;if(verdict==='WORSE')card.classList.add('worse');if(verdict==='BETTER')card.classList.add('better');const lines=(Array.isArray(state.compact)?state.compact.join('\n'):state.compact).split('\n');text('h3',(verdict==='WORSE'?'↓ ':verdict==='BETTER'?'↑ ':'')+lines.shift(),card,'result-title');for(const line of lines){if(!line)continue;const row=text('p','',card,'result-row'),parts=line.split(': ');if(parts.length===2){text('span',parts[0],row);text('strong',parts[1],row);}else row.textContent=line;}renderGuide(main,state.guide_table);const details=document.createElement('details');text('summary',t.DETAILS_OPEN,details);text('pre',(Array.isArray(state.details)?state.details.join('\n'):state.details),details);main.append(details);log('result',{result:state.result});}log('render',{step:state.step+1,duration_ms:performance.now()-started});}
library=new Library({rpc,newComparisonNotice:notice=>{storageNote=notice;storageStatus();},getState:()=>state,setState:value=>state=value,renderMain:render,log,text,choose,download,persist:requestPersistence,restart:restartAfterCancel,flush:()=>rpcTail.catch(()=>{})});
$('library').onclick=()=>library.open();
$('retry').onclick=start;$('next').onclick=()=>act({op:state.step===3?'calculate':'next'});$('back').onclick=()=>act({op:'back'});$('close-selector').onclick=()=>$('selector').close();$('debug').onclick=()=>$('debug-dialog').showModal();$('close-debug').onclick=()=>$('debug-dialog').close();
const report=()=>JSON.stringify({app_version:metadata?.app_version,commit:metadata?.commit,browser:navigator.userAgent,events,slowest:events.filter(e=>e.duration_ms).sort((a,b)=>b.duration_ms-a.duration_ms).slice(0,10)},null,2);
$('export-debug').onclick=()=>{try{const url=URL.createObjectURL(new Blob([report()],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='NTE_Web_Debug.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}catch(e){$('debug-note').textContent='Download nicht möglich. Bitte Bericht kopieren.';log('error',{message:String(e),stack:e.stack});}};
$('copy-debug').onclick=async()=>{try{await navigator.clipboard.writeText(report());$('debug-note').textContent='Bericht kopiert.';}catch(e){$('debug-note').textContent=report();}};
window.__nte_debug_report=report;window.__nte_rpc=rpc;window.__nte_state=()=>state;window.__nte_idle=()=>rpcTail.catch(()=>{});start();
