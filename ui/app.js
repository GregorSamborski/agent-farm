
const $=id=>document.getElementById(id);
function add(root,tag,text='',cls=''){let e=document.createElement(tag);e.className=cls;e.textContent=text;root.append(e);return e}
async function request(path,data){
 const r=await fetch(path,data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{cache:'no-store'});
 if(!r.ok){const v=await r.json().catch(()=>({}));throw Error(typeof v.detail==='string'?v.detail:'HTTP '+r.status)}
 return r.json()
}
function line(root,l,v,cls=''){const e=add(root,'div','','row line');add(e,'span',l);add(e,'span',v,cls)}
function unit(v,u){return v==null?'N/A':v+u}
function card(label,value,pct,caption){
 let e=add($('cards'),'article');add(e,'small',label);add(e,'div',value,'value');
 let bar=add(e,'div','','track');add(bar,'div','',pct>=90?'hot':'').style.width=Math.min(100,pct||0)+'%';add(e,'small',caption)
}
let page,key=null,busy=false,version=0;
function error(e){$('error').textContent=e.message}
let overviewPending=false;
async function dashboard(){
 if(page!=='dashboard'||document.hidden||overviewPending)return;
 overviewPending=true;
 try{
 const [d,rows]=await Promise.all([request('/overview'),request('/tasks')]);if(page!=='dashboard'||document.hidden)return;
 $('error').textContent='';const h=d.hardware,c=d.counts;
 $('cards').replaceChildren();
 card('CPU utilisation',unit(h.cpu,'%'),h.cpu,'System average');
 card('RAM used',unit(h.ram,' GiB'),100*h.ram/h.total,'Total '+unit(h.total,' GiB'));
 card('GPU utilisation',unit(h.gpu,'%'),h.gpu,'Edge '+unit(h.temp,'°C')+' · Hotspot '+unit(h.hot,'°C'));
 card('VRAM used',unit(h.vram,' GiB'),100*h.vram/h.vtotal,'Total '+unit(h.vtotal,' GiB')+' · '+unit(h.power,' W'));
 $('recent').replaceChildren();$('model').replaceChildren();
 $('totals').replaceChildren();
 for(const status of ['running','queued','paused','done','failed']){
  const stat=add($('totals'),'span');
  add(stat,'b',String(c[status]||0),status);
  stat.append(status);
 }
 const active=rows.filter(r=>r.agent==='developer'&&['running','paused','queued'].includes(r.status));
 active.sort((a,b)=>['running','queued','paused'].indexOf(a.status)-['running','queued','paused'].indexOf(b.status));
 $('builds').hidden=!active.length;
 $('buildRows').replaceChildren();
 for(const r of active.slice(0,5)){
  const link=add($('buildRows'),'a','','row line');
  link.href='#developer?build='+encodeURIComponent(r.id);
  add(link,'b','Build '+r.id.slice(0,8));
  add(link,'small','Created '+new Date(r.created*1000).toLocaleString());
  add(link,'span',r.status+' →',r.status);
 }
 const notice=[];
 if(!d.online)notice.push('Ollama offline');
 if(c.paused)notice.push(c.paused+(c.paused===1?' task paused':' tasks paused'));
 $('attention').hidden=!notice.length;
 $('attention').firstElementChild.textContent=notice.join(' · ');
 if(!rows.length)add($('recent'),'p','No tasks yet. Start a build in Developer.','muted');
 for(const r of rows.slice(0,6)){
  const row=add($('recent'),'div','','row line');
  const label=add(row,'span',r.agent);
  add(label,'small',new Date(1000*r.created).toLocaleString()+' · '+r.id.slice(0,8));
  add(row,'span',r.status,r.status);
 }
 line($('model'),'Ollama',d.online?'Online':'Offline',d.online?'good':'failed');
 line($('model'),'Default model',d.model);line($('model'),'In memory',d.loaded.join(', ')||(d.online?'Idle':'N/A'));
 $('stamp').textContent='Updated '+new Date().toLocaleTimeString()
 }catch(e){if(page==='dashboard')error(e)}finally{overviewPending=false}
}
function message(label,text,mine=false){add($('log'),'small',label);const box=add($('log'),'div',text,mine?'msg mine':'msg');if(!mine)fetch('/markdown',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text})}).then(r=>r.ok?r.text():null).then(html=>{if(html){box.style.whiteSpace='normal';box.innerHTML=html}}).catch(()=>{});$('log').scrollTop=$('log').scrollHeight}
function reply(r){message(r.model+(r.rate?' · '+r.rate+' tok/s':''),r.answer)}
const picker=$('chatModel');
let loadingModels=false;
function controls(){
 picker.disabled=busy||loadingModels||!picker.options.length;
 $('modelRefresh').disabled=busy||loadingModels;
 $('send').disabled=picker.disabled||!picker.value;
}
function rememberModel(){try{localStorage.setItem('agentFarm.chatModel',picker.value)}catch{}}
picker.onchange=() => {rememberModel();$('modelNotice').textContent='';controls()};
async function updateModels(){
 if(loadingModels||busy)return;
 loadingModels=true;controls();
 let last=picker.value;
 try{last=last||localStorage.getItem('agentFarm.chatModel')}catch{}
 try{
 const data=await request('/chat/models');
 picker.replaceChildren();
 for(const model of data.models)picker.add(new Option(model,model));
 const next=last||data.default;
 if(data.models.includes(next))picker.value=next;
 else if(data.models.length){picker.add(new Option('Choose a model',''),0);picker.value=''}
 $('modelNotice').textContent=!data.models.length?'No local models available. Refresh after downloading.':!picker.value?'Choose an installed model before sending.':'';
 }catch(e){picker.replaceChildren();$('modelNotice').textContent=e.message}
 finally{loadingModels=false;controls()}
}
$('modelRefresh').onclick=updateModels;
async function openChat(id){
 if(busy)return;
 const n=++version;key=id;$('question').value='';$('log').replaceChildren();$('threads').replaceChildren();
 busy=true;controls();
 try{
 let [ts,ms]=await Promise.all([request('/threads'),id?request('/threads/'+id):[]]);if(n!==version)return;
 for(let t of ts){let b=add($('threads'),'button',t.title,t.thread===id?'on':'');b.onclick=()=>openChat(t.thread)}
 if(!ts.length)add($('threads'),'small','Saved chats will appear here.');
 if(!id)message('Local chat','Start a conversation. History is shared with everyone who can open this panel. The model sees up to eight recent exchanges.');
 for(let m of ms){message('You',m.question,true);reply(m)}
 $('question').focus()
 }catch(e){error(e)}finally{busy=false;controls()}
}
$('new').onclick=()=>openChat(null);
$('send').onclick=async()=>{
 const q=$('question'),text=q.value.trim();if(!text||busy||loadingModels||!picker.value)return;
 busy=true;controls();q.disabled=true;$('new').disabled=true;$('send').disabled=true;$('error').textContent='';
 $('hint').textContent=picker.value+' · Generating a reply...';message('You',text,true);
 try{const r=await request('/chat',{thread:key,text,model:picker.value});key=r.thread;q.value='';reply(r);
 busy=false;await openChat(key)
 }catch(e){error(e);message('Request failed',e.message)}
 finally{busy=false;controls();q.disabled=false;$('new').disabled=false;$('hint').textContent='Enter to send · Shift + Enter for a new line';q.focus()}
};
$('question').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();$('send').click()}};
const mobile=matchMedia('(max-width:900px)');
function syncMenu(){
 $('menu').setAttribute('aria-expanded',String(mobile.matches?document.body.classList.contains('open'):!document.body.classList.contains('compact')));
}
function closeNav(){document.body.classList.remove('open');syncMenu()}
try{document.body.classList.toggle('compact',localStorage.getItem('farm.compact')==='1')}catch{}
$('menu').onclick=()=>{
 if(mobile.matches)document.body.classList.toggle('open');
 else{
  const compact=document.body.classList.toggle('compact');
  try{localStorage.setItem('farm.compact',compact?'1':'0')}catch{}
 }
 syncMenu()
};
$('shade').onclick=closeNav;
$('rail').onclick=e=>{if(e.target.closest('a'))closeNav()};
mobile.addEventListener('change',closeNav);
document.addEventListener('keydown',e=>{if(e.key==='Escape'){closeNav();$('menu').focus()}});
document.addEventListener('visibilitychange',dashboard);
function filterChats(){
 const q=$('threadFilter').value.toLowerCase().trim();
 for(const item of $('threads').children)item.hidden=!item.textContent.toLowerCase().includes(q);
}
$('threadFilter').oninput=filterChats;
new MutationObserver(filterChats).observe($('threads'),{childList:true});
const mounted=new Map();
function openPanel(id,query){
 const host=$(id);
 const build=new URLSearchParams(query).get('build');
 if(mounted.has(id)){mounted.get(id)(build);return}
 const shadow=host.attachShadow({mode:'open'});
 const view=add(shadow,'div','','panelBody');
 const context={
  body:view,
  get hidden(){return document.hidden||host.hidden},
  getElementById:name=>shadow.getElementById(name),
  querySelector:q=>shadow.querySelector(q),
  querySelectorAll:q=>shadow.querySelectorAll(q),
  createElement:tag=>document.createElement(tag),
  createTextNode:text=>document.createTextNode(text),
  addEventListener:(...args)=>document.addEventListener(...args)
 };
 const spec=panelDefinitions[id];
 view.innerHTML=spec.html;
 const theme=add(shadow,'style',$('sharedTheme').textContent.replaceAll('body ','.panelBody ')+panelStyle);
 for(const a of view.querySelectorAll('a[href="/workspace"],a[href="/developer"]'))
  a.href=a.pathname==='/workspace'?'#workspaces':'#developer';
 view.addEventListener('click',e=>{
  const a=e.target.closest('a');
  if(a?.getAttribute('href')?.startsWith('/workspace?')){a.target='_blank';a.rel='noopener'}
 });
 const activate=spec.start(context,build);
 mounted.set(id,activate);
}
function route(){
 closeNav();window.scrollTo(0,0);$('stamp').textContent='';

 const ids=['dashboard','developer','workspaces','agents','findings','chat','tasks','models','statistics'];const [dest,query]=location.hash.slice(1).split('?');page=ids.includes(dest)?dest:'dashboard';
 $('error').textContent='';for(const id of ids){$(id).hidden=page!==id;const link=document.querySelector('nav a[href="#'+id+'"]');link.classList.toggle('on',id===page);if(id===page){link.setAttribute('aria-current','page');$('current').textContent=link.title;document.title=link.title+' | Agent Farm'}else link.removeAttribute('aria-current')}
 if(Object.hasOwn(panelDefinitions,page))openPanel(page,query);
 if(page==='chat'){updateModels();if(!$('log').childElementCount)openChat(null)}
 dashboard()
}
onhashchange=route;route();setInterval(dashboard,5000)
