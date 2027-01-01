import {loadPyodide} from './runtime/pyodide.mjs';
const BUNDLE_COMMIT='__NTE_BUILD_COMMIT__';
const CORE_HASHES='__NTE_CORE_HASHES__';
const networkFetch=self.fetch.bind(self);
self.fetch=async(input,options)=>{
 const url=new URL(input instanceof Request?input.url:input,import.meta.url),name=url.pathname.slice(new URL('./',import.meta.url).pathname.length);
 const response=await networkFetch(input,options),expected=CORE_HASHES[name];
 if(expected){
  if(!response.ok||url.origin!==self.location.origin||(response.url&&new URL(response.url).origin!==self.location.origin))throw Error('Rechenkern-Datei fehlt oder stammt aus einer anderen Herkunft: '+name);
  const actual=[...new Uint8Array(await crypto.subtle.digest('SHA-256',await response.clone().arrayBuffer()))].map(value=>value.toString(16).padStart(2,'0')).join('');
  if(actual!==expected)throw Error('Rechenkern-Datei passt nicht zur Version: '+name);
 }
 return response;
};
let python,metadata,qaLoaded=false;
let queue=Promise.resolve();
async function initialize(message){
 postMessage({type:'progress',text:'Lade Rechenkern …'});
 metadata=await(await fetch('./build.json')).json();if(metadata.commit!==BUNDLE_COMMIT)throw Error('Rechenkern-Version stimmt nicht überein');
 await fetch('./runtime/pyodide.mjs',{cache:'force-cache'});await fetch('./runtime/pyodide.asm.mjs',{cache:'force-cache'});
 python=await loadPyodide({indexURL:new URL('./runtime/',self.location).href});
 const response=await fetch('./python.zip');if(!response.ok)throw Error('Rechenkern konnte nicht geladen werden. Bitte Verbindung prüfen und erneut versuchen.');
 python.unpackArchive(await response.arrayBuffer(),'zip',{extractDir:'/work'});
 python.globals.set('web_version',metadata.app_version);
 python.globals.set('web_files',JSON.stringify(message.files||{}));
 python.globals.set('emit_progress',raw=>postMessage({type:'import_progress',snapshot:JSON.parse(raw)}));
 await python.runPythonAsync(`
import sys, json, traceback
sys.path[:0]=['/work/src','/work/web']
import adapter
from storage_adapter import WebStorage
from pathlib import Path
storage=WebStorage(adapter.vm,Path('/nte_private'),web_version,emit=lambda value:emit_progress(json.dumps(value)))
try:
    storage.hydrate(json.loads(web_files))
except (ValueError,OSError) as error:
    storage.storage_notices.append('Lokale Daten nicht vollständig geladen: '+str(error))
    emit_progress(json.dumps({'storage_error':str(error),'stack':traceback.format_exc()}))

def wire(value):
    # Display transport only: never round large inventory integers through a JS float.
    if type(value) is int and value.bit_length()>53:
        from nte_gear_optimizer_app.inventory_canonical import integer_text
        return integer_text(value)
    if isinstance(value,dict):return {key:wire(item) for key,item in value.items()}
    if isinstance(value,(list,tuple)):return [wire(item) for item in value]
    return value

def web_dispatch(raw):
    message=json.loads(raw);op=message['op'];payload=None;changes=None
    if op=='store_ack':
        storage.ack(message['token']);return 'true'
    if op=='store_reject':
        storage.reject_comparison(message['token'])
        result=adapter.state();result['storage']=storage.status();result['payload']=None
        return json.dumps(wire(result),ensure_ascii=False,default=str)
    if op=='store_confirm_recover':
        storage.hydrate(message['files']);return 'true'
    if op.startswith('store_'):
        payload=storage.operation(message)
        readonly={'store_new_check','store_new_notice','store_recovery_export','store_new_local','store_export','store_inventory_index','store_draft','store_draft_field','store_delete_preview','store_take_preview','store_console_state','store_console_select','store_console_filter','store_console_leave','store_console_export'}
        if op not in readonly:changes=storage.stage(scope='comparisons' if op.startswith('store_console_') else 'all')
        if op in ('store_named','store_new_comparison') and changes is None:storage.comparison_attempt=None
    else:
        adapter.dispatch(raw)
        if op not in ('state','init'):
            try:
                storage.autosave(edited=op in ('choose','override','value','property','zero'))
                changes=storage.stage(scope='comparisons')
            except (ValueError,OSError) as error:
                storage.storage_notices.append('Nur im Speicher: '+str(error)+'. Bitte als JSON sichern.')
    result=adapter.state();result['storage']=storage.status();result['payload']=payload;result['files']=changes
    return json.dumps(wire(result),ensure_ascii=False,default=str)
`);
 return JSON.parse(python.runPython("web_dispatch('{\"op\":\"state\"}')"));
}
async function ensureQA(){
 if(!metadata?.ci_probes)throw Error('CI probes disabled');
 if(qaLoaded)return;
 const response=await fetch('./qa.zip');if(!response.ok)throw Error('CI fixtures unavailable');
 python.unpackArchive(await response.arrayBuffer(),'zip',{extractDir:'/work'});
 python.runPython("import sys,importlib; sys.path[:0]=['/work/tests','/work/vendor']; importlib.invalidate_caches()");qaLoaded=true;
}
async function handle(message){
 const started=performance.now();
 try{
  let value;
  if(message.op==='init')value=await initialize(message);
  else if(message.op==='d5c_display_fixture'){
   await ensureQA();
   python.globals.set('d5c_fixture_name',message.fixture);
   try{value=JSON.parse(python.runPython("from d5c_display_fixtures import apply; apply(adapter,d5c_fixture_name); web_dispatch('{\"op\":\"state\"}')"));}
   finally{python.globals.delete('d5c_fixture_name');}
  }else if(message.op==='console_transfer_parity'){
   await ensureQA();
   value=python.runPython("from console_transfer_worker_parity import run as transfer_run; import json; json.dumps(transfer_run(),sort_keys=True)");
  }else if(message.op==='console_tap_parity'){
   await ensureQA();
   value=python.runPython("from console_worker_parity import run; import json; json.dumps(run(),sort_keys=True)");
  }else if(message.op==='parity'){
   await ensureQA();
   value=python.runPython("import sys,importlib; sys.path[:0]=['/work/tests','/work/vendor']; importlib.invalidate_caches(); from parity_suite import run; import json; json.dumps(run(),ensure_ascii=False,sort_keys=True)");
  }else if(message.op==='storage_parity'){
   await ensureQA();
   value=python.runPython("import importlib; importlib.invalidate_caches(); from web_storage_parity import run; from nte_gear_optimizer_app.inventory_canonical import canonical; canonical(run()).decode('utf-8')");
  }else{
   if(!python)throw Error('Rechenkern noch nicht geladen');
   python.globals.set('transport_message',JSON.stringify(message));
   try{value=JSON.parse(python.runPython('web_dispatch(transport_message)'));}finally{python.globals.delete('transport_message');}
  }
  postMessage({request_id:message.request_id,type:'result',value,duration_ms:performance.now()-started});
 }catch(error){let shown='Der Vorgang konnte nicht abgeschlossen werden. Einzelheiten stehen im Debug-Bericht.';
  if(python)try{python.globals.set('nte_display_error',String(error));shown=python.runPython('from nte_gear_optimizer_app.presentation_messages import human_message\nhuman_message(nte_display_error)');}catch{}finally{try{python.globals.delete('nte_display_error');}catch{}}
  postMessage({request_id:message.request_id,type:'error',message:shown,stack:error.stack,duration_ms:performance.now()-started});}
}
self.onmessage=event=>{queue=queue.then(()=>handle(event.data));};
