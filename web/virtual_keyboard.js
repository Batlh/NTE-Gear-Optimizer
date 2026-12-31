// One tab stop, logical row focus independent of the recycled DOM pool.
let serial=0;
export function virtualKeyboard(container,rows,{height,bounds,paint,activate,focusTarget=container}){
 let index=0,hadFocus=false;
 const proxy=document.createElement('span');proxy.id='nte-virtual-focus-'+(++serial);proxy.className='virtual-focus-proxy';proxy.setAttribute('role','option');
 focusTarget.append(proxy);focusTarget.tabIndex=rows.length?0:-1;focusTarget.setAttribute('role','listbox');
 function describe(){const row=rows[index];focusTarget.dataset.activeId=row?.id||'';proxy.hidden=!row;if(!row){focusTarget.removeAttribute('aria-activedescendant');return;}proxy.textContent=row.label;proxy.setAttribute('aria-posinset',String(index+1));proxy.setAttribute('aria-setsize',String(rows.length));proxy.setAttribute('aria-selected','true');focusTarget.setAttribute('aria-activedescendant',proxy.id);
  for(const button of container.querySelectorAll('button[data-id]')){button.tabIndex=-1;button.setAttribute('role','option');const active=button.dataset.id===row?.id;button.setAttribute('aria-selected',String(active));button.classList.toggle('keyboard-active',active);}
 }
 function reveal(){const [top,bottom]=bounds?bounds(index):[index*height,(index+1)*height];if(top<container.scrollTop)container.scrollTop=top;else if(bottom>container.scrollTop+container.clientHeight)container.scrollTop=bottom-container.clientHeight;paint();if(bounds){const [a,b]=bounds(index);if(a<container.scrollTop)container.scrollTop=a;else if(b>container.scrollTop+container.clientHeight)container.scrollTop=b-container.clientHeight;paint();}describe();}
 focusTarget.onkeydown=e=>{if(!rows.length)return;const moves={ArrowDown:1,ArrowUp:-1,PageDown:Math.max(1,Math.floor(container.clientHeight/height)),PageUp:-Math.max(1,Math.floor(container.clientHeight/height))};
  if(e.key in moves||e.key==='Home'||e.key==='End'){e.preventDefault();index=e.key==='Home'?0:e.key==='End'?rows.length-1:Math.max(0,Math.min(rows.length-1,index+moves[e.key]));reveal();}
  else if((e.key==='Enter'||e.key===' ')&&rows[index]){e.preventDefault();activate(rows[index]);}
 };
 focusTarget.onfocusin=e=>{if(e.target!==focusTarget&&e.target.dataset?.id){const found=rows.findIndex(r=>r.id===e.target.dataset.id);if(found>=0)index=found;focusTarget.focus({preventScroll:true});}describe();};
 container.virtualFocus=(id,{reveal:show=true}={})=>{const found=rows.findIndex(r=>r.id===id);if(found>=0){index=found;if(show)reveal();else describe();}focusTarget.focus({preventScroll:true});};
 describe();
 return {beforePaint(){hadFocus=container.contains(document.activeElement);},afterPaint(){describe();if(hadFocus)focusTarget.focus({preventScroll:true});}};
}
