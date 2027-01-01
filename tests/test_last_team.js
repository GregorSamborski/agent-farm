const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const html=fs.readFileSync(__dirname+'/../ui/views/developer.html','utf8');
new vm.Script(html.split('<script>')[1].split('</script>')[0]);
const code=html.slice(html.indexOf('const teamKey='),html.indexOf('function readBrief()'));
const fields={},$=id=>fields[id]??={value:'',options:['','a','b','paid','eye'].map(value=>({value})),onchange(){},scrollIntoView(){}};
let saved,thinking,chains;
const ctx={$,modelsReady:true,catalog:{models:['a','b'],external:['paid'],free_external:[],vision:['eye']},
 roleDefaults:{model:'off',manager:'on',qa_model:'low'},setupPane(){},applyBudget(){},votes:()=>[],
 showChains:v=>chains=v,teamView(){},restoreThinking:v=>thinking=v.thinking,
 localStorage:{setItem:(k,v)=>saved=v,getItem:()=>saved}};
vm.runInNewContext(code,ctx);
$('workspace').value='new';$('prompt').value='new goal';$('kind').value='web';
$('loadLastTeam').onclick();assert.match($('teamMessage').textContent,/No saved/);
const team={model:'a',manager:'paid',qa_model:'b',vision_model:'eye',visual_qa:true,automatic_qa:true,
 thinking:{model:'high'},fallbacks:{manager:['paid','a']},panel:['b'],prompt:'PRIVATE',workspace:'PRIVATE',team_rules:'PRIVATE'};
assert(ctx.rememberTeam(team));assert(!saved.includes('PRIVATE'));
$('loadLastTeam').onclick();
assert.equal($('manager').value,'paid');assert.equal($('model').value,'a');assert.equal($('qa_model').value,'b');
assert.equal($('vision_model').value,'eye');assert.equal(thinking.model,'high');assert(!$('multi').checked);
assert.equal($('workspace').value,'new');assert.equal($('prompt').value,'new goal');
$('zeroBudget').checked=true;ctx.useTeam({...team,qa_model:'gone'});
assert.equal($('manager').value,'');assert.equal($('qa_model').value,'');assert.equal(chains.manager.join(),'a');
assert.match($('teamMessage').textContent,/gone/);assert($('zeroBudget').checked);
assert(!ctx.rememberTeam({...team,audit:true}));
ctx.localStorage.setItem=()=>{throw Error()};assert(!ctx.rememberTeam(team));
console.log('Last team checks passed');
