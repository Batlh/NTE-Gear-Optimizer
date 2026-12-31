"""Pure renderer regression for the focus-detachment path observed in hosted CI."""

import json
from pathlib import Path
import subprocess


def test_unchanged_paint_and_height_change_preserve_focused_logical_row():
    script = r"""
import {pathToFileURL} from 'node:url';
let measuredHeight=128,detachedFocused=0;
class Element {
 constructor(tag){this.tagName=tag.toUpperCase();this.children=[];this.attrs={};this.dataset={};
 this.scrollTop=0;this.clientHeight=256;this.clientWidth=320;this.isConnected=true;
 this.classList={contains:()=>false,toggle:()=>{}};}
 append(...nodes){for(const node of nodes){node.parent=this;this.children.push(node);}}
 contains(node){return node===this||this.children.some(c=>c.contains(node));}
 replaceChildren(...nodes){
  if(this.tagName==='TBODY'&&this.contains(document.activeElement)){
   // Observed browser behavior when a focused recycled row is detached.
   let container=this;while(container.parent)container=container.parent;
   container.scrollTop=0;document.activeElement=null;detachedFocused++;
  }
  this.children=[];this.append(...nodes);
 }
 setAttribute(k,v){this.attrs[k]=String(v);}
 removeAttribute(k){delete this.attrs[k];}
 querySelectorAll(){const out=[];const walk=e=>{if(e.tagName==='BUTTON'&&e.dataset.id)out.push(e);for(const c of e.children)walk(c);};walk(this);return out;}
 getBoundingClientRect(){return {height:measuredHeight};}
 focus(){document.activeElement=this;}
}
globalThis.document={createElement:t=>new Element(t),activeElement:null};
globalThis.ResizeObserver=class{observe(){}disconnect(){}};
const pending=[];globalThis.requestAnimationFrame=fn=>pending.push(fn);
const {variableRows}=await import(pathToFileURL(process.cwd()+'/web/variable_rows.js').href);
const container=new Element('div');
const rows=Array.from({length:700},(_,i)=>({id:'synthetic-'+i,label:'Synthetic '+i}));
const renderer=variableRows(container,rows,{activate:()=>{},render:(button,row)=>{button.textContent=row.label;}});
container.virtualRestoreAnchor({id:'synthetic-100',offset:2});
const button=container.querySelectorAll().find(b=>b.dataset.id==='synthetic-100');button.focus();
const before=container.virtualAnchor();renderer.paint();const after=container.virtualAnchor();
measuredHeight=192;renderer.paint();const resized=container.virtualAnchor();
console.log(JSON.stringify({before,after,resized,detachedFocused,focusOnContainer:document.activeElement===container}));
"""
    result = json.loads(
        subprocess.check_output(
            ['node', '--input-type=module', '-e', script],
            cwd=Path(__file__).parents[1],
            text=True,
            encoding='utf-8',
        )
    )
    assert result['before'] == {'id': 'synthetic-100', 'offset': 2}
    assert result['after'] == result['resized'] == result['before']
    assert result['detachedFocused'] == 0
    assert result['focusOnContainer']
