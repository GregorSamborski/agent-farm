PAGE=r"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Benchmark</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#10171b;color:#eaf1f3;font:15px/1.5 system-ui}main{max-width:1220px;margin:auto;padding:20px 4%}
.row{display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between}
article{background:#192329;border:1px solid #304047;border-radius:14px;padding:20px;margin-bottom:16px}
h1{font-size:30px;letter-spacing:-1px;margin:6px 0 15px}h2{font-size:18px;margin:0}
small,p{color:#abc0c8;font-size:14px}button,label,select{background:#10191e;border:1px solid #405057;font:inherit;color:inherit;padding:9px 13px;border-radius:8px;cursor:pointer;max-width:100%}
label:has(:checked),button:hover{border-color:#86edbe;background:#243c37}input{accent-color:#86edbe}
#run{background:#86edbe;color:#0c2922;font-weight:650}button:disabled{opacity:.5;cursor:default}
#choices{display:flex;gap:10px;flex-wrap:wrap;margin:15px 0}#error,.bad{color:#ffa092}.good{color:#86edbe}
.track{height:5px;background:#304047;margin:10px 0}.track div{background:#86edbe;height:100%}
table{width:100%;border-collapse:collapse;white-space:nowrap}td,th{padding:10px 9px;border-bottom:1px solid #344348;text-align:right}th{font-size:13px;color:#acc3cc}td:first-child,th:first-child{text-align:left}
details{padding:10px 0;border-top:1px solid #304047}summary{cursor:pointer}pre{background:#10191e;white-space:pre-wrap;overflow-wrap:anywhere;padding:12px;border-radius:8px}
</style>
<main><div class="row"><h1>Benchmark</h1><small>Local evaluation · v2</small></div>
<article><div class="row"><h2>Local models</h2><button id="refresh">Refresh models</button></div><div id="choices"></div>
<div class="row"><select id="suite" aria-label="Test suite"><option>Telecom 1</option><option selected>Telecom 2</option></select><label><input id="enforce" type="checkbox"> Enforce JSON schema</label><small id="caseHint">12 synthetic cases · contracts, reporting and logic</small></div><div class="row" style="margin-top:14px"><small>One at a time · 8192 context · temperature 0 · 4096 output limit</small><div>Thinking <select id="mode" aria-label="Thinking"><option value="off">OFF</option><option value="on">ON</option><option value="both" selected>Compare OFF + ON</option></select></div><button id="run" disabled>Run benchmark</button></div>
<p>Choose up to six chat models. Pause scheduled agents and avoid chat for comparable measurements. GPT-OSS compares LOW and HIGH. Labels show requested settings. Some models may ignore or reject them.</p></article>
<div id="error" role="alert"></div>
<article><div class="row"><h2>Results</h2><select id="history" aria-label="Run history"></select><button id="save" disabled>Export JSON</button></div>
<div id="status"></div><div class="track"><div id="bar"></div></div>
<div style="overflow:auto"><table><thead><tr><th>Model</th><th>Strict</th><th>Format</th><th>Data</th><th>Fields</th><th>Errors</th><th>tok/s</th><th>Time (s)</th><th>VRAM GiB</th><th>GPU W</th><th>GPU Wh</th></tr></thead><tbody id="results"></tbody></table></div>
<p>Strict = original exact match. Format = raw JSON with expected structure. Data = exact match after removing a Markdown fence. Fields = matching expected values. Warm-up excluded. Speed uses generated tokens and generation time. VRAM and power are sampled device peaks. Energy is estimated from GPU readings only. Missing sensors show N/A.</p>
<div id="detail"></div></article></main>
<script>
const $=id=>document.getElementById(id);
function add(p,tag,value='',cls=''){let e=document.createElement(tag);e.className=cls;e.textContent=value;p.append(e);return e}
async function api(url,data){const res=await fetch(url,data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{cache:'no-store'});let x=await res.json();if(!res.ok)throw Error(typeof x.detail==='string'?x.detail:'HTTP '+res.status);return x}
let active=false,latest=null,chosen='',last='',pending=false;
function selected(){return Array.from(document.querySelectorAll('#choices input:checked'),x=>x.value)}
function enabled(){const n=selected().length;$('run').disabled=active||pending||!n||n>6}
function fail(e){$('error').textContent=e.message}
async function models(){
 const before=selected(),xs=Object.keys(await api('/bench/models'));$('choices').replaceChildren();
 for(const x of xs){const l=add($('choices'),'label'),b=add(l,'input');b.type='checkbox';b.value=x;b.checked=before.includes(x);b.onchange=enabled;l.append(' '+x)}
 if(!xs.length)add($('choices'),'small','No local models yet. Refresh once the downloads finish.');enabled()
}
function render(job){
 latest=job;$('save').disabled=!job.result;
 const r=job.result||{},rows=r.rows||[];
 $('status').textContent=[job.status,r.suite,r.enforce?'Schema ON':'Schema OFF',r.mode||'legacy',r.current,job.error,r.total?r.completed+' / '+r.total:''].filter(Boolean).join(' · ');
 $('bar').style.width=(r.total?100*r.completed/r.total:0)+'%';
 $('results').replaceChildren();
 const opened=new Set(Array.from(document.querySelectorAll('details[open]'),e=>e.dataset.key));
 $('detail').replaceChildren();
 for(const x of rows){
 const tr=add($('results'),'tr');
 const label=x.model+' · '+(typeof x.think==='string'?x.think.toUpperCase():x.think?'ON':'OFF');
 const g=x.evaluation,den=x.tests.length||r.count||10,frac=a=>x.tests.length?a+'/'+den:'-';
 for(let v of [label,frac(x.passed),frac(g.format_ok),frac(g.data_ok),g.fields?(100*g.correct/g.fields).toFixed(1)+'%':'-',x.errors,x.rate,x.seconds,x.peak_gib,x.peak_w,x.wh])add(tr,'td',v??'N/A');
 const d=add($('detail'),'details');d.dataset.key=label;d.open=opened.has(label);
 add(d,'summary',label+' · '+x.tests.length+' cases · warm-up '+(x.warmup??'-')+' s');
 add(d,'p',x.digest);if(r.mode)add(d,'p','Thinking output detected in '+x.tests.filter(t=>t.thinking_returned).length+' of '+x.tests.length+' cases · '+r.output_limit+' token limit');if(x.error)add(d,'p','Warm-up failed: '+x.error,'bad');
 for(const t of x.tests){const z=add(d,'details');z.dataset.key=label+t.name;z.open=opened.has(z.dataset.key);add(z,'summary',t.name+' · '+t.status+' · '+t.seconds+' s',t.status==='pass'?'good':'bad');const e=t.evaluation;add(z,'p',[e.wrapped?'Markdown fence':'',e.correct+'/'+e.fields+' fields',e.wrong.length?'Wrong or missing: '+e.wrong.join(', '):'',e.extra.length?'Extra: '+e.extra.join(', '):''].filter(Boolean).join(' · '));add(z,'p',t.prompt);add(z,'small','Expected');add(z,'pre',JSON.stringify(t.expected,null,2));add(z,'small','Actual');add(z,'pre',t.answer)}
 }
}
let seq=0;
async function refresh(){
 const n=++seq,h=await api('/bench/history');if(n!==seq)return;
 active=h.some(r=>['queued','running'].includes(r.status));enabled();
 if(!h.length){$('status').textContent='Select models to start your first comparison.';return}
 if(!h.some(x=>x.id===chosen))chosen=h[0].id;
 const list=$('history');if(last!==JSON.stringify(h)){list.replaceChildren();for(const x of h)list.add(new Option(new Date(x.created*1000).toLocaleString()+' · '+x.status,x.id));last=JSON.stringify(h)}
 list.value=chosen;const job=await api('/bench/results/'+chosen);if(n===seq)render(job)
}
$('suite').onchange=()=>{$('caseHint').textContent=$('suite').selectedIndex?'12 synthetic cases · contracts, reporting and logic':'10 original cases'};
$('history').onchange=()=>{chosen=$('history').value;refresh().catch(fail)};
$('refresh').onclick=()=>{$('error').textContent='';models().catch(fail)};
$('run').onclick=async()=>{pending=true;enabled();$('error').textContent='';try{chosen=(await api('/bench',{models:selected(),suite:$('suite').value,enforce:$('enforce').checked,mode:$('mode').value})).id;await refresh()}catch(e){fail(e)}finally{pending=false;enabled()}};
$('save').onclick=()=>{const url=URL.createObjectURL(new Blob([JSON.stringify(latest,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='benchmark-'+latest.id+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),2000)};
models().catch(fail);refresh().catch(fail);setInterval(()=>{if(!document.hidden&&active)refresh().catch(fail)},2500)
</script></html>"""
