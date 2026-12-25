PAGE = r"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width, initial-scale=1">
<title>Workspaces | Agent Farm</title>
<style>
*{box-sizing:border-box}body{background:#10171b;color:#edf6f6;font:15px system-ui;margin:3% auto;padding:0 4%;max-width:1450px}
header,nav{display:flex;align-items:center;gap:10px;flex-wrap:wrap}h1{margin-right:auto}main{display:grid;grid-template-columns:30% 1fr;gap:16px}
section,aside{background:#192329;padding:16px;border-radius:14px;min-width:0}
button,a,select,textarea,input{font:inherit;background:#10171b;color:inherit;border:1px solid #385159;border-radius:7px;padding:10px;text-decoration:none;max-width:100%}
button,a{cursor:pointer}button:hover,a:hover,.current{border-color:#86edbe;color:#86edbe}
#save{background:#86edbe;color:#10251c;font-weight:bold}#remove{color:#ffac97;margin-left:auto}
textarea{width:100%;height:57vh;font:15px/1.6 monospace;margin:12px 0;tab-size:4}
#files{max-height:62vh;overflow:auto}#files button{display:block;width:100%;text-align:left;overflow-wrap:anywhere;margin-top:5px}
p,small{color:#abc0c8}#msg{color:#ffbfa2;min-height:20px}input{flex:1}
@media(max-width:720px){main{display:block}#files{max-height:22vh}section{margin-top:12px}}
</style>
<header><a href="/developer">Developer</a><h1>Workspaces</h1><select id="list" aria-label="Workspace"></select><button id="create">+ Workspace</button></header>
<p id="info">Independent working copies. Changes do not update Developer history or run tests.</p>
<button hidden id="copy">Copy selected Developer project</button>
<p id="msg" role="status"></p>
<main id="box" style="display:none"><aside><nav><button id="new">+ File</button><button id="folder">+ Folder</button><a id="zip">ZIP</a></nav>
<p id="usage"></p><div id="files"></div></aside>
<section><nav><input id="path" placeholder="src/main.py" aria-label="Relative path"><button id="save">Save</button></nav>
<textarea id="code" aria-label="File content" spellcheck=false wrap=off></textarea>
<nav><small id="status"></small><button id="remove">Delete</button></nav></section></main>
<section id="gitPanel" hidden style="margin-top:16px">
<nav><strong>Local Git</strong><small id="branches"></small><button id="reloadGit">Refresh</button></nav>
<p>All saved files, including ignored files, are versioned locally. Empty folders are not tracked.</p>
<nav><input id="subject" maxlength="160" placeholder="Describe this change" aria-label="Commit message">
<button id="commitGit" disabled>Commit to work</button><button id="approveGit" disabled>Approve into main</button></nav>
<details id="changes"><summary>Uncommitted changes</summary><pre id="pending"></pre></details>
<details id="comparison"><summary>Review work against main</summary><pre id="review"></pre></details>
<details open><summary>History · latest 50</summary><div id="historyGit"></div></details>
</section>
<style>
#gitPanel details{margin-top:15px}summary{cursor:pointer;color:#86edbe}
#gitPanel pre,#historyGit{overflow:auto;max-height:360px;background:#10171b;padding:10px}
#historyGit div{display:flex;align-items:center;gap:12px;padding:6px;overflow-wrap:anywhere;justify-content:space-between}
#gitPanel button:disabled{opacity:.45;cursor:default}
</style>
<script>
const $=id=>document.getElementById(id), list=$('list'), path=$('path'), code=$('code');
let gitState;
function paintDiff(id,text){
 const pre=$(id);pre.replaceChildren();
 for(const line of (text||'No differences').split('\n')){
  const span=document.createElement('span');
  span.style.color=({'+':'#86edbe','-':'#ffac97','@':'#93ceff'})[line[0]]||'inherit';
  span.textContent=line+'\n';pre.append(span)
 }
}
async function loadGit(){
 gitState=null;$('gitPanel').hidden=false;
 $('branches').textContent='Checking...';$('commitGit').disabled=$('approveGit').disabled=true;
 $('historyGit').replaceChildren();$('pending').replaceChildren();$('review').replaceChildren();
 const g=await request(base+'/git','POST',{});gitState=g;
 $('branches').textContent='work '+g.head.slice(0,8)+' / main '+g.main.slice(0,8)+(g.dirty?' · modified':' · clean');
 $('commitGit').disabled=!g.dirty;$('approveGit').disabled=g.dirty||g.head===g.main;
 paintDiff('pending',g.pending);paintDiff('review',g.review);
 $('changes').open=g.dirty;$('comparison').open=!g.dirty&&g.main!==g.head;
 for(const row of g.history){
  const hash=row.split(' ')[0],div=document.createElement('div');
  div.textContent=hash.slice(0,8)+row.slice(hash.length)+(hash===g.main?' [main]':'');
  if(hash!==g.head){
   const b=document.createElement('button');b.textContent='Restore';b.disabled=g.dirty;
   b.onclick=()=>gitAction('restore',hash);div.append(b)
  }
  $('historyGit').append(div)
 }
}
function gitAction(action,target=''){
 run(async()=>{
  if(!gitState||dirty)throw Error('Save the open file and refresh Git first.');
  if(action==='restore'&&!confirm('Restore '+target.slice(0,8)+' as a new commit on work? Empty folders will be lost.'))return;
  if(action==='approve'&&!confirm('Accept all commits through '+gitState.head.slice(0,8)+' into local main?'))return;
  await request(base+'/git','POST',{action,target,version:gitState.version,message:$('subject').value});
  if(action==='restore')edit();
  $('subject').value='';await refresh()
 })
}
$('reloadGit').onclick=()=>run(loadGit);
$('commitGit').onclick=()=>gitAction('commit');
$('approveGit').onclick=()=>gitAction('approve');


let base='',rev=null,dirty=false,busy=false;
const source=new URLSearchParams(location.search).get('source');
$('copy').hidden=!source;
async function request(url,method='GET',body){
 const r=await fetch(url,{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 if(!r.ok){const e=await r.json().catch(()=>({}));throw Error(typeof e.detail==='string'?e.detail:'Request failed '+r.status)}
 return r.json()
}
async function run(fn){
 if(busy)return;
 busy=true;document.body.inert=true;$('msg').textContent='';
 try{await fn()}catch(e){$('msg').textContent=e.message}
 finally{document.body.inert=false;busy=false}
}
function safe(){return !dirty||confirm('Discard unsaved changes?')}
window.onbeforeunload=e=>{if(dirty){e.preventDefault();e.returnValue=true}};
code.oninput=path.oninput=()=>{dirty=true;$('status').textContent='Unsaved changes'};
function edit(name='',content='',revision=null){
 path.value=name;code.value=content;rev=revision;dirty=false;
 path.readOnly=!!rev;code.disabled=$('save').disabled=rev==='directory';$('remove').disabled=!rev;
 $('status').textContent=rev==='directory'?'Empty folders can be deleted':rev?'UTF-8':'New file · nested paths supported';
}
async function refresh(){
 const data=await request(base);$('files').replaceChildren();
 $('usage').textContent=data.entries.length+' entries · '+data.size+' bytes';
 for(const item of data.entries){
 const b=document.createElement('button');b.textContent=item.path+(item.directory?'/':'');
 b.onclick=()=>run(async()=>{
 if(!safe())return;
 if(item.directory)edit(item.path,'','directory');
 else{const f=await request(base+'/file?path='+encodeURIComponent(item.path));edit(item.path,f.content,f.revision)}
 document.querySelectorAll('.current').forEach(el=>el.classList.remove('current'));b.className='current';
 });$('files').append(b)}
 await loadGit()
}
async function select(){
 $('gitPanel').hidden=true;gitState=null;$('subject').value='';
 base='/workspaces/'+list.value;$('zip').href=base+'/zip';edit();$('files').replaceChildren();
 $('box').style.display='';await refresh()
}
async function init(id){
 const all=await request('/workspaces');list.replaceChildren();
 for(const w of all)list.add(new Option(w.name+' · '+w.id.slice(0,8),w.id));
 if(id)list.value=id;if(all.length)await select()
}
list.onchange=()=>{if(safe())run(select);else list.value=base.split('/').pop()};
for(const action of ['copy','create'])$(action).onclick=()=>run(async()=>{
 if(!safe())return;const name=prompt('Workspace name');if(!name)return;
 const w=await request('/workspaces','POST',{name,source:action==='copy'?source:null});await init(w.id)
});
$('new').onclick=()=>{if(safe()){edit();path.focus()}};
$('folder').onclick=()=>run(async()=>{
 const name=prompt('Folder path');if(name){await request(base+'/file','PUT',{path:name,directory:true});await refresh()}
});
$('save').onclick=()=>run(async()=>{
 const r=await request(base+'/file','PUT',{path:path.value,content:code.value,revision:rev});
 edit(path.value,code.value,r.revision);$('status').textContent='Saved';await refresh()
});
$('remove').onclick=()=>run(async()=>{
 if(!confirm('Permanently delete '+path.value+'?'))return;
 await request(base+'/file?path='+encodeURIComponent(path.value)+'&revision_id='+rev,'DELETE');edit();await refresh()
});
run(()=>init(new URLSearchParams(location.search).get('id')));
</script>"""
