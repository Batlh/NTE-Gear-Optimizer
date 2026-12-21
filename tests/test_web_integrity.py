import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def test_real_worker_fetch_guard_rejects_corruption_foreign_origin_and_missing_core():
    source = (ROOT / 'web/worker.js').read_text(encoding='utf-8')
    guard = source[
        source.index('const BUNDLE_COMMIT') : source.index('let python,metadata')
    ]
    expected = hashlib.sha256(b'pure core bytes').hexdigest()
    guard = guard.replace("'__NTE_CORE_HASHES__'", json.dumps({'python.zip': expected}))
    guard = guard.replace('import.meta.url', json.dumps('https://nte.local/worker.js'))
    script = """
const vm=require('node:vm'),crypto=require('node:crypto');
(async()=>{
 const results=[];
 for(const mode of ['valid','corrupt','foreign','missing']){
  let calls=0;
  const self={location:{origin:'https://nte.local'},fetch:async()=>{
   calls++;
   const response=new Response(mode==='corrupt'?'bad bytes':'pure core bytes',{status:mode==='missing'?404:200});
   Object.defineProperty(response,'url',{value:mode==='foreign'?'https://other.invalid/python.zip':'https://nte.local/python.zip'});
   return response;
  }};
  const context={self,URL,Request,Response,crypto:crypto.webcrypto,Uint8Array};
  vm.createContext(context);vm.runInContext(GUARD,context);
  try{const response=await self.fetch('./python.zip');results.push({mode,result:'ok',text:await response.text(),calls});}
  catch(error){results.push({mode,result:'rejected',message:error.message,calls});}
 }
 console.log(JSON.stringify(results));
})().catch(error=>{console.error(error);process.exit(1)});
""".replace('GUARD', json.dumps(guard))
    results = json.loads(
        subprocess.check_output(['node', '-e', script], text=True, encoding='utf-8')
    )
    assert results[0] == {
        'mode': 'valid',
        'result': 'ok',
        'text': 'pure core bytes',
        'calls': 1,
    }
    assert all(row['result'] == 'rejected' and row['calls'] == 1 for row in results[1:])
