const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const html=fs.readFileSync(path.join(__dirname,'../ui/views/developer.html'),'utf8');
const code=html.slice(html.indexOf('let liveView=null'),html.indexOf('function renderBuild(t)'));
class Element{
 constructor(tag,text=''){this.tag=tag;this.textContent=text;this.children=[];this.attrs={};this.scrollTop=0;this.scrollHeight=300;this.open=false;this.hidden=false}
 append(el){this.children.push(el)}
 setAttribute(name,value){this.attrs[name]=value}
 getAttribute(name){return this.attrs[name]??(name==='src'?this.src:null)}
 removeAttribute(name){delete this.attrs[name];if(name==='src')delete this.src}
 addEventListener(name,fn){this[name]=fn}
 showModal(){this.open=true}
 close(){this.open=false;this.closeHandler?.()}
}
const flatten=n=>[n,...n.children.flatMap(flatten)];
let root=new Element('root');
const fixed=Object.fromEntries(['livePreviewDialog','livePreviewTitle','livePreviewBig','livePreviewClose'].map(id=>[id,new Element('el')]));
const get=id=>fixed[id]||flatten(root).find(e=>e.id===id);
const calls=[];
let response={attempt:1,enabled:false,output:null,preview:{id:'screen1',image:'/9j/screenshot',label:'Browser check failed'}};
let pending=null;
const ctx=vm.createContext({
 $:get,key:'one',roleLabel:r=>r,developerVisible:()=>true,setInterval:()=>{},
 add:(p,t,s)=>{let e=new Element(t,s);p.append(e);return e},
 document:{createTextNode:t=>new Element('text',t)},
 request:async(url,body)=>{
  calls.push({url,body});
  if(pending)return pending;
  return response
 }
});
vm.runInContext(code,ctx);
const flush=()=>new Promise(resolve=>setImmediate(resolve));
(async()=>{
 ctx.renderLivePanel(root,{id:'one',attempts:1,status:'running'},{kind:'web'});
 await flush();
 assert.equal(get('liveWatch').checked,false);
 assert.equal(get('liveText').hidden,true);
 assert.equal(get('liveFrameImage').src,'data:image/jpeg;base64,/9j/screenshot');
 get('liveFrame').onclick();
 assert.equal(fixed.livePreviewDialog.open,true);
 assert.equal(fixed.livePreviewBig.src,'data:image/jpeg;base64,/9j/screenshot');
 // Enable from the active run, without rebuilding or changing its settings.
 response={attempt:1,enabled:true,output:{model:'qa-model',role:'QA',phase:'generating',streamed:true,text:'<script>raw model text</script>',chars:31}};
 get('liveWatch').checked=true;get('liveWatch').onchange();
 await flush();
 assert.equal(calls.at(-1).body.enabled,true);
 assert.match(get('liveModelStatus').textContent,/qa-model/);
 assert.equal(get('liveText').textContent,response.output.text);
 assert.equal(get('liveText').scrollTop,300);
 response={attempt:1,enabled:true,output:{model:'foreman',phase:'waiting',streamed:true,elapsed:62,text:''},last:{model:'qa-model',text:'last output'}};
 await ctx.pollLive();
 assert.match(get('liveModelStatus').textContent,/62 s/);
 assert.match(get('liveText').textContent,/Previous response.*qa-model/);
 assert.match(get('liveText').textContent,/last output/);
 response={attempt:1,enabled:true,output:{model:'qa-model',role:'QA',phase:'generating',streamed:true,text:'new code',chars:8}};
 await ctx.pollLive();
 const autoscroll=flatten(root).filter(e=>e.tag==='input').at(-1);
 autoscroll.checked=false;autoscroll.onchange();
 get('liveText').scrollTop=21;get('liveText').onscroll();
 response.output.text+=' more';response.output.chars=response.output.text.length;
 await ctx.pollLive();
 assert.equal(get('liveText').scrollTop,21);
 // A late reply for build one must not display in build two.
 let resolve;
 pending=new Promise(r=>resolve=r);
 const old=ctx.pollLive();
 ctx.key='two';root=new Element('root');
 ctx.renderLivePanel(root,{id:'two',attempts:2,status:'running'},{kind:'web'});
 assert.equal(get('liveWatch').checked,false);
 resolve(response);pending=null;await old;
 assert.equal(get('liveText').textContent,'');
 assert.equal(get('liveFrame').hidden,true);
 response={attempt:2,enabled:false,preview:{id:'screen2',image:'/9j/second',label:'Page preview'}};
 await ctx.pollLive();
 assert.equal(get('liveFrameImage').src,'data:image/jpeg;base64,/9j/second');
 const logRoot=new Element('root');
 ctx.renderExecutionLog(logRoot,{events:[],log:['Read files','QA blocked']});
 assert.equal(flatten(logRoot).find(e=>e.tag==='pre').textContent,'Read files\nQA blocked');
 const empty=new Element('root');
 ctx.renderExecutionLog(empty,{events:[],log:[]});
 assert.match(flatten(empty).find(e=>e.tag==='pre').textContent,/No execution events/);
 const legacy=new Element('root');
 ctx.renderExecutionLog(legacy,{events:[{seconds:4,event:'attempt',model:'dev'}]});
 assert.match(flatten(legacy).find(e=>e.tag==='pre').textContent,/4 s.*attempt.*dev/);
 console.log('PASS: opt-in, literal generated text, auto-scroll, preview enlarge and build isolation');
})().catch(err=>{console.error(err);process.exit(1)});
