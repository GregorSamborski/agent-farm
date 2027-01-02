const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const html=fs.readFileSync(path.join(__dirname,'../ui/views/developer.html'),'utf8');
const code=html.slice(html.indexOf('function checkpointPanel('),html.indexOf('function show(t){'));
class Element {
 constructor(tag,text=''){this.tag=tag;this.textContent=text;this.children=[];this.style={};this.attributes={};this.value='';this.disabled=false;this.events={};this.options=[];}
 append(x){this.children.push(x)}
 replaceChildren(){this.children=[]}
 setAttribute(k,v){this.attributes[k]=v}
 add(x){this.options.push(x)}
 addEventListener(ev,fn){this.events[ev]=fn}
}
const collect=(node,f)=>[...(f(node)?[node]:[]),...(node.children||[]).flatMap(x=>collect(x,f))];
(async()=>{
 for(const zero of [false,true]){
  const calls=[];
  const ctx=vm.createContext({
   foremanLabel:'Foreman (Sztygar)',
   add:(p,t,s)=>{const x=new Element(t,s);p.append(x);return x},
   Option:class{constructor(text,value){this.text=text;this.value=value}},
   document:{createTextNode:text=>new Element('text',text)},
   request:async(url,body)=>{
    calls.push({url,body});
    if(url==='/developer/models')return {models:['local-a','local-b','local-c','hidden:cloud'],external:['remote::manager'],free_external:[],vision:[]};
    return {id:'resumed'};
   },
   chainEditor:()=>({}),refresh:()=>{},confirm:()=>true,key:'',last:''
  });
  vm.runInContext(code,ctx);
  const panel=new Element('root');
  ctx.checkpointPanel(panel,{id:'saved'},{build_outcome:'READY_FOR_REVIEW',qa_results:[{name:'old',status:'FAIL',detail:'test'}],workspace_checkpoint:{candidate:{},repairs:20},
      tickets:[{task:'work',status:'active'}],model:'local-a',manager:'local-a',zero_budget:zero});
  const details=collect(panel,e=>e.tag==='details')[0];
  details.open=true;await details.ontoggle();
  const find=label=>collect(panel,e=>e.attributes?.['aria-label']===label)[0];
  const second=find('Resume Developer 2'),third=find('Resume Developer 3');
  assert.ok(second&&third);
  assert.equal(second.value,'');assert.equal(third.disabled,true);
  assert.ok(!second.options.some(x=>x.value==='hidden:cloud'));
  assert.equal(second.options.some(x=>x.value==='remote::manager'),!zero);
  second.value='local-b';second.events.change();assert.equal(third.disabled,false);
  third.value='local-c';
  const rescue=collect(panel,e=>e.tag==='select'&&e.options.some(x=>x.value==='all'))[0];assert.equal(rescue.value,'team');rescue.value='all';
  const accept=collect(panel,e=>e.tag==='button'&&e.textContent==='Accept with warnings')[0];
  await accept.onclick();
  assert.ok(calls.at(-1).url.endsWith('mode=accept'));
  assert.equal(Object.keys(calls.at(-1).body).length,0);
  const resume=collect(panel,e=>e.tag==='button'&&e.textContent==='Resume')[0];
  await resume.onclick();
  assert.equal(calls.at(-1).body.alternate,'local-b');
  assert.equal(calls.at(-1).body.rescue_pool,'all');
  assert.equal(calls.at(-1).body.third,'local-c');
  second.value='';second.events.change();assert.equal(third.disabled,true);
  await resume.onclick();
  assert.equal(calls.at(-1).body.alternate,'');
  assert.equal(calls.at(-1).body.third,'');
  const panelToggle=collect(panel,e=>e.tag==='label'&&(e.children||[]).some(x=>x.textContent?.includes('Final review panel')))[0];
  const checkbox=collect(panelToggle,e=>e.tag==='input')[0];
  checkbox.checked=true;
  await resume.onclick();
  assert.equal(calls.at(-1).body.final_review_panel,'1');
 }
 console.log('PASS: add Developer 2 and 3, clear optional slots, keep Zero Budget filtering');
})().catch(err=>{console.error(err);process.exit(1)});
