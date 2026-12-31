"""Fractional table geometry: restore the physical row, not only its index."""

import json
from pathlib import Path
import subprocess


def test_table_inset_and_fractional_height_do_not_accumulate_anchor_error():
    script = r"""
import {pathToFileURL} from 'node:url';
let height=128.25;
class Element {
 constructor(tag){this.tagName=tag.toUpperCase();this.children=[];this.attrs={};this.dataset={};
 this.scrollTop=0;this.clientTop=1;this.clientHeight=256;this.clientWidth=320;this.isConnected=true;
 this.classList={contains:()=>false,toggle:()=>{}};}
 append(...nodes){for(const node of nodes){node.parent=this;this.children.push(node);}}
 contains(node){return node===this||this.children.some(c=>c.contains(node));}
 replaceChildren(...nodes){this.children=[];this.append(...nodes);}
 setAttribute(k,v){this.attrs[k]=String(v);}
 removeAttribute(k){delete this.attrs[k];}
 querySelectorAll(){const out=[];const walk=e=>{if(e.tagName==='BUTTON'&&e.dataset.id)out.push(e);for(const c of e.children)walk(c);};walk(this);return out;}
 getBoundingClientRect(){
  if(this.tagName==='DIV')return {top:400,bottom:656,height:256};
  if(this.tagName==='TR'){
   let container=this;while(container.parent)container=container.parent;
   const rowHeight=r=>r.children[0]?.attrs.height!==undefined?Number(r.children[0].attrs.height):height;
   const siblings=this.parent.children,index=siblings.indexOf(this);
   const y=405+siblings.slice(0,index).reduce((sum,r)=>sum+rowHeight(r),0)-container.scrollTop;
   return {top:y,bottom:y+rowHeight(this),height:rowHeight(this)};
  }
  return {top:0,bottom:height,height};
 }
 focus(){document.activeElement=this;}
}
globalThis.document={createElement:t=>new Element(t),activeElement:null};
globalThis.ResizeObserver=class{observe(){}disconnect(){}};
const pending=[];globalThis.requestAnimationFrame=fn=>pending.push(fn);
const {variableRows}=await import(pathToFileURL(process.cwd()+'/web/variable_rows.js').href);
const rows=Array.from({length:700},(_,i)=>({id:'synthetic-'+i}));
const container=new Element('div');
const renderer=variableRows(container,rows,{keyboardEnabled:false,activate:()=>{},render:()=>{}});
const expected={id:'synthetic-100',offset:2},observed=[];
for(let i=0;i<5;i++){
 container.virtualRestoreAnchor(expected);observed.push(container.virtualAnchor());
 renderer.paint();observed.push(container.virtualAnchor());
}
// Reflow happens before ResizeObserver/paint. Its new physical geometry must
// not replace the anchor from the last rendered width.
height=192.25;container.clientWidth=412;renderer.paint();observed.push(container.virtualAnchor());
height=128.25;container.clientWidth=320;renderer.paint();observed.push(container.virtualAnchor());
console.log(JSON.stringify({expected,observed}));
"""
    result = json.loads(
        subprocess.check_output(
            ['node', '--input-type=module', '-e', script],
            cwd=Path(__file__).parents[1],
            text=True,
            encoding='utf-8',
        )
    )
    assert result['observed'] == [result['expected']] * 12
