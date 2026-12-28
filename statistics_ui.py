PAGE=r"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Model statistics</title>
<style>
*{box-sizing:border-box}body{background:#10171b;color:#eaf1f3;font:15px/1.5 system-ui;margin:0}main{max-width:1480px;padding:24px 4%;margin:auto}
header,nav,.row{display:flex;align-items:center;gap:12px;flex-wrap:wrap}header{justify-content:space-between}h1,h2,p{margin:0}h1{font-size:29px}h2{font-size:18px;margin-bottom:12px}
small,p,th{color:#aac0ca;font-size:13px;font-weight:400}button,select{background:#10171b;color:#eaf1f3;border:1px solid #3c525b;border-radius:8px;font:inherit;padding:9px 14px}button{cursor:pointer;color:#86edbe}button:hover{background:#233e37}
section,.metric{border:1px solid #2e4048;border-radius:14px;background:#1a252b;padding:20px;margin-top:18px;overflow:auto}
.metric{flex:1;min-width:175px}.metric b{display:block;color:#86edbe;font-size:24px}
table{width:100%;border-collapse:collapse;white-space:nowrap;font-size:14px;text-align:right;font-variant-numeric:tabular-nums}th,td{padding:10px;border-bottom:1px solid #304049}th:first-child,td:first-child{text-align:left}td:first-child{font-weight:600}tr:hover td{background:#21343b}td.score{color:#86edbe;font-weight:bold}td.alert,#error{color:#ffaaa0}section p{margin-top:12px}summary{cursor:pointer;color:#86edbe}canvas{width:100%;height:230px;display:block}details{margin:16px 0}
</style><main><header><div><h1>Model statistics</h1><p>Developer measurements · workspace model rankings</p></div>
<nav><select id="days" aria-label="Period"><option value="0">All time</option><option value="7">Last 7 days</option><option value="30">Last 30 days</option></select><button id="refresh">Refresh</button></nav></header>
<p id="error" role="alert"></p><div id="body"></div></main>
<script>
const $=id=>document.getElementById(id),root=$('body'),fmt=x=>x==null?'n/a':typeof x==='number'?x.toLocaleString('en-GB'):x;
function add(parent,tag,value,cls=''){let e=document.createElement(tag);e.className=cls;if(value!=null)e.textContent=value;parent.append(e);return e}
function section(name){let s=add(root,'section');add(s,'h2',name);return s}
function table(name,cols,rows,foot){
 let s=section(name),t=add(s,'table'),h=add(t,'tr');cols.forEach(c=>add(h,'th',c));
 for(const row of rows){let tr=add(t,'tr');row.forEach((v,i)=>add(tr,'td',fmt(v),cols[i]==='Points'?'score':cols[i]==='Reason'?'alert':''))}
 if(!rows.length)add(s,'p','No observations in this period.');if(foot)add(s,'p',foot);return s
}
function measurements(m){
 const sec=ms=>ms==null?null:+(ms/1000).toFixed(2);
 const tokens=(r,k)=>r.token_samples?r[k]:null;
 const duration=(r,k)=>r[k+'_samples']?sec(r[k+'_ns']/1e6):null;
 table('Builds by worker version',['Version','Type','Runs','Passed','Paused','Median s','Calls','Input tokens','Output tokens'],
   m.versions.map(r=>[r.version,r.kind,r.runs,r.passed,r.paused,sec(r.wall_ms),r.calls,tokens(r,'input'),tokens(r,'output')]),
   'Medians use passed builds only. Compare similar tasks and teams. Token totals can be partial. Older builds have no measurements.');
 let box=add(root,'details');add(box,'summary','Recent measurements · '+m.recent.length);
 box.append(table('Last 30 measured builds',['Started','Run / attempt','Version','Type','Result','Wall s','Calls','HTTP errors','Calls with tokens','Input','Output','Request s','Load s','Generation s'],
   m.recent.map(r=>[new Date(r.started*1000).toLocaleString(),r.task.slice(0,8)+' / '+r.attempt,r.version,r.kind,r.passed?'passed':r.status,
   sec(r.wall_ms),r.calls,r.errors,r.token_samples,tokens(r,'input'),tokens(r,'output'),sec(r.request_ms),duration(r,'load'),duration(r,'eval')]),
   'Wall time excludes queueing. Request times overlap during parallel work and include loading and generation when reported.'));
}
function draw(d){
 root.replaceChildren();let b=d.board,a=b.filter(x=>x.tries),row=add(root,'div',null,'row');
 for(let [label,val] of [['Workspace runs',d.count],['Scored attempts',b.reduce((n,x)=>n+x.tries,0)],['Accepted edits',b.reduce((n,x)=>n+x.wins,0)],['Rejected edits · min',Math.round(b.reduce((n,x)=>n+x.wasted,0)/60)]]){let box=add(row,'div',null,'metric');add(box,'small',label);add(box,'b',fmt(val))}
 if(d.measurements)measurements(d.measurements);
 table('Developer ranking',['Model','Points','Accepted','First try','Rescues','s / accepted','Rejected s','Tokens / accepted','A/B wins','A/B committed'],b.filter(x=>x.tries||x.duel!=='0/0'||d.suspensions.some(v=>v.model===x.model)).map(x=>[x.model,x.tries?x.score:'Unrated',x.wins+'/'+x.tries,x.first,x.rescue,x.delivery,x.wasted,x.tokens,x.duel,x.merged]),'Time and tokens include rejected scored edits. Seconds measure preparation including model loading, excluding later QA and review. Token costs use metered attempts only. A/B counts selected variants separately from committed winners.');
 let note=add(root,'details');add(note,'summary','How ranking works');add(note,'p','Weights: success 40%, first try 20%, time per accepted edit 20%, token cost 10%, A/B 5%, successful generation speed 5%. Rescue bonus up to 3 points. New developers start at 40. Older results lose half their weight every 30 days. Counts are unweighted. Routing uses all periods, current attempts and optional task specialisation. Earlier builds may lack token costs or first-try flags. Deleting a project keeps model performance totals and run IDs.');
 if(a.length&&d.trend.length){
 let s=section('Score history'),select=add(s,'select');select.setAttribute('aria-label','Developer');for(let x of a)add(select,'option',x.model);
 let c=add(s,'canvas'),label=add(s,'p');let plot=()=>{
 let w=c.clientWidth,h=230,k=devicePixelRatio||1;c.width=w*k;c.height=h*k;let g=c.getContext('2d');g.scale(k,k);g.font='12px system-ui';g.fillStyle='#aac0ca';
 for(let i=0;i<=100;i+=25){let y=14+(100-i)*1.85;g.fillText(i,0,y+4);g.fillStyle='#32454d';g.fillRect(35,y,w-48,1);g.fillStyle='#aac0ca'}
 let pts=d.trend.map((r,i)=>[41+(w-60)*i/Math.max(1,d.trend.length-1),r.points[select.value],r]).filter(p=>p[1]!=null);
 g.strokeStyle=g.fillStyle='#86edbe';g.lineWidth=2;g.beginPath();for(let [x,v] of pts)g.lineTo(x,14+(100-v)*1.85);g.stroke();
 for(let [x,v] of pts){g.beginPath();g.arc(x,14+(100-v)*1.85,3,0,Math.PI*2);g.fill()}
 function describe(p){if(p)label.textContent=new Date(p[2].date*1000).toLocaleString()+' · '+p[2].run+' · '+p[1]+' pts'}
 describe(pts.at(-1));c.onpointermove=e=>describe(pts.reduce((a,b)=>Math.abs(a[0]-e.offsetX)<Math.abs(b[0]-e.offsetX)?a:b));};
 select.onchange=plot;window.onresize=plot;plot();add(s,'p','Up to 30 recent runs, oldest first. Scores reconstructed from cumulative history in the selected period. Hover for details.')}
 table('Ollama · all roles',['Model','Generation tok/s','Output tokens','Load s'],b.map(x=>[x.model,x.tps,x.out,x.load]),'Generation speed uses Ollama evaluation time only. Loading is already included in request time.');
 table('Developer breakdown',['Model','Group','Setting','Accepted','Preparation s','tok/s'],d.split.map(x=>[x.model,x.kind,x.value,x.wins+'/'+x.tries,x.seconds,x.tps]),'Thinking shows the requested attempt mode. Individual requests can fall back. Area is based on edited file types.');
 table('Role activity',['Model','Role','Valid responses','Avg s','Output tokens'],d.roles.map(x=>[x.model,x.role,x.valid+'/'+x.calls,+(x.ms/1000/x.calls).toFixed(2),x.tokens]),'Response format compliance only. Role tracking depends on enabled settings.');
 table('Suspension history',['Model','Run','Started','Reason'],d.suspensions.map(x=>[x.model,x.run,new Date(x.date*1000).toLocaleString(),'Empty responses · run only']));
}
async function load(){ $('refresh').disabled=$('days').disabled=true;$('error').textContent='';try{let r=await fetch('/statistics/data?days='+$('days').value,{cache:'no-store'});if(!r.ok)throw Error('HTTP '+r.status);draw(await r.json())}catch(e){$('error').textContent=e.message}finally{$('refresh').disabled=$('days').disabled=false}}
$('days').onchange=$('refresh').onclick=load;load()
</script></html>"""
