PAGE=r"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Findings</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#10171b;color:#eaf1f3;font:15px/1.5 system-ui}main{max-width:1220px;margin:auto;padding:20px 4%}
.row{display:flex;align-items:center;gap:9px;flex-wrap:wrap}.spread{justify-content:space-between}
h1{font-size:30px;letter-spacing:-1px;margin:6px 0 15px}h2{font-size:20px;margin:0 0 5px}
button,select{font:inherit;font-size:14px;border:1px solid #405057;background:#10191e;color:inherit;padding:9px 12px;border-radius:8px;cursor:pointer;max-width:100%}
button:hover,.on{border-color:#86edbe;background:#243c37}button:disabled{opacity:.45}
article{margin:15px 0;background:#192329;border:1px solid #304047;padding:20px;border-radius:14px;overflow-wrap:anywhere;display:grid;grid-template-columns:64px 1fr;gap:18px}
small,.meta{font-size:13px;color:#a7bac3}a,.green{color:#86edbe}.alert{color:#ffd58b}
strong{font-size:25px;display:block}.score{background:#10241f;text-align:center;border-radius:10px;padding:8px;height:fit-content}
section{min-width:0}summary{cursor:pointer}details{padding:10px 0 15px;border-top:1px solid #304047}blockquote{margin:12px 0;border-left:3px solid #86edbe;padding-left:14px}
@media(max-width:640px){article{display:block;padding:14px}.score{width:fit-content;margin-bottom:12px}strong{font-size:17px;display:inline}}
</style>
<main><div class="row spread"><h1>Findings</h1><button id="refresh">Refresh</button></div>
<div class="row"><select id="owner" aria-label="Agent"><option value="">All agents</option></select>
<select id="state" aria-label="Status"><option value="">All statuses</option><option value="unread">Unread</option><option value="read">Read</option><option value="saved">Saved</option><option value="dismissed">Dismissed</option></select>
<select id="minimum" aria-label="Minimum score"><option value="0">All scores</option></select>
<select id="order" aria-label="Sort"><option value="score">Highest score</option><option value="recent" selected>Newest first</option></select></div>
<p class="meta">AI review may use a second local model. Check the original source before publication.</p>
<div id="error" role="alert" class="alert"></div><div id="results"></div>
<div class="row spread"><button id="prev">Previous</button><small id="number"></small><button id="next">Next</button></div></main>
<script>
const $=id=>document.getElementById(id);
function add(p,tag,text='',cls=''){let e=document.createElement(tag);e.className=cls;e.textContent=text;p.append(e);return e}
let offset=0,seq=0;
for(let n=10;n>=1;n--)$('minimum').add(new Option(n+'+ points',n))
async function api(url,opts){let r=await fetch(url,opts);if(!r.ok)throw Error('HTTP '+r.status);return r.json()}
function card(row){
 const x=row.payload,box=add($('results'),'article'),score=add(box,'div','','score green');add(score,'strong',row.score);add(score,'small',' / 10');
 const col=add(box,'section');add(col,'h2',x.title);
 add(col,'small',x.agent+' · '+new Date(row.created*1000).toLocaleString()+' · '+x.mode+(x.clipped?' (excerpt)':'')+' · '+x.seconds+' s · '+x.model+(x.reviewer?' · Reviewer '+x.reviewer:''));
 if(x.review_failed)add(col,'div','Review failed · draft retained','alert');
 for(const note of x.diagnostics||[])add(col,'div',note,'alert');
 if(x.warning)add(col,'div',x.warning,'alert');
 add(col,'p',x.summary);
 if(x.angle)add(col,'p',x.angle,'meta');
 const check=add(col,'details');add(check,'summary',x.flag?'Needs review':'Source quote matched',x.flag?'alert':'green');add(check,'p',x.review);if(x.evidence)add(check,'blockquote',x.evidence);
 const bar=add(col,'div','','row');const a=add(bar,'a','Open source ↗');if(/^https?:\/\//i.test(x.url))a.href=x.url;a.rel='noopener noreferrer';a.target='_blank';
 for(const [s,label] of Object.entries({unread:'Unread',read:'Read',saved:'Saved',dismissed:'Dismissed'})){
 const b=add(bar,'button',label,row.state===s?'on':'');b.disabled=row.state===s;
 b.onclick=async()=>{try{await api('/findings/'+row.id+'/'+s,{method:'POST'});await loadFindings()}catch(e){$('error').textContent=e.message}}
 }
}
async function loadFindings(){
 const n=++seq;try{
 const owner=$('owner').value,query=new URLSearchParams({owner,offset,minimum:$('minimum').value,order:$('order').value});if($('state').value)query.set('state',$('state').value);
 const [rows,agents]=await Promise.all([api('/findings?'+query),api('/monitors')]);if(n!==seq)return;
 $('owner').replaceChildren(new Option('All agents',''));for(let a of agents)$('owner').add(new Option(a.config.name,a.id));$('owner').value=owner;
 $('error').textContent='';$('results').replaceChildren();rows.slice(0,20).forEach(card);
 if(!rows.length)add($('results'),'p','No matching findings. Run an agent to analyse new items or change the filters.');
 $('prev').disabled=!offset;$('next').disabled=rows.length<=20;$('number').textContent='Page '+(offset/20+1)
 }catch(e){$('error').textContent=e.message}
}
for(const s of document.querySelectorAll('select'))s.onchange=()=>{offset=0;loadFindings()};
$('next').onclick=()=>{offset+=20;loadFindings();scrollTo(0,0)};$('prev').onclick=()=>{offset-=20;loadFindings();scrollTo(0,0)};
$('refresh').onclick=loadFindings;loadFindings()
</script></html>"""
