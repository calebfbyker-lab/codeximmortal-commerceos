let csrf='',state=null,pending=null,offset=0;
const el=id=>document.getElementById(id);
function notice(s){el('notice').textContent=s;}
function reset(){csrf='';state=null;pending=null;for(const id of ['summary','queue','diff','audit','configuration'])el(id).replaceChildren();}
async function api(path,method='GET',body){
 const headers={};if(body){headers['Content-Type']='application/json';headers['X-CSRF-Token']=csrf;headers['X-Idempotency-Key']=crypto.randomUUID();}
 const r=await fetch(path,{method,headers,body:body?JSON.stringify(body):undefined,credentials:'same-origin',cache:'no-store'});
 if(r.status===401){reset();location.assign('/login');throw Error('Session expired');}
 const data=await r.json();if(!r.ok)throw Error(data.detail||'Request failed');return data;
}
async function run(fn){try{await fn();notice('Updated. Live financial execution disabled.');}catch(e){notice(e.message);}}
function btn(text,fn){const b=document.createElement('button');b.textContent=text;b.onclick=()=>run(fn);return b;}
function list(value){return value.split(/[,\n]/).map(x=>x.trim()).filter(Boolean);}
async function refresh(){
 state=await api('/api/admin/state');const p=state.configuration.policy;
 el('summary').textContent=JSON.stringify({policy_version:p.version,simulator_frozen:state.configuration.frozen,audit_integrity:state.audit_integrity,live_execution:false},null,2);
 el('enabled').checked=p.automation_enabled;el('cap').value=p.per_transaction_minor;el('daily').value=p.daily_minor;el('reserve').value=p.reserve_minor;
 el('recipients').value=p.recipients.join('\n');el('assets').value=p.assets.join(',');el('chains').value=p.chains.join(',');
 pending=null;el('save').hidden=true;el('diff').textContent='';el('queue').replaceChildren();
 for(const row of state.proposals){const div=document.createElement('div');div.className='proposal';const pre=document.createElement('pre');pre.textContent=JSON.stringify(row,null,2);div.append(pre);
 if(row.status==='pending')for(const approved of [true,false])div.append(btn(approved?'Approve, do not execute':'Reject',async()=>{if(!confirm((approved?'Approve':'Reject')+' this exact proposal?\n'+row.request))return;await api('/api/admin/proposals/'+row.id+'/decision','POST',{approved});await refresh();}));
 el('queue').append(div);}
 el('configuration').textContent=JSON.stringify(await api('/api/admin/setup'),null,2);
}
el('refresh').onclick=()=>run(refresh);
el('freeze').onclick=()=>run(async()=>{await api('/api/admin/freeze','POST',{frozen:true});await refresh();});
el('resume').onclick=()=>run(async()=>{if(!confirm('Resume local simulator only?'))return;await api('/api/admin/freeze','POST',{frozen:false});await refresh();});
el('policy-form').onsubmit=e=>{e.preventDefault();run(async()=>{
 const p=state.configuration.policy;
 pending={version:p.version+1,expected_version:p.version,automation_enabled:el('enabled').checked,per_transaction_minor:Number(el('cap').value),daily_minor:Number(el('daily').value),reserve_minor:Number(el('reserve').value),recipients:list(el('recipients').value),assets:list(el('assets').value),chains:list(el('chains').value).map(Number)};
 for(const n of [pending.per_transaction_minor,pending.daily_minor,pending.reserve_minor,...pending.chains])if(!Number.isSafeInteger(n)||n<0)throw Error('Use nonnegative safe integers');
 if(pending.per_transaction_minor>pending.daily_minor||!pending.assets.length||!pending.chains.length)throw Error('Invalid caps or empty asset/chain scope');
 el('diff').textContent=JSON.stringify({before:p,after:pending},null,2);el('save').hidden=false;
 });};
el('save').onclick=()=>run(async()=>{if(!pending||!confirm('Approve the reviewed policy version?'))return;await api('/api/admin/policy','PUT',pending);await refresh();});
async function audit(){el('audit').textContent=JSON.stringify(await api('/api/admin/audit?limit=50&offset='+offset),null,2);}
el('load-audit').onclick=()=>run(async()=>{offset=0;await audit();});el('next-audit').onclick=()=>run(async()=>{offset+=50;await audit();});
el('logout').onclick=()=>run(async()=>{const r=await fetch('/auth/logout',{method:'POST',credentials:'same-origin',headers:{'X-CSRF-Token':csrf}});if(!r.ok)throw Error('Logout failed');reset();location.assign('/login');});
run(async()=>{const session=await api('/auth/me');csrf=session.csrf_token;await refresh();});
