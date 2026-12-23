"use strict";
const $ = id => document.getElementById(id);
const esc = value => String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const paths = {
 folder: 'M3 18V6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z',
 history: 'M3 11a9 9 0 1 1 2.5 7.2M3 5v6h6m3-4v5l3 2', down:'m6 9 6 6 6-6',
 play:'M6 4v16l13-8z', pulse:'M2 12h5l3-9 4 18 3-9h5', check:'m5 12 5 5L20 7',
 timer:'M9 2h6M12 2v3m6 2 2-2M12 9v4l3 2M20 13a8 8 0 1 1-16 0 8 8 0 1 1 16 0',
 cube:'m12 2 9 5v10l-9 5-9-5V7ZM3 7l9 5 9-5m-9 5v10', shield:'m12 2 8 3v6q0 7-8 11-8-4-8-11V5zM8.5 12l2.5 2.5 5-5',
 code:'m7 7-5 5 5 5m10-10 5 5-5 5M14 4l-4 16', file:'M6 2h8l5 5v15H5V2h1m8 0v6h5M9 13l-2 2 2 2m6-4 2 2-2 2',
 download:'M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4', flag:'M5 21V4q3-2 7 0t7 0v10q-3 2-7 0t-7 0',
 x:'M6 6l12 12M18 6 6 18', bug:'M8 7l-2-4m10 4 2-4M8 11h8m-8 4H3m18 0h-5M4 8l4 3m12-3-4 3M4 21l4-3m12 3-4-3M8 10a4 4 0 0 1 8 0v7a4 4 0 0 1-8 0Z',
 plan:'M4 6h16M4 12h10M4 18h8m4 0 2 2 4-5'
};
const icon = key => '<svg class="ico" viewBox="0 0 24 24" fill="'+(key==='play'?'currentColor':'none')+'" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+paths[key]+'"/></svg>';
document.querySelectorAll("[data-i]").forEach(el => el.innerHTML=icon(el.dataset.i));
const timer = t => [Math.floor(t/60),Math.floor(t%60)].map(v=>String(v).padStart(2,'0')).join(':');
const plural = (n,word) => n+' '+word+(n===1?'':'s');
const dot = color => '<i class="dot '+color+'"></i>';
const badge = (x,c='gray') => '<span class="badge '+c+'">'+dot(c)+esc(x)+'</span>';
const done = s => s && ['Complete','Failed'].includes(s.status);
const model = () => state ? state.model_id : meta.model;
const provider = () => state ? state.model_provider : (meta.model ? 'OpenRouter' : null);
const tasks = () => Object.values(state?.tasks || {});
const boxes = () => Object.values(state?.sandboxes || {});
const nodeStatus = {Queued:'Queued', Assigned:'Assigned', Provisioning:'Starting', Created:'Setting up', Running:'Starting agent', Inspecting:'Reading code', Testing:'Writing tests', Mutation:'Checking bug', Frozen:'Tests frozen', Refactoring:'Refactoring', Verifying:'Verifying', Verified:'Verified', Proposed:'Proposed', Retry:'Retrying', Integrating:'Combining', Merged:'Accepted', Rejected:'Rejected', Deferred:'Deferred', Blocked:'Blocked', Failed:'Failed', Ready:'Waiting', Baseline:'Baseline tests', 'Cleaning up':'Closing', Closed:'Closed', 'Test feedback':'Repairing tests'};
const descriptions = {
  Queued:'Waiting for a free worker.', Assigned:'Assigning a worker to this file.', Provisioning:'Creating an isolated sandbox and copying the pinned source files.',
  Running:'Preparing the workspace for test execution.', Created:'Preparing the source files and test environment.', Inspecting:'Reading the original implementation and its tests.',
  Testing:'Designing tests that must pass on the original code before any edits.', Mutation:'Introducing a deliberate bug to check that the new tests catch it.',
  Frozen:'The tests caught the bug. Their contents are now locked.', Refactoring:'Writing a shorter implementation using the frozen tests as a safeguard.',
  Verifying:'Checking code size and running the original and frozen tests.', Verified:'Worker checks passed.', Proposed:'Waiting for the combined test suite.',
  Retry:'Revising the edit after a failed check.', Integrating:'Running this change alongside previously accepted changes.',
  Merged:'Included in the review patch. The source files are unchanged.', 'Cleaning up':'Releasing the sandbox.',
  Blocked:'This task could not start.', Deferred:'The task sandbox limit was reached.', 'Test feedback':'Repairing tests before editing the file.'
};
let meta, state, current, selected, lastSize, tab='Overview', connected=false, submitting=false, newestBusy=false;
let previousKey, refresh, generation=0, lastMeta=0;
function update(id, html) {
  const el=$(id);
  if(el.__markup===html) return;
  const focus = el.contains(document.activeElement) && document.activeElement.dataset;
  el.innerHTML=html;
  el.__markup=html;
  if(focus) for (const key of ['node','tab']) {
    if(focus[key]) [...el.querySelectorAll('button')].find(x=>x.dataset[key]===focus[key])?.focus({preventScroll:true});
  }
}
function artwork(type) {
  const top=type==='plan'?'#BDA8FF':type==='worker'?'#88BEFF':'#79E6D3';
  const left=type==='plan'?'#9671F5':type==='worker'?'#508CFF':'#23BFAA';
  const right=type==='plan'?'#6941CE':type==='worker'?'#2456DF':'#058476';
  const slab=(y,h)=>'<g transform="translate(0 '+y+')"><path fill="'+top+'" d="M3 13 24 2l21 11-21 11Z"/><path fill="'+left+'" d="M3 13 24 24v'+h+'L3 '+(13+h)+'Z"/><path fill="'+right+'" d="M45 13 24 24v'+h+'L45 '+(13+h)+'Z"/><path d="m3 13 21 11 21-11M24 24v'+h+'" stroke="#fff" opacity=".6" fill="none"/></g>';
  const body=type==='plan'?slab(17,4)+slab(9,4)+slab(1,4)+'<path stroke="#fff" stroke-width="2" d="m17 13 7-4 7 4-7 4z" fill="none"/>':
    type==='worker'?slab(1,20)+'<path d="m14 8 21 11v9l-5 3v-9L9 11Z" fill="#fff" opacity=".5"/>':
    slab(15,6)+slab(1,9)+'<path d="m16 14 6 3 10-7" fill="none" stroke="white" stroke-width="3" stroke-linecap="round"/>';
  return '<svg class="art" viewBox="0 0 48 48" aria-hidden="true">'+body+'</svg>';
}
function node(key,type,title,sub,stage,foot,tip='') {
  const color=['Rejected','Failed','Blocked','Cleanup failed'].includes(stage)?'red':
    ['Ready','Idle','Queued','Deferred','Waiting','Skipped'].includes(stage)?'gray':
    ['Merged','Closed','Complete','Verified','Planned','Passed'].includes(stage)?'green':'blue';
  return '<button class="node '+type+'" data-node="'+esc(key)+'" aria-pressed="'+(selected===key)+'" title="'+esc(tip||title)+'">'+
    '<span class="nodeMain">'+artwork(type)+'<span class="name"><small>'+esc(sub)+'</small><b>'+esc(title)+'</b></span></span>'+
    '<span class="nodeFoot">'+badge(nodeStatus[stage]||stage,color)+'<span class="footnote">'+esc(foot)+'</span></span></button>';
}
function lifecycle(k) {
  const session=state?.sessions?.[k], id=session?.sandbox_id;
  const s=state?.sandboxes?.[id]?.stage;
  if(!id) return session?.stage==='Closed'?'Closed':'';
  if(k==='SYS' && s==='Deleted') return 'ID · '+id.slice(0,8);
  return (s==='Deleted'?'Closed':s==='Cleanup failed'?'Check cleanup':'Active')+' · '+id.slice(0,7);
}
function renderMap(){
  const list=tasks(), workers=list.filter(t=>!['Deferred','Blocked'].includes(t.stage));
  const waiting=list.filter(t=>!workers.includes(t));
  const cloud=meta.runtime==='Daytona';
  const failed=state?.status==='Failed', pending=!state, planning=state?.status==='Planning';
  const planner=node('plan','plan',provider()||'Planner','01  /  Plan',pending?'Idle':planning?'Planning':failed&&!list.length?'Failed':'Planned',
    model() || 'Offline');
  const middle=workers.map((t,i)=>{
    const s=state.sessions?.[t.id], stage=['Rejected','Merged','Integrating'].includes(t.stage)?t.stage:
      ['Created','Cleaning up','Failed'].includes(s?.stage)?s.stage:t.stage;
    return node(t.id,'worker',t.path, '02  /  '+(t.worker?'Worker '+t.worker:'Task '+(i+1)),stage,lifecycle(t.id)||t.id,s?.sandbox_id);
  }).join('') || node('worker','worker',provider()||'Task worker','02  /  Refactor',done(state)?'Skipped':pending?'Idle':'Waiting',model()||'Tests first');
  const sys=state?.sessions?.SYS;
  let endStage=failed?'Failed':sys?.stage||(!state?'Idle':done(state)?'Skipped':'Waiting');
  if(state?.sandboxes?.[sys?.sandbox_id]?.stage==='Cleanup failed')endStage='Cleanup failed';
  const integration=node('SYS','integrate',cloud?'Daytona':'Test suite','03  /  Integration',endStage,lifecycle('SYS')||(cloud?'Sandbox':'Local'),sys?.sandbox_id);
  const group=workers.length>1?' multi':'';
  update('graph','<div class="lane">'+planner+'</div><div class="wire"></div><div class="lane middle'+group+'">'+middle+'</div><div class="wire"></div><div class="lane">'+integration+'</div>');
  $('graph').classList.toggle('running',!!state&&!done(state));
  $('deferred').hidden=!waiting.length;
  update('deferred',waiting.map(t=>'<button data-node="'+esc(t.id)+'">'+esc(t.stage)+' · '+esc(t.path)+'</button>').join(''));
}
function renderSummary(){
  const cloud=meta.runtime==='Daytona', list=tasks();
  const live=!!state&&!done(state), failed=state?.status==='Failed', ended=done(state);
  const refused=list.filter(t=>t.stage==='Rejected').length;
  const active=boxes().filter(b=>b.stage!=='Deleted').length;
  const cleanFail=boxes().some(b=>b.stage==='Cleanup failed');
  const activeTasks=list.filter(t=>t.worker&&!['Merged','Rejected','Blocked','Deferred'].includes(t.stage));
  const cur=activeTasks.find(t=>t.id===selected)||activeTasks[0];
  const status=!state?'Ready':failed?'Failed':live?state.status:state.accepted?'Complete':refused?'Changes rejected':'No changes';
  update('status',badge(status,failed||cleanFail||(!state?.accepted&&refused)?'red':live?'blue':ended&&state.accepted?'green':'gray'));
  let message='Find repetitive code, test it and review a smaller implementation.';
  if(failed) message='Run stopped. Review the error and sandbox status below.';
  else if(ended) message=state.accepted ? plural(state.accepted,'change')+' ready for review.'+(refused?' '+refused+' rejected.':'')+' Your source is unchanged.' :
    refused?'No patch was accepted. Select a worker for the reason.':'No files were selected for refactoring.';
  else if(state?.status==='Planning') message=(provider()||'The planner')+' is ranking '+meta.repo+' files for refactoring.';
  else if(state?.status==='Baseline') message='Preparing the integration sandbox and checking the original tests.';
  else if(cur) message=cur.path+' · '+(descriptions[cur.stage]||nodeStatus[cur.stage]||cur.stage);
  else if(live) message=state.status==='Exporting'?'Assembling your review patch.':'Waiting for worker results and combined checks.';
  $('summary').textContent=message;
  const error=cleanFail?'Sandbox cleanup failed. Check the affected ID in Daytona.':state?.error;
  $('alert').hidden=!error;
  $('alert').textContent=error||'';
  const stat=(i,label,v,tail='')=>'<div class="stat"><span class="metricIcon">'+icon(i)+'</span><div><small>'+label+'</small><strong>'+v+'</strong> <span>'+tail+'</span></div></div>';
  update('stats',stat('timer','Elapsed',timer(state?.elapsed||0))+
    stat('cube',cloud?'Daytona sandboxes':'Workers',cloud?active:(state?.workers||0),cloud?'active · '+boxes().filter(b=>b.stage==='Deleted').length+' closed':'available')+
    stat('shield','Tests passed',state?.passed||'—',state?.added?'+'+state.added+' new':'')+
    stat('code','Lines removed',state?.removed||'0',state?.accepted?'in '+plural(state.accepted,'file'):''));
  $('runid').textContent=state?'Run '+state.id+'  ·  '+meta.repo+'  /  '+meta.scope:meta.repo+'  /  '+meta.scope;
  const link=(name,label)=>'<a href="/'+name+'/'+encodeURIComponent(current)+'" download>'+icon('download')+label+'</a>';
  update('files',ended?((state.accepted?link('production.patch','Code only'):'')+link('report.json','Report')):'');
}
function code(value,diff=false){
  if(!value)return '<p class="empty">This evidence is not available for the current step.</p>';
  const body=diff?value.split('\n').map(l=>'<span class="'+(l.startsWith('+')?'add':l.startsWith('-')?'del':l.startsWith('@@')?'hunk':'')+'">'+esc(l)+'</span>').join('\n'):esc(value);
  return '<pre tabindex="0">'+body+'</pre>';
}
function kv(key,text){return '<div class="kv"><span>'+esc(key)+'</span><b>'+esc(text)+'</b></div>'}
function logs(title,body){return body?'<details><summary>'+esc(title)+'</summary>'+code(body)+'</details>':''}
function overview(t){
  const session=state?.sessions?.[selected];
  if(selected==='plan'){
    return '<p>'+esc(model()?'The selected model ranks source files and selects refactoring tasks. In auto mode it also recommends a worker count.':'The planner identifies repetitive code and selects independent tasks.')+'</p>'+
      kv('Planner',model()||'Offline')+kv('Snapshot',meta.repo+' · '+meta.files+' files')+
      kv('Task limit',state?.max_sandboxes || $('size').value)+
      (tasks().length?kv('Selected files',tasks().map(t=>t.path).join(', '))+kv('Parallel workers',state.workers):'');
  }
  if(selected==='SYS'){
    return '<p>'+esc(session?.message||'The integration sandbox runs the original suite, then checks every proposed edit with earlier accepted changes.')+'</p>'+
      kv('Runtime',meta.runtime)+kv('Original tests',state?.baseline||'Pending')+kv('Combined tests',state?.passed||'Pending')+
      kv('Accepted changes',state?.accepted||0)+logs('Original test output',state?.baseline_log);
  }
  if(!t)return '<p>The worker writes tests, checks them against a deliberate bug and tries a shorter implementation. You decide whether to apply the patch.</p>'+
    kv('Worker',[provider(),model()].filter(Boolean).join(' · ')||'Offline')+kv('Execution',meta.runtime)+kv('Scope',meta.scope);
  const bad=['Rejected','Blocked'].includes(t.stage);
  let info=bad?t.message:descriptions[t.stage]||t.message;
  if(bad&&/KeyError:/.test(t.message)&&t.test_code&&!t.caught_by?.length){
    const key=t.message.match(/KeyError: ([^\n]+)/)?.[1]||'a field';
    info='The deliberate bug referenced '+key+', a missing field. It caused an error instead of a failed assertion, so the file was left unchanged.';
  }else if(bad&&t.message.includes('Rejected before editing.')){
    info='The new tests could not verify a deliberate bug. No edits were made.';
  }
  const checks=[['Write tests',!!t.test_code,['Testing','Test feedback']],['Catch a bug',t.caught_by?.length,['Mutation']],['Refactor',!!t.diff,['Refactoring','Retry']],['Verify together',t.integration?.ok||t.stage==='Merged',['Integrating','Verifying']]];
  return '<p class="goal">'+esc(t.objective?.replaceAll('`',''))+'</p><div class="steps">'+checks.map(([label,ok,stages])=>'<div class="'+(ok?'checked':stages.includes(t.stage)?'current':'')+'">'+(ok?icon('check'):dot(stages.includes(t.stage)?'blue':'gray'))+label+'</div>').join('')+'</div>'+
    (bad?'<div class="failure">'+esc(String(info).split('\n')[0].slice(0,220))+'</div>': '<p>'+esc(info)+'</p>')+
    (t.after!=null?kv('Production lines',t.before+' → '+t.after+'  ('+(t.reduction>0?'−'+t.reduction:'no reduction')+')'):'')+
    (model()?kv(provider()||'Model',model()):'')+
    (bad?logs('Rejection details',t.message):'')+ (t.lesson?logs('Worker notes',t.lesson):'');
}
function renderDetails() {
  const t=state?.tasks?.[selected], session=state?.sessions?.[selected];
  const title=t?.path||(selected==='plan'?'Plan':selected==='SYS'?'Integration sandbox':'Task sandbox');
  const tabs=t?['Overview','Changes','Tests','Bug check','Log']:['Overview','Log'];
  if(!tabs.includes(tab))tab='Overview';
  update('subject',icon(t?'file':selected==='plan'?'plan':'cube')+'<h2>'+esc(title)+'</h2><div class="spacer"></div>'+
    (state?.accepted && state.status==='Complete'?'<a class="patch" download href="/changes.patch/'+encodeURIComponent(current)+'">'+icon('download')+'Download patch</a>':''));
  update('tabs',tabs.map(k=>'<button data-tab="'+k+'" aria-pressed="'+(tab===k)+'">'+k+'</button>').join(''));
  let html='';
  if(tab==='Overview')html=overview(t);
  if(tab==='Changes'){
    const diff=t.diff||t.attempts?.at(-1)?.diff;
    html='<p>'+ (t.stage==='Merged'?'Accepted into the review patch.':diff?'Candidate only. This edit has not been accepted.':done(state)?'No edit was proposed for this file.':'The diff will appear when an edit is proposed.')+'</p>'+(diff?code(diff,true):'');
  }
  if(tab==='Tests')html=(t.test_code?'<p>'+esc(t.test_path)+'</p>'+code(t.test_code):'<p>No generated tests available.</p>')+logs('Original and generated tests',t.original_tests?.log)+logs('Combined suite',t.integration?.log);
  if(tab==='Bug check')html=t.caught_by?.length?'<p><b>Deliberate bug caught</b> · '+plural(t.caught_by.length,'test')+' detected the changed behavior.</p>'+
    (t.mutation?code('- '+t.mutation.find+'\n+ '+t.mutation.replace,true):'')+code(t.caught_by.join('\n'))+logs('Failing test output',t.mutation_log):t.stage==='Rejected'&&t.test_code?'<p>The deliberate change did not produce a verified assertion failure. This file was excluded from the patch.</p>'+logs('Check output',t.message):'<p>No bug detection has been confirmed for this task.</p>';
  if(tab==='Log'){
    const entries=selected==='plan'?state?.events?.filter(e=>['Scan','Capacity','Plan','Failed'].includes(e.stage)):session?.history;
    html=(session?.sandbox_id?kv('Sandbox ID',session.sandbox_id)+kv('Daytona',state.sandboxes?.[session.sandbox_id]?.stage):'')+
      (entries||[]).map(e=>'<div class="entry"><time>'+timer(e.time)+'</time><div><b>'+esc(e.stage)+'</b> '+esc(e.message)+'</div></div>').join('')+
      (t?.attempts||[]).map((a,i)=>logs('Attempt '+(i+1),a.log)).join('')+logs('Combined suite',t?.integration?.log)+
      (t?.stage==='Rejected'?logs('Rejection details',t.message):'');
    if(!html)html='<p>Events will appear here as the run progresses.</p>';
  }
  update('details',html);
}
function renderEvents(){
  const list=state?.events||[];
  let last='';
  const out=[];
  for(const e of list){
    let who=state.tasks[e.task]?.path||'', msg=e.message, stage=e.stage;
    if(['Created','Deleted','Cleanup failed'].includes(stage)){
      const id=msg.split(' · ').at(-1), owner=state.sandboxes?.[id]?.owner;
      who=state.tasks[owner]?.path||'Integration';
      msg='Daytona · '+id.slice(0,8);
      stage=stage==='Deleted'?'Sandbox closed':stage==='Created'?'Sandbox created':stage;
    }else if(stage==='Scan')stage=provider()?provider()+' planning':'Scanning files';
    else if(stage==='Capacity') {stage='Plan ready'; msg=plural(state.workers,'parallel worker')+' · '+plural(state.max_sandboxes||meta.limit,'task')+' max';}
    else if(stage==='Plan'&&state.baseline){stage='Baseline passed';msg=state.baseline+' original tests passed';}
    else if(stage==='Complete')msg=plural(state.accepted,'change')+' accepted for review';
    else if(stage==='Rejected' && msg.includes('KeyError:'))msg='Bug check caused a missing-field error';
    else if(stage==='Test feedback')msg='Retrying test design';
    else if(stage==='Verified')msg='Worker tests passed';
    const key=e.task+stage;
    const color=['Failed','Rejected','Cleanup failed','Blocked'].includes(stage)?'red':['Merged','Complete','Baseline passed','Frozen','Verified','Sandbox closed'].includes(stage)?'green':'blue';
    const nodeId=e.task!=='SYS'?e.task:['Scan','Capacity'].includes(e.stage)?'plan':state.sandboxes?.[e.message.split(' · ').at(-1)]?.owner||'SYS';
    const body='<button class="event" data-node="'+esc(nodeId)+'" title="'+esc(e.message.slice(0,350))+'">'+dot(color)+'<span><b>'+esc(nodeStatus[stage]||stage)+'</b><small>'+esc([who,msg.split('\n')[0]].filter(Boolean).join(' · '))+'</small></span><time>'+timer(e.time)+'</time></button>';
    if(last===key)out.pop();
    out.push(body);last=key;
  }
  update('feed',out.reverse().join('')||'<p class="empty">Start a run to follow each sandbox here.</p>');
}
function render(){
  if(!selected||selected==='worker'&&tasks().length)selected=tasks().find(t=>t.stage==='Merged')?.id||tasks()[0]?.id||'worker';
  renderSummary();
  const key=JSON.stringify([state?.id,state?.status,state?.events?.length,state?.sessions,selected,tab]);
  if(previousKey!==key){
    renderMap();renderEvents();renderDetails();previousKey=key;
  }
  $('feedLabel').textContent=state&&!done(state)&&connected?'Live · latest first':'Latest first';
}
function controls(){
  $('start').disabled=!meta||submitting||newestBusy||!connected;
  if(meta)update('size',meta.task_sizes.map(n=>'<option value="'+n+'">'+(n===1?'1 task':'Up to '+n+' tasks')+'</option>').join(''));
  if(newestBusy && current===meta?.history.at(-1) && state && lastSize!==state.id) {
    $('size').value=String(state.max_sandboxes);lastSize=state.id;
  }
  $('size').disabled=$('start').disabled;
  const cloud=meta?.runtime==='Daytona';
  $('startLabel').textContent=submitting?'Starting…':newestBusy?'Running…':cloud?'Run live':'Run locally';
  update('connection',dot(connected?'green':'red')+(connected?'Connected':'Reconnecting'));
  if(!meta)return;
  $('runs').hidden=!meta.history.length;
  $('limit').hidden=meta.task_sizes.length===1;
  $('cost').textContent=cloud?'Uses credits · up to '+(Number($('size').value)+1)+' sandboxes total':'Local workspace';
  update('history',[...meta.history].reverse().map((id,i)=>'<option value="'+esc(id)+'">'+(i===0?'Latest':'Run '+(meta.history.length-i))+' · '+esc(id.slice(9,11)+':'+id.slice(11,13)+':'+id.slice(13,15))+'</option>').join(''));
  if(current)$('history').value=current;
}
async function request(path, options){
  const r=await fetch(path,{...options,signal:AbortSignal.timeout(8000)});
  if(!r.ok)throw new Error((await r.json().catch(()=>null))?.error||'Server returned '+r.status);
  return r.json();
}
async function poll(){
  const gen=++generation;
  clearTimeout(refresh);
  try{
    if(!meta||Date.now()-lastMeta>2500||!connected){
      const next=await request('/meta');
      if(gen!==generation)return;
      const pinned=location.hash.slice(1);
      if(pinned && next.history.includes(pinned))current=pinned;
      else if(!current||current===meta?.history.at(-1)||!next.history.includes(current))current=next.history.at(-1);
      meta=next;lastMeta=Date.now();
    }
    const newest=meta.history.at(-1);
    const data=current?await request('/state/'+encodeURIComponent(current)):null;
    const latest=newest===current?data:await request('/state/'+encodeURIComponent(newest));
    if(gen!==generation)return;
    if(state?.id!==data?.id){selected=null;tab='Overview';$('feed').scrollTop=0;}
    state=data;connected=true;newestBusy=!!latest&&!done(latest);
    $('repo').textContent=meta.repo;
    render();
  }catch(err){
    if(gen!==generation)return;
    connected=false;lastMeta=0;
    $('alert').hidden=false;
    $('alert').textContent='Updates paused. Retrying the local connection. '+err.message;
  }
  if(gen===generation){controls();refresh=setTimeout(poll,!connected?1500:newestBusy?500:2500);}
}
$('start').onclick=async()=>{
  if(submitting||newestBusy||!connected)return;
  submitting=true;generation++;clearTimeout(refresh);controls();
  try{
    const result=await request('/start/'+$('size').value,{method:'POST',headers:{'X-ShrinkRay':meta.token}});
    history.replaceState(null,'',location.pathname);
    current=result.id;newestBusy=true;lastMeta=0;
  }catch(err){$('alert').hidden=false;$('alert').textContent=err.message;lastMeta=0;}
  finally{submitting=false;poll();}
};
$('size').onchange=()=>{controls();if(!state)renderDetails();};
$('history').onchange=e=>{
  current=e.target.value;
  history.replaceState(null,'',current===meta.history.at(-1)?location.pathname:'#'+current);
  poll();
};
window.addEventListener('hashchange',()=>{lastMeta=0;current=null;poll();});
document.addEventListener('click',e=>{
  const b=e.target.closest('button');
  if(!b||!meta)return;
  if(b.dataset.node){
    selected=b.dataset.node;tab='Overview';render();
    if(matchMedia('(max-width: 780px)').matches)$('subject').scrollIntoView({block:'start'});
  }else if(b.dataset.tab){tab=b.dataset.tab;renderDetails();}
});
poll();
