"""Run the actual shared virtual row renderer without a browser or local UI."""

import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def test_import_result_region_keeps_its_role_inventory_has_one_keyboard_stop():
    script = r"""
import {pathToFileURL} from 'node:url';
class Element {
 constructor(tag){this.tagName=tag.toUpperCase();this.children=[];this.attrs={};this.dataset={};this.scrollTop=0;this.clientHeight=288;this.tabIndex=0;
 this.classList={contains:()=>false,toggle:()=>{}};}
 append(...nodes){this.children.push(...nodes);}
 replaceChildren(...nodes){this.children=nodes;}
 setAttribute(name,value){this.attrs[name]=String(value);}
 removeAttribute(name){delete this.attrs[name];}
 contains(node){return node===this||this.children.some(c=>c.contains?.(node));}
 querySelectorAll(selector){const all=[];const walk=e=>{if(e.tagName==='BUTTON'&&e.dataset.id)all.push(e);for(const c of e.children)walk(c);};walk(this);return all;}
 getBoundingClientRect(){return {height:128};}
 focus(){document.activeElement=this;}
}
globalThis.ResizeObserver=class {observe(){} disconnect(){}};
globalThis.document={createElement:tag=>new Element(tag),documentElement:{classList:{contains:()=>false}},activeElement:null};
const {Library}=await import(pathToFileURL(process.cwd()+'/web/library.js').href);
const library=Object.create(Library.prototype);
library.text=(tag,value,parent)=>{const e=new Element(tag);e.textContent=value;parent?.append(e);return e;};
const results=[];
for(const id of ['','inventory-list']){
 const container=new Element('div');container.id=id;container.setAttribute('role','region');container.setAttribute('aria-label','Importergebnisse');
 library.virtualRows(container,[{id:'one',label:'Synthetic row',archived:false}],()=>{},false);
 results.push({id,role:container.attrs.role,label:container.attrs['aria-label'],keyboard:typeof container.onkeydown,tab:container.tabIndex,buttons:container.querySelectorAll('button[data-id]').map(b=>b.tabIndex)});
}
console.log(JSON.stringify(results));
"""
    rows = json.loads(
        subprocess.check_output(
            ['node', '--input-type=module', '-e', script],
            cwd=ROOT,
            text=True,
            encoding='utf-8',
        )
    )
    assert rows[0] == {
        'id': '',
        'role': 'region',
        'label': 'Importergebnisse',
        'keyboard': 'undefined',
        'tab': 0,
        'buttons': [0],
    }
    assert rows[1]['role'] == 'listbox'
    assert rows[1]['keyboard'] == 'function' and rows[1]['tab'] == 0
    assert rows[1]['buttons'] == [-1]
