import {loadPyodide} from './runtime/pyodide.mjs';
let python,metadata;
let queue = Promise.resolve();
async function initialize() {
  postMessage({type:'progress', text:'Lade Rechenkern …'});
  metadata=await(await fetch('./build.json')).json();
  python = await loadPyodide({indexURL:new URL('./runtime/',self.location).href});
  const response = await fetch('./python.zip');
  if (!response.ok) throw Error('Rechenkern konnte nicht geladen werden');
  python.unpackArchive(await response.arrayBuffer(),'zip',{extractDir:'/work'});
  await python.runPythonAsync("import sys; sys.path[:0]=['/work/src','/work/tests','/work/web']; from adapter import dispatch");
  return JSON.parse(python.runPython("dispatch('{\"op\":\"state\"}')"));
}
async function handle(message) {
  const started=performance.now();
  try {
    let value;
    if(message.op==='init') value=await initialize();
    else if(message.op==='parity') {
      if(!metadata?.ci_probes) throw Error('CI probes disabled');
      const response=await fetch('./qa.zip');
      if(!response.ok) throw Error('CI fixtures unavailable');
      python.unpackArchive(await response.arrayBuffer(),'zip',{extractDir:'/work'});
      value=python.runPython("import importlib; importlib.invalidate_caches(); from parity_suite import run; import json; json.dumps(run(), ensure_ascii=False, sort_keys=True)");
    }
    else {
      if(!python) throw Error('Rechenkern noch nicht geladen');
      python.globals.set('transport_message', JSON.stringify(message));
      try { value=JSON.parse(python.runPython('dispatch(transport_message)')); }
      finally { python.globals.delete('transport_message'); }
    }
    postMessage({id:message.id,type:'result',value,duration_ms:performance.now()-started});
  } catch(error) {
    postMessage({id:message.id,type:'error',message:String(error),stack:error.stack,duration_ms:performance.now()-started});
  }
}
self.onmessage=event=>{queue=queue.then(()=>handle(event.data));};
