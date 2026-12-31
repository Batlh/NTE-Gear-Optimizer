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


def test_real_dialog_handler_keeps_both_tab_directions_on_the_inner_list():
    script = r"""
import {pathToFileURL} from 'node:url';
class Element {
 constructor(){this.handlers={};this.tabIndex=-1;this.dataset={};}
 addEventListener(name,fn){this.handlers[name]=fn;}
 focus(){document.activeElement=this;}
}
const dialog=new Element(),body=new Element(),title=new Element(),close=new Element(),cancel=new Element();
const region=new Element(),list=new Element(),back=new Element();list.tabIndex=0;list.dataset.activeId='3';back.textContent='Zurück';
let detail=false;
region.querySelector=()=>list;region.virtualFocus=id=>{list.dataset.activeId=id;list.focus();};
body.querySelector=()=>detail?null:region;body.querySelectorAll=()=>detail?[back]:[];
title.textContent='Importergebnis';
const nodes={'library-dialog':dialog,'library-body':body,'library-title':title,'close-library':close,'cancel-import':cancel};
globalThis.document={activeElement:null,getElementById:id=>nodes[id],addEventListener(){}};
globalThis.window={addEventListener(){}};
const {Library}=await import(pathToFileURL(process.cwd()+'/web/library.js').href);new Library({});
const observed=[];
const key=shift=>{dialog.handlers.keydown({key:'Tab',shiftKey:shift,preventDefault(){}});
 observed.push({target:document.activeElement===list?'list':document.activeElement===close?'close':document.activeElement===back?'back':'wrong',id:document.activeElement.dataset.activeId||null});};
list.focus();key(false);key(true);key(true);key(false);
detail=true;back.focus();key(false);key(true);
console.log(JSON.stringify(observed));
"""
    observed = json.loads(
        subprocess.check_output(
            ['node', '--input-type=module', '-e', script],
            cwd=Path(__file__).parents[1],
            text=True,
            encoding='utf-8',
        )
    )
    assert observed == [
        {'target': 'close', 'id': None},
        {'target': 'list', 'id': '3'},
        {'target': 'close', 'id': None},
        {'target': 'list', 'id': '3'},
        {'target': 'close', 'id': None},
        {'target': 'back', 'id': None},
    ]
