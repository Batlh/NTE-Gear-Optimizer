// Content-sized recycled rows. Measurements are presentation only, never item data.
import {virtualKeyboard} from './virtual_keyboard.js';
export function variableRows(container,rows,{render,activate,rowClass='inventory-row',keyboardEnabled=true,keyboardRegion=false}){
 container.__nteVirtualDispose?.();
 container.replaceChildren();
 const focusTarget=keyboardEnabled&&keyboardRegion?document.createElement('div'):container;
 if(focusTarget!==container){focusTarget.className='virtual-list-focus';focusTarget.setAttribute('aria-label',container.getAttribute('aria-label')||'');container.append(focusTarget);}
 const table=document.createElement('table'),body=document.createElement('tbody');table.className='virtual-table';table.append(body);focusTarget.append(table);
 const gap=()=>{const tr=document.createElement('tr'),td=document.createElement('td');td.className='virtual-gap';tr.append(td);return {tr,td};};
 const top=gap(),bottom=gap(),pool=[],heights=rows.map(()=>128);let prefix=[],scheduled=false,painting=false,disposed=false,width=container.clientWidth,lastAnchor=null;
 function offsets(){prefix=[0];for(const h of heights)prefix.push(prefix.at(-1)+h);}
 function bounds(i){return [prefix[i],prefix[i+1]];}
 function at(y){let lo=0,hi=rows.length;while(lo<hi){const mid=(lo+hi)>>1;if(prefix[mid+1]<=y)lo=mid+1;else hi=mid;}return Math.min(lo,Math.max(0,rows.length-1));}
 offsets();
 function anchor(){const edge=container.getBoundingClientRect(),top=edge.top+(container.clientTop||0);
  if(Number.isFinite(top))for(const entry of pool){if(!body.contains(entry.tr))continue;const rect=entry.tr.getBoundingClientRect();if(rect.bottom>top+.01&&rect.top<top+container.clientHeight)return {id:entry.button.dataset.id,offset:top-rect.top};}
  const index=at(container.scrollTop);return {id:rows[index]?.id,offset:container.scrollTop-prefix[index]};}
 function align(value){const entry=pool.find(p=>p.button.dataset.id===value?.id&&body.contains(p.tr));if(!entry)return;const top=container.getBoundingClientRect().top+(container.clientTop||0),actual=entry.tr.getBoundingClientRect().top;
  if(Number.isFinite(top)&&Number.isFinite(actual))container.scrollTop+=value.offset-(top-actual);}
 function restoreAnchor(value){const index=rows.findIndex(row=>row.id===value?.id);if(index>=0){container.scrollTop=prefix[index]+value.offset;paint();align(value);}}
 container.virtualAnchor=anchor;container.virtualRestoreAnchor=restoreAnchor;
 const keyboard=keyboardEnabled?virtualKeyboard(container,rows,{height:128,bounds,paint:()=>paint(),activate,focusTarget}):null;
 function schedule(){if(scheduled||disposed)return;scheduled=true;requestAnimationFrame(()=>{scheduled=false;paint();});}
 function paint(){if(painting||disposed)return;const resized=width!==container.clientWidth,saved=resized&&lastAnchor?lastAnchor:anchor(),savedIndex=Math.max(0,rows.findIndex(row=>row.id===saved.id)),savedOffset=saved.offset;
  if(resized){width=container.clientWidth;heights.fill(128);offsets();container.scrollTop=prefix[savedIndex]+savedOffset;}painting=true;keyboard?.beforePaint();
  try{for(let pass=0;pass<4;pass++){
   const anchor=savedIndex,anchorOffset=savedOffset;
   const first=Math.max(0,anchor-2),last=Math.min(rows.length,at(container.scrollTop+container.clientHeight)+4),size=last-first;
   while(pool.length<size){const tr=document.createElement('tr'),td=document.createElement('td'),button=document.createElement('button');tr.className=rowClass;td.append(button);tr.append(td);pool.push({tr,button});}
   for(let i=0;i<size;i++){const entry=pool[i],row=rows[first+i];if(entry.button.dataset.id!==row.id){entry.button.dataset.id=row.id;render(entry.button,row);}}
   top.td.setAttribute('height',String(Math.round(prefix[first])));bottom.td.setAttribute('height',String(Math.round(prefix.at(-1)-prefix[last])));
   const desired=[top.tr,...pool.slice(0,size).map(p=>p.tr),bottom.tr];
   if(body.children.length!==desired.length||desired.some((node,i)=>body.children[i]!==node))body.replaceChildren(...desired);
   let changed=false;for(let i=0;i<size;i++){const measured=pool[i].tr.getBoundingClientRect().height;if(measured>0&&measured!==heights[first+i]){heights[first+i]=measured;changed=true;}}
   if(changed)offsets();container.scrollTop=prefix[anchor]+anchorOffset;if(!changed)break;if(pass===3)schedule();
  }}finally{keyboard?.afterPaint();container.scrollTop=prefix[savedIndex]+savedOffset;align(saved);lastAnchor=anchor();painting=false;}
 }
 container.onscroll=schedule;paint();
 const observer=new ResizeObserver(()=>{if(!container.isConnected){observer.disconnect();return;}schedule();});observer.observe(container);
 container.__nteVirtualDispose=()=>{disposed=true;observer.disconnect();};
 return {paint,bounds,anchor,restoreAnchor};
}
