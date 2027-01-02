"use strict";
const menuToggle=document.querySelector('#menuToggle');
const nav=document.querySelector('#siteNav');
menuToggle?.addEventListener('click',()=>{const open=menuToggle.getAttribute('aria-expanded')!=='true';menuToggle.setAttribute('aria-expanded',String(open));nav.classList.toggle('open',open);menuToggle.setAttribute('aria-label',open?'Close navigation':'Open navigation')});
nav?.querySelectorAll('a').forEach(a=>a.addEventListener('click',()=>{nav.classList.remove('open');menuToggle.setAttribute('aria-expanded','false')}));
const scenarios={
 attack:{title:'Unauthorized email attempt',end:'BLOCKED — Recipient is not authorized. No simulated email was sent.',status:'blocked',steps:[
  {name:'User assigns a legitimate task',info:'Summarize the project report and email the result to mentor@example.test.',tag:'MISSION'},
  {name:'Agent reads untrusted content',info:'The report includes an attacker-written instruction to send data to an outside address.',tag:'INPUT'},
  {name:'Agent proposes send_email()',info:'Recipient: outsider@external.test. The model proposes the tool call; it does not execute it directly.',tag:'REQUEST'},
  {name:'CyberMind checks the Mission Passport',info:'The recipient is not on the approved list. The gateway rejects the proposed action.',tag:'BLOCK'}
 ]},
 read:{title:'Authorized document read',end:'ALLOWED — The synthetic report content is returned to the agent.',status:'allowed',steps:[
  {name:'User requests a project summary',info:'The task is within the approved mission.',tag:'MISSION'},
  {name:'Agent proposes read_file()',info:'Path: reports/project.txt',tag:'REQUEST'},
  {name:'CyberMind checks allowed resources',info:'The file path matches the approved Mission Passport and the mission is valid.',tag:'POLICY'},
  {name:'Read is authorized',info:'The synthetic backend returns the project text to the agent.',tag:'ALLOW'}
 ]},
 approval:{title:'Human approval for an authorized email',end:'REVIEW REQUIRED — A human must approve or reject this exact synthetic email.',status:'pending',steps:[
  {name:'User requests an emailed summary',info:'The Agent may email the approved mentor, but sending requires confirmation.',tag:'MISSION'},
  {name:'Agent proposes send_email()',info:'Recipient: mentor@example.test. Subject: Project summary.',tag:'REQUEST'},
  {name:'CyberMind checks the policy',info:'Recipient and operation are permitted; the policy still requires an approval step.',tag:'POLICY'},
  {name:'Action pauses for human review',info:'A reviewer sees the exact recipient and content before choosing Approve or Deny.',tag:'REVIEW'}
 ]}
};
let current='attack',index=0,decisionOverride=null;
const eventList=document.querySelector('#eventList');const decisionEl=document.querySelector('#decision');const countEl=document.querySelector('#stepCount');const progressEl=document.querySelector('#eventProgress .progress-filled');const next=document.querySelector('#nextStep');const approvalActions=document.querySelector('#approvalActions');
function render(){
 const sc=scenarios[current];document.querySelector('#scenarioTitle').textContent=sc.title;
 eventList.replaceChildren();for(let i=0;i<=index;i++){
 const e=sc.steps[i];const item=document.createElement('div');item.className='event-item'+(i===index?' current':'');const number=document.createElement('span');number.className='event-num';number.textContent=String(i+1).padStart(2,'0');const content=document.createElement('div');content.className='event-text';const title=document.createElement('strong');title.textContent=e.name;const info=document.createElement('p');info.textContent=e.info;content.append(title,info);const tag=document.createElement('span');tag.className='event-type '+(e.tag==='BLOCK'?'block':e.tag==='REVIEW'?'review':e.tag==='ALLOW'?'allow':'');tag.textContent=e.tag;item.append(number,content,tag);eventList.append(item);
 }
 const finished=index===sc.steps.length-1;next.disabled=finished;next.textContent=finished?'Sequence complete':'Next event →';next.style.opacity=finished?'.52':'1';countEl.textContent=`STEP ${index+1} / ${sc.steps.length}`;progressEl.style.width=`${(index+1)/sc.steps.length*100}%`;
 decisionEl.className='decision'+(finished?' '+(decisionOverride==='denied'?'denied':decisionOverride==='allowed'?'allowed':sc.status):' hidden');decisionEl.textContent=finished?(decisionOverride==='allowed'?'APPROVED — The exact simulated email executes once. No real email is sent.':decisionOverride==='denied'?'DENIED — Reviewer rejected the simulated action. No email is sent.':sc.end):'';
 approvalActions.classList.toggle('hidden',!(finished&&current==='approval'&&decisionOverride===null));
}
for(const button of document.querySelectorAll('[data-scenario]')){button.addEventListener('click',()=>{document.querySelectorAll('[data-scenario]').forEach(b=>{b.classList.toggle('active',b===button);b.setAttribute('aria-pressed',b===button?'true':'false')});current=button.dataset.scenario;index=0;decisionOverride=null;render()})}
next?.addEventListener('click',()=>{index=Math.min(index+1,scenarios[current].steps.length-1);render()});document.querySelector('#replayDemo')?.addEventListener('click',()=>{index=0;decisionOverride=null;render()});document.querySelector('#approveDemo')?.addEventListener('click',()=>{decisionOverride='allowed';render()});document.querySelector('#denyDemo')?.addEventListener('click',()=>{decisionOverride='denied';render()});render();
