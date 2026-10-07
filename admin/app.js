let token = ''; let state;
const el=id=>document.getElementById(id);
function message(text){el('notice').textContent=text;}
async function api(path,method='GET',body){
 const headers={'Authorization':'Bearer '+token};
 if(body){headers['Content-Type']='application/json';headers['X-Idempotency-Key']=crypto.randomUUID();}
 const response=await fetch('/api/admin/'+path,{method,headers,body:body?JSON.stringify(body):undefined,cache:'no-store'});
 const data=await response.json();
 if(!response.ok){if(response.status===401||response.status===403){el('private').hidden=true;}throw Error(data.detail||'Request failed');}
 return data;
}
function button(text,fn){const b=document.createElement('button');b.textContent=text;b.onclick=()=>run(fn);return b;}
async function refresh(){
 state=await api('state');el('private').hidden=false;el('state').textContent=JSON.stringify({configuration:state.configuration,audit_integrity:state.audit_integrity,live_execution:state.live_execution},null,2);
 const p=state.configuration.policy;el('policy').value=JSON.stringify({...p,expected_version:p.version,version:p.version+1},null,2);
 el('queue').replaceChildren();
 for(const row of state.proposals){const div=document.createElement('div');div.className='proposal';const pre=document.createElement('pre');pre.textContent=JSON.stringify(row,null,2);div.append(pre);
 if(row.status==='pending'){div.append(button('Approve proposal only',async()=>{if(!confirm('Approve this exact proposal? No funds will be moved.'))return;await api('proposals/'+row.id+'/decision','POST',{approved:true});await refresh();}),button('Reject',async()=>{await api('proposals/'+row.id+'/decision','POST',{approved:false});await refresh();}));}el('queue').append(div);}
}
async function run(fn){try{await fn();message('Completed. Live execution remains disabled.');}catch(error){message(String(error.message));}}
el('connect').onclick=()=>run(async()=>{token=el('token').value;el('token').value='';await refresh();});
el('logout').onclick=()=>{token='';el('private').hidden=true;el('token').value='';el('queue').replaceChildren();el('state').textContent='';el('audit').textContent='';el('policy').value='';message('Session cleared from memory.');};
el('refresh').onclick=()=>run(refresh);
el('freeze').onclick=()=>run(async()=>{await api('freeze','POST',{frozen:true});await refresh();});
el('resume').onclick=()=>run(async()=>{await api('freeze','POST',{frozen:false});await refresh();});
el('save').onclick=()=>run(async()=>{const p=JSON.parse(el('policy').value);if(!confirm('Approve this exact policy version?'))return;await api('policy','PUT',p);await refresh();});
el('simulate').onclick=()=>run(async()=>{await api('proposals','POST',{kind:el('kind').value,amount_minor:Number(el('amount').value),recipient:el('recipient').value,balance_minor:Number(el('balance').value),spent_minor:Number(el('spent').value),asset:'USDC',chain_id:84532});await refresh();});
el('audit-button').onclick=()=>run(async()=>{el('audit').textContent=JSON.stringify(await api('audit'),null,2);});
