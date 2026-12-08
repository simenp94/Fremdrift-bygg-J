// Frittstående lagring: erstatter Claude-plattformen med Supabase (RPC-funksjoner som krever prosjektkode).
(function(){
  const C=window.FREMDRIFT_CONFIG||{};
  const LS='fremdriftJ.kode';
  let code=null;try{code=localStorage.getItem(LS)}catch(e){}
  const rpc=async(fn,args)=>{
    const base=String(C.supabaseUrl||'').trim().replace(/\/+$/,'').replace(/\/rest\/v1$/,''),key=String(C.supabaseAnonKey||'').trim(),h={'Content-Type':'application/json',apikey:key};if(/^eyJ/.test(key))h.Authorization='Bearer '+key;
    const r=await fetch(base+'/rest/v1/rpc/'+fn,{method:'POST',headers:h,body:JSON.stringify(args)});
    if(!r.ok){const t=await r.text().catch(()=>'');const e=new Error(t);e.code=/feil kode/i.test(t)?'bad_code':'unavailable';throw e}
    const t=await r.text();return t?JSON.parse(t):null};
  // --- kode-dialog
  function askCode(msg){return new Promise(res=>{
    let d=document.getElementById('kodeDlg');
    if(!d){d=document.createElement('div');d.id='kodeDlg';d.innerHTML='<div class="kd"><h3>Prosjektkode</h3><p id="kdMsg"></p><form id="kdF"><input id="kdIn" class="in" autocomplete="off" placeholder="Skriv koden du har fått" required><div class="acts"><button class="save" type="submit">Åpne</button></div></form></div>';document.body.appendChild(d)}
    document.getElementById('kdMsg').textContent=msg||'Skriv inn prosjektkoden for å registrere fremdrift.';d.style.display='flex';
    const f=document.getElementById('kdF');f.onsubmit=e=>{e.preventDefault();const v=document.getElementById('kdIn').value.trim();if(!v)return;d.style.display='none';res(v)};
    setTimeout(()=>document.getElementById('kdIn').focus(),50)})}
  async function ensureCode(msg){
    for(;;){if(!code||msg)code=await askCode(msg);
      try{const ok=await rpc('fr_check',{p_code:code});if(ok===true){try{localStorage.setItem(LS,code)}catch(e){}return}msg='Feil kode. Prøv igjen.'}
      catch(e){msg='Får ikke kontakt med databasen. Sjekk nett og prøv igjen.'}}
  }
  // --- db med samme grensesnitt som appen bruker
  const cache={reg:new Map(),obj:new Map()},subs={reg:new Set(),obj:new Set()};let since=null,polling=null,ready=null;
  const snap=col=>({docs:[...cache[col]].map(([id,d])=>({id,exists:true,data:()=>d})),metadata:{fromCache:false,hasPendingWrites:false}});
  const emit=()=>{for(const col of ['reg','obj'])for(const s of subs[col])try{s.next(snap(col))}catch(e){console.error(e)}};
  async function poll(){
    try{const rows=await rpc('fr_list',{p_code:code,p_since:since?new Date(Date.parse(since)-60000).toISOString():null})||[];
      for(const r of rows){if(!cache[r.col])continue;if(r.data==null)cache[r.col].delete(r.id);else cache[r.col].set(r.id,r.data);if(!since||Date.parse(r.updated_at)>Date.parse(since))since=r.updated_at}
      emit()}
    catch(e){if(e.code==='bad_code'){code=null;await ensureCode('Prosjektkoden er endret. Skriv inn ny kode.');return poll()}}
  }
  function start(){if(polling)return;polling=setInterval(()=>{if(document.visibilityState==='visible')poll()},15000);document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible')poll()})}
  const split=p=>{const i=p.indexOf('/');return[p.slice(0,i),p.slice(i+1)]};
  const write=async(path,data)=>{await ready;const[col,id]=split(path);
    try{await rpc('fr_save',{p_code:code,p_col:col,p_id:id,p_data:data})}catch(e){const x=new Error(e.message);x.code=e.code==='bad_code'?'invalid_argument':'unavailable';throw x}
    if(data==null)cache[col].delete(id);else cache[col].set(id,data);poll()};
  const db={
    collection(col){return{onSnapshot(next,error){const h={next,error};subs[col].add(h);ready.then(()=>{start();poll()});return()=>subs[col].delete(h)}}},
    doc(path){return{set:d=>write(path,d),delete:()=>write(path,null)}}
  };
  const downloads={async save({filename,data}){const ext=(filename.split('.').pop()||'').toLowerCase(),b=new Blob([data],{type:{pdf:'application/pdf',csv:'text/csv;charset=utf-8'}[ext]||'application/octet-stream'}),a=document.createElement('a');a.href=URL.createObjectURL(b);a.download=filename;document.body.appendChild(a);a.click();setTimeout(()=>{URL.revokeObjectURL(a.href);a.remove()},1000)}};
  window.claude={use:async name=>{
    if(name==='db'){if(!C.supabaseUrl||/DITT-PROSJEKT/.test(C.supabaseUrl))return null;ready=ready||ensureCode();await ready;return db}
    if(name==='downloads')return downloads;
    return null}};
})();
