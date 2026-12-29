import {virtualKeyboard} from './virtual_keyboard.js';
// Presentation and pointer transport only. Python layout() authorizes every placement.
export class ConsolePlanner {
 constructor(library){this.l=library;this.data=null;this.drag=null;this.generation=0;this.renderGeneration=0;this.skipClick=false;
  document.addEventListener('pointerdown',e=>{if(this.drag&&e.pointerId!==this.drag.pointer)this.cancel();});
  window.addEventListener('blur',()=>this.cancel());document.addEventListener('visibilitychange',()=>{if(document.hidden)this.cancel();});
  document.addEventListener('keydown',e=>{if(e.key!=='Escape')return;if(this.drag){e.preventDefault();this.cancel();}else if(this.data?.selected&&this.l.body.classList.contains('console-page')){e.preventDefault();this.run('select',{id:null,force:true});}});
  library.dialog.addEventListener('close',()=>{this.cancel();this.data=null;library.call({op:'store_console_leave'}).catch(()=>{});});
 }
 async command(action,extra={}){const started=performance.now();try{const value=await this.l.call({op:'store_console_'+action,...extra});this.l.log('console_operation',{operation:action,duration_ms:performance.now()-started,result:'OK'});return value;}catch(error){this.l.log('console_operation',{operation:action,duration_ms:performance.now()-started,result:'ERROR'});throw error;}}
 async open(){this.cancel();this.data=await this.command('state');this.render();}
 async run(action,extra={}){this.cancel();if(action==='new'||action==='open')this.closeActions=true;if(action==='filter')this.resetList=true;try{this.data=await this.command(action,extra);this.render();}catch(e){this.l.error(e);}}
 node(tag,value,parent,cls){return this.l.text(tag,value,parent,cls);}
 button(label,fn,parent){return this.l.button(label,fn,parent);}
 select(label,values,value,fn,parent){const box=this.node('label',label,parent),select=this.node('select','',box);select.setAttribute('aria-label',label);for(const row of values){const option=this.node('option',row.label,select);option.value=row.id??'';option.selected=option.value===(value??'');}select.onchange=()=>fn(select.value||null);return select;}
 snapshotView(){const body=this.l.body,a=document.activeElement;return{top:body.scrollTop,list:body.querySelector('#console-list')?.scrollTop||0,cell:a?.dataset.cell,id:a?.dataset.activeId||a?.dataset.id,label:a?.getAttribute('aria-label'),text:a?.tagName==='BUTTON'?a.textContent:null,actions:body.querySelector('.console-actions')?.open||false};}
 restoreView(view){const generation=++this.renderGeneration;requestAnimationFrame(()=>{if(generation!==this.renderGeneration||this.drag)return;const body=this.l.body,list=body.querySelector('#console-list');if(list){list.scrollTop=this.resetList?0:view.list;list.dispatchEvent(new Event('scroll'));}this.resetList=false;body.scrollTop=view.top;requestAnimationFrame(()=>{if(generation!==this.renderGeneration||this.drag)return;let target=view.cell?body.querySelector('[data-cell="'+CSS.escape(view.cell)+'"]'):view.id?body.querySelector('[data-id="'+CSS.escape(view.id)+'"]'):null;if(!target&&view.label)target=[...body.querySelectorAll('[aria-label]')].find(e=>e.getAttribute('aria-label')===view.label);if(!target&&view.text)target=[...body.querySelectorAll('button')].find(e=>e.textContent===view.text);if(view.id){const list=body.querySelector('#console-list');if(list?.virtualFocus){list.virtualFocus(view.id);target=list;}}target?.focus({preventScroll:true});body.scrollTop=view.top;});});}
 render(){const l=this.l,d=this.data;if(!d)return;const view=this.snapshotView();l.clear('Konsole');l.body.classList.add('console-page');
  const actions=this.node('details','',l.body,'console-actions');actions.open=(this.closeActions?false:view.actions)||!d.plan;this.closeActions=false;const summary=this.node('summary','Planaktionen',actions);summary.setAttribute('role','button');summary.tabIndex=0;
  const bar=this.node('div','',actions,'console-controls');
  this.button('Neuer Plan',()=>this.run('new'),bar);
  if(d.plans.length)this.select('Plan',d.plans.map(p=>({id:p.id,label:p.name})),d.plan?.id,id=>this.run('open',{id}),bar);
  if(d.plan){this.button('Umbenennen',async()=>{const name=prompt('Planname',d.plan.name);if(name!==null)await this.run('rename',{name});},bar);this.button('Kopieren',()=>this.run('copy'),bar);this.button('Alles leeren',async()=>{if(confirm('Alle Module aus diesem Plan entfernen?'))await this.run('clear',{confirmed:true});},bar);this.button('Plan löschen',async()=>{if(confirm('Plan löschen? Inventar bleibt erhalten.'))await this.run('delete',{confirmed:true});},bar);this.button('Diesen Plan exportieren',()=>this.exports(d.plan.id),bar);}
  this.button('Alle Pläne exportieren',()=>this.exports(),bar);this.button('Pläne importieren',()=>this.imports(),bar);

  if(!d.plan){this.node('p','Lege einen Plan an. Vergleich und Inventar bleiben unabhängig nutzbar.',l.body);return;}
  this.node('p',d.plan.name,l.body,'console-name');const choices=this.node('div','',l.body,'console-choices');this.select('Charakter',[{id:null,label:'Charakter unbekannt'},...d.characters],d.character_choice_id,id=>this.run('character',{id}),choices);
  this.select('Konsolentyp',[{id:null,label:'Typ wählen'},...d.masks],d.plan.mask_id,id=>this.run('mask',{id}),choices);
  const wrap=this.node('div','',l.body,'console-layout'),board=this.node('div','',wrap,'console-grid');board.id='console-grid';board.setAttribute('role','group');board.setAttribute('aria-label','Konsolenraster');this.board=board;
  const allowed=new Set(d.allowed.map(cell=>cell.join(','))),placed=new Map();for(const p of d.placements)for(const cell of p.cells)placed.set(cell.join(','),p);
  for(let r=1;r<=5;r++)for(let c=1;c<=5;c++){const key=r+','+c,p=placed.get(key);const b=this.node('button','',board);b.type='button';b.dataset.row=r;b.dataset.column=c;b.dataset.cell=key;b.setAttribute('aria-label','Zeile '+r+', Spalte '+c+(p?' · Modul':'')+(!allowed.has(key)?' · gesperrt':''));b.tabIndex=r===1&&c===1?0:-1;
   b.className=(!allowed.has(key)?'console-blocked ':'')+(p?'console-piece piece-'+(d.placements.indexOf(p)%10):'');if(d.tap_places[key])b.classList.add('console-valid');if(p?.item_id===d.selected)b.classList.add('console-selected');
   if(p){const glyph=this.node('span',String(d.placements.indexOf(p)+1),b);glyph.setAttribute('aria-hidden','true');}
   b.onpointerdown=e=>this.down(e,p,b);b.onpointermove=e=>this.move(e);b.onpointerup=e=>this.up(e);b.onpointercancel=()=>this.cancel();b.onlostpointercapture=()=>{if(this.drag&&!this.drag.finishing)this.cancel();};b.onkeydown=e=>this.key(e,r,c,p);
  }
  const panel=this.node('div','',wrap,'console-modules'),filters=this.node('div','',panel,'console-filters');this.select('Form',[{id:null,label:'Alle Formen'},...d.shapes],d.shape_filter,shape=>this.run('filter',{shape,type:d.type_filter}),filters);this.select('Typ',[{id:null,label:'Alle Typen'},...['II','III','IV'].map(id=>({id,label:'Typ '+id}))],d.type_filter,type=>this.run('filter',{shape:d.shape_filter,type}),filters);
  const list=this.node('div','',panel,'console-list');list.id='console-list';list.setAttribute('role','region');list.setAttribute('aria-label','Module');this.virtualRows(list,d.rows);
  this.node('p',d.notice||'Modul auswählen, dann ein leuchtendes Feld antippen.',l.body,'console-notice');
  this.node('p',d.summary.occupied+'/20 · Set-Effekte und Konsolenbonus fehlen. Keine Bewertung.',l.body);
  for(const note of d.notices)this.node('p',note,l.body,'hint');
  if(d.plan.character_id&&!d.character_known)this.node('p','Charakter unbekannt',l.body,'hint');
  if(d.summary.layout_issue)this.node('p',d.summary.layout_issue==='ERR_LAYOUT_BLOCKED_CELL'?'Feld gesperrt':'Platzierung passt nicht. Bitte das Raster prüfen.',l.body,'hint');
  for(const note of d.summary.notes)this.node('p',note.status==='Stück entfernt'?'Modul fehlt im Inventar':note.status,l.body,'hint');
  for(const row of d.totals)this.node('p',row.label+': '+(row.at_least?'mindestens ':'')+row.value+' '+row.unit+(row.missing?' · '+row.missing+' Angaben fehlen':''),l.body);
  if(d.selected)this.button('Gewähltes Modul aus Plan entfernen',()=>this.run('remove',{id:d.selected}),l.body);
  this.button('Zur Übersicht',async()=>{await this.command('leave');this.data=null;l.body.classList.remove('console-page');l.menu();},l.body);
  this.restoreView(view);
 }
 virtualRows(container,rows){const table=this.node('table','',container,'virtual-table'),body=this.node('tbody','',table),top=this.node('tr','',body),topCell=this.node('td','',top,'virtual-gap'),bottom=this.node('tr','',body),bottomCell=this.node('td','',bottom,'virtual-gap');const height=parseFloat(getComputedStyle(container).getPropertyValue('--console-row-height'))||96;let first=-1;const pool=[];
  const keyboard=virtualKeyboard(container,rows,{height,paint:()=>{first=-1;paint();},activate:row=>this.run('select',{id:row.id})});
  const paint=()=>{const begin=Math.max(0,Math.floor(container.scrollTop/height)-2),size=Math.max(0,Math.min(rows.length-begin,Math.ceil(container.clientHeight/height)+5));if(first===begin)return;keyboard.beforePaint();first=begin;
   while(pool.length<size){const tr=document.createElement('tr'),td=document.createElement('td'),button=document.createElement('button');tr.className='console-module-row';td.append(button);tr.append(td);pool.push({tr,button});}
   for(let i=0;i<size;i++){const entry=pool[i],row=rows[begin+i];if(entry.button.dataset.id!==row.id){entry.button.dataset.id=row.id;entry.button.replaceChildren();if(row.card){this.l.cardContents(entry.button,row.card);}else{this.shape(entry.button,row.shape_id);this.node('span',row.label,entry.button);}entry.button.onclick=e=>{if(e.pointerType==='mouse'&&performance.now()<(this.suppressListClickUntil||0))return;this.run('select',{id:row.id});};entry.button.onpointerdown=e=>{if(e.pointerType==='mouse')this.down(e,null,entry.button,row.id);};entry.button.onpointermove=e=>this.move(e);entry.button.onpointerup=e=>this.up(e);entry.button.onpointercancel=()=>this.cancel();entry.button.onlostpointercapture=()=>{if(this.drag&&!this.drag.finishing)this.cancel();};}}
   topCell.setAttribute('height',String(begin*height));bottomCell.setAttribute('height',String(Math.max(0,rows.length-begin-size)*height));body.replaceChildren(top,...pool.slice(0,size).map(p=>p.tr),bottom);keyboard.afterPaint();
  };let scheduled=false;container.onscroll=()=>{if(!scheduled){scheduled=true;requestAnimationFrame(()=>{scheduled=false;paint();});}};paint();
 }
 shape(parent,id){const source=this.data.shapes.find(s=>s.id===id);if(!source)return;const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');svg.setAttribute('viewBox','0 0 5 5');svg.setAttribute('class','console-shape');svg.setAttribute('aria-hidden','true');for(const [r,c]of source.cells){const rect=document.createElementNS(ns,'rect');rect.setAttribute('x',c-1);rect.setAttribute('y',r-1);rect.setAttribute('width','.9');rect.setAttribute('height','.9');svg.append(rect);}parent.append(svg);}
 async down(e,placed,target,listID=null){if(e.button!==0&&e.pointerType==='mouse')return;if(this.drag){this.cancel();return;}const id=listID||placed?.item_id||this.data.selected;if(!id)return;
  const generation=++this.generation,rect=this.board.getBoundingClientRect(),unit=rect.width/5;
  let offset=[0,0];if(placed&&placed.item_id===id&&!listID)offset=[(e.clientY-rect.top)/unit-(placed.row-1),(e.clientX-rect.left)/unit-(placed.column-1)];
  if(listID)this.suppressListClickUntil=performance.now()+1000;
  this.drag={pointer:e.pointerId,target,id,list:!!listID,placed:!!placed,previousSelected:this.data.selected,tapData:this.data,start:[e.clientX,e.clientY],last:[e.clientX,e.clientY],offset,ready:false,moved:false};target.setPointerCapture(e.pointerId);
  this.drag.promise=this.command('select',{id,force:true});
  try{const d=await this.drag.promise;if(!this.drag||generation!==this.generation)return;this.data=d;this.drag.ready=true;this.preview(e.clientX,e.clientY);}catch(error){this.cancel();this.l.error(error);}
 }
 move(e){const g=this.drag;if(!g||g.pointer!==e.pointerId)return;g.last=[e.clientX,e.clientY];g.moved ||= Math.hypot(e.clientX-g.start[0],e.clientY-g.start[1])>6;if(g.moved){if(!g.list)e.preventDefault();this.preview(e.clientX,e.clientY);}}
 anchor(x,y){const g=this.drag;if(!g?.ready)return null;const rect=this.board.getBoundingClientRect(),unit=rect.width/5;if(x<rect.left-unit||x>rect.right+unit||y<rect.top-unit||y>rect.bottom+unit)return null;
  const raw=[(y-rect.top)/unit-g.offset[0]+1,(x-rect.left)/unit-g.offset[1]+1];let best=null,distance=Infinity;for(const a of this.data.anchors){const dy=a[0]-raw[0],dx=a[1]-raw[1],score=dx*dx+dy*dy;if(Math.abs(dx)<=1&&Math.abs(dy)<=1&&score<distance){best=a;distance=score;}}return best;
 }
 preview(x,y){for(const b of this.board?.children||[])b.classList.remove('console-preview');const a=this.anchor(x,y);if(!a)return;for(const [r,c]of this.data.selected_shape){const key=(a[0]+r-1)+','+(a[1]+c-1);this.board.querySelector('[data-cell="'+key+'"]')?.classList.add('console-preview');}}
 async up(e){const g=this.drag;if(!g||g.pointer!==e.pointerId)return;g.finishing=true;try{await g.promise;}catch{this.cancel();return;}if(this.drag!==g)return;
  let d=this.data,id=g.id,anchor=null,key=null;
  if(g.ready){
   if(!g.moved&&!g.list){const rect=this.board.getBoundingClientRect(),unit=rect.width/5;key=(Math.floor((e.clientY-rect.top)/unit)+1)+','+(Math.floor((e.clientX-rect.left)/unit)+1);
    if(g.previousSelected){id=g.previousSelected;d=g.tapData;anchor=d.tap_places[key]||null;}
    else if(!g.placed)anchor=d.tap_places[key]||null;
   }else if(g.moved)anchor=this.anchor(e.clientX,e.clientY);
  }
  // A tap uses the previously selected piece. A drag belongs to the piece
  // actually under the pointer. Neither path authorizes a placement in JS.
  if(!g.moved&&g.previousSelected&&g.previousSelected!==g.id){
   this.data=await this.command('select',{id:g.previousSelected,force:true});
   if(this.drag!==g)return;
  }
  if(g.list&&!g.moved&&g.previousSelected===g.id){this.data=await this.command('select',{id:null,force:true});if(this.drag!==g)return;}
  this.cancel();if(anchor)await this.run('drop',{id,row:anchor[0],column:anchor[1]});else{
   this.render();if(!g.list&&g.ready&&g.previousSelected){const note=this.l.body.querySelector('.console-notice');if(note)note.textContent=d.tap_rejections?.[key]||'Hier kann das Modul nicht abgelegt werden.';}
  }
 }
 cancel(){this.generation++;const generation=this.generation,g=this.drag;this.drag=null;if(g?.target?.hasPointerCapture(g.pointer))g.target.releasePointerCapture(g.pointer);for(const b of this.board?.children||[])b.classList.remove('console-preview');
  if(g&&!g.finishing){this.command('select',{id:g.previousSelected,force:true}).then(d=>{if(generation===this.generation&&!this.drag&&this.data){this.data=d;this.render();}}).catch(()=>{});}
 }

 async key(e,r,c,p){if(e.key==='Escape'&&(this.drag||this.data.selected)){e.preventDefault();e.stopPropagation();if(this.drag)this.cancel();else this.run('select',{id:null,force:true});return;}const moves={ArrowUp:[-1,0],ArrowDown:[1,0],ArrowLeft:[0,-1],ArrowRight:[0,1]};if(moves[e.key]){e.preventDefault();const [dr,dc]=moves[e.key];this.board.querySelector('[data-cell="'+Math.max(1,Math.min(5,r+dr))+','+Math.max(1,Math.min(5,c+dc))+'"]')?.focus();return;}
  if(e.key==='Enter'||e.key===' '){e.preventDefault();const a=this.data.tap_places[r+','+c];if(this.data.selected&&a)await this.run('drop',{id:this.data.selected,row:a[0],column:a[1]});else if(p)await this.run('select',{id:p.item_id});}else if((e.key==='Delete'||e.key==='Backspace')&&p){e.preventDefault();await this.run('remove',{id:p.item_id});}}
 async exports(id=null){const d=await this.command('export',{id});this.l.clear('Konsolenpläne exportieren');this.node('p','Für ein anderes Gerät auch das Inventar exportieren. Jeden Teil herunterladen; nichts wird gekürzt.',this.l.body);d.files.forEach((value,i)=>this.button('Teil '+(i+1)+' von '+d.files.length,()=>this.l.download(value,'NTE_CONSOLE_PLANS_'+(i+1)+'.json'),this.l.body));this.button('Zur Konsole',()=>this.open(),this.l.body);}
 imports(){this.cancel();this.l.clear('Konsolenpläne importieren');const input=this.node('input','',this.l.body);input.type='file';input.accept='.json,application/json';input.onchange=async()=>{const file=input.files[0];if(!file)return;try{const d=await this.command('import',{text:await file.text()});this.data=d;this.l.showOutcomes(d.import_result,()=>this.open());}catch(error){this.l.error(error);}};this.button('Zur Konsole',()=>this.open(),this.l.body);}
}
