"""The existing import region remains the scroller; its list owns row focus."""

import json
from pathlib import Path
import subprocess


def test_roving_focus_does_not_replace_the_existing_named_region():
    script = r"""
import {pathToFileURL} from 'node:url';
globalThis.document={activeElement:null,createElement:()=>new Element()};
class Element {
 constructor(){this.attrs={};this.dataset={};this.children=[];this.scrollTop=0;this.clientHeight=256;}
 append(node){this.children.push(node);}
 setAttribute(k,v){this.attrs[k]=String(v);}
 removeAttribute(k){delete this.attrs[k];}
 contains(node){return this===node||this.children.some(c=>c.contains(node));}
 querySelectorAll(){return [];}
 focus(){document.activeElement=this;}
}
const {virtualKeyboard}=await import(pathToFileURL(process.cwd()+'/web/virtual_keyboard.js').href);
const region=new Element(),list=new Element();region.append(list);
region.setAttribute('role','region');region.setAttribute('aria-label','Importergebnisse');
list.setAttribute('aria-label','Importergebnisse');
const rows=Array.from({length:22},(_,i)=>({id:String(i),label:'Synthetic '+i}));
const activated=[];
const keyboard=virtualKeyboard(region,rows,{height:128,paint:()=>{},activate:r=>activated.push(r.id),focusTarget:list});
region.virtualFocus('0');
const target=()=>document.activeElement===list;
const initial=target();
if(list.onkeydown)for(let i=0;i<3;i++)list.onkeydown({key:'ArrowDown',preventDefault(){}});
keyboard.beforePaint();keyboard.afterPaint();
if(list.onkeydown)list.onkeydown({key:'Enter',preventDefault(){}});
console.log(JSON.stringify({region:region.attrs,list:list.attrs,initial,focused:target(),active:list.dataset.activeId,scroll:region.scrollTop,activated}));
"""
    result = json.loads(
        subprocess.check_output(
            ['node', '--input-type=module', '-e', script],
            cwd=Path(__file__).parents[1],
            text=True,
            encoding='utf-8',
        )
    )
    assert result['region'] == {'role': 'region', 'aria-label': 'Importergebnisse'}
    assert result['list']['role'] == 'listbox'
    assert result['initial'] and result['focused']
    assert result['active'] == '3' and result['activated'] == ['3']
    assert result['scroll'] == 256
