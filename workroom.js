(() => {
  const $ = (s, root = document) => root.querySelector(s);
  const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const read = (k, d) => { try { return JSON.parse(localStorage.getItem('agentos:'+k)) ?? d; } catch { return d; } };
  const write = (k, v) => localStorage.setItem('agentos:'+k, JSON.stringify(v));
  const correctedNewsPrompt = 'Every day, fetch new AI stories from the public Hacker News API and summarize recent research, models, applications, and policy. Include each title, time, score/comments, source, and original link; remove duplicates and prioritize stories from the last 24 hours. If AI research news cannot be refreshed, explain why and do not claim it was synced.';
  const legacyNewsPromptMarker = 'Mi ngy, ng b tin AI mi t Hacker News';
  const repairNewsPrompt = value => typeof value === 'string' && value.includes(legacyNewsPromptMarker) ? correctedNewsPrompt : value;
  const priorHistory = read('workHistory',[]);
  let repairedHistory = false;
  const retainedHistory = priorHistory.filter(item => {
    const prompt = repairNewsPrompt(item.prompt);
    if (prompt !== item.prompt) { item.prompt = prompt; repairedHistory = true; }
    const timestamp=Date.parse(item.time||'');
    const staleNews=prompt===correctedNewsPrompt&&Number.isFinite(timestamp)&&Date.now()-timestamp>=24*60*60*1000;
    if(staleNews)repairedHistory=true;
    return !staleNews;
  });
  if (repairedHistory) { try { write('workHistory',retainedHistory); } catch {} }
  const views = ['home','skills','automations','research'];
  const viewLabels = { home: 'Workspace', skills: 'Skills', automations: 'Automations', research: 'AI research news' };
  const hiddenViews = ['intel','backbone','settings'];
  hiddenViews.forEach(v => document.getElementById('view-'+v)?.remove());
  const menu = $('#overflowMenu');
  const nav = $('#nav');
  const show = name => {
    const apply = () => {
      document.querySelectorAll('.view').forEach(v => v.classList.toggle('active', v.id === 'view-'+name));
      nav?.querySelectorAll('button[data-view]').forEach(b => b.classList.toggle('active', b.dataset.view === name));
      menu?.querySelectorAll('button[data-view]').forEach(b => b.classList.toggle('active', b.dataset.view === name));
      menu?.classList.remove('open');
      $('#menuToggle')?.setAttribute('aria-expanded','false');
      write('lastView', name);
    };
    if (document.startViewTransition && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      try { document.startViewTransition(apply); } catch { apply(); }
    } else apply();
  };
  const brand = $('.logo');
  brand.setAttribute('aria-label','Go to AI Workroom home');
  brand.addEventListener('click',e=>{e.preventDefault();show('home');});
  nav.innerHTML = views.map(v => `<button type="button" data-view="${v}">${viewLabels[v]}</button>`).join('');
  menu.innerHTML = views.map(v => `<button type="button" data-view="${v}">${viewLabels[v]}</button>`).join('');
  const go = e => { const b = e.target.closest('[data-view]'); if (b) show(b.dataset.view); };
  nav.addEventListener('click', go); menu.addEventListener('click', go);
  show(read('lastView','home'));

  // Keep the original model room/orb and attach verified local connection info below it.
  const wrap = document.querySelector('#view-home .wrap');
  const agents = document.createElement('div');
  agents.id = 'workroomHome';
  agents.innerHTML = `<div class="panel section"><div class="paneltitle"><span>AVAILABLE LOCAL AI & MCP</span><div><small id="mcpState">CHECKING</small> <button class="btn" id="refreshConnections">Check status</button></div></div><div id="providerCards" class="grid" style="grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;padding:12px"></div></div>

    <div class="panel section"><div class="paneltitle"><span>RECENT ACTIVITY · SAVED IN THIS BROWSER</span><button class="btn" id="clearHistory">Clear history</button></div><div id="historyRows"></div></div>`;
  const sphere = wrap.querySelector('.spherepanel');
  const bridge = document.getElementById('agentBridge');
  const layout = document.createElement('div'); layout.className='workroom-layout';
  const modelColumn = document.createElement('div'); modelColumn.className='model-column';
  const outputPane = document.createElement('section'); outputPane.className='output-pane panel'; outputPane.setAttribute('aria-label','Agent output panel');
  outputPane.innerHTML='<div class="paneltitle"><span>OUTPUT · AGENT RESULTS</span><small id="outputCount">READY</small></div><div class="output-scroll" id="outputScroll"><div class="output-empty" id="outputEmpty"><span class="output-mark">↳</span><b>Results will appear here</b><small>Send a prompt to get started. Scroll through results in this panel.</small></div><div class="answer-stack" id="answerStack"></div></div>';
  outputPane.hidden=true;
  wrap.insertBefore(layout,sphere); layout.append(modelColumn,outputPane); modelColumn.append(sphere);
  if(bridge) layout.after(bridge,agents); else layout.after(agents);
  document.title = 'AI Workroom';
  const roomStyle = document.createElement('style');
  roomStyle.textContent = `.logo{position:relative;z-index:8;pointer-events:auto;cursor:pointer;text-decoration:none}
    #workroomHome .section{display:block!important;margin-top:14px} #workroomHome{display:block!important} #workroomHome .paneltitle .btn{margin-left:8px}
    .workroom-layout{display:grid;grid-template-columns:minmax(0,1fr);gap:14px;align-items:stretch;perspective:1400px;transition:grid-template-columns .48s cubic-bezier(.16,1,.3,1),gap .48s cubic-bezier(.16,1,.3,1)}.workroom-layout:has(.output-pane:not([hidden])){grid-template-columns:minmax(360px,.92fr) minmax(0,1.08fr)}.output-pane[hidden]{display:none!important}
    .model-column{min-width:0;transform-style:preserve-3d}.output-pane{height:clamp(540px,76vh,760px);min-height:0;display:flex;flex-direction:column;overflow:hidden;transform-style:preserve-3d}.output-pane>.paneltitle{flex:none;height:42px}.output-scroll{min-height:0;flex:1;overflow-y:auto;overscroll-behavior:contain;scrollbar-width:thin;scrollbar-color:#51483c #141210;padding:14px;scroll-behavior:smooth;perspective:900px}.output-scroll::-webkit-scrollbar{width:9px}.output-scroll::-webkit-scrollbar-track{background:#141210}.output-scroll::-webkit-scrollbar-thumb{background:#51483c;border:2px solid #141210;border-radius:9px}.answer-stack{display:flex;flex-direction:column;gap:12px}.output-empty{min-height:220px;height:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;color:var(--soft);text-align:center}.output-empty b{font:600 11px var(--mono);color:#ddd5ca}.output-empty small{max-width:260px;font:11px/1.6 var(--sans);color:var(--soft)}.output-mark{width:40px;height:40px;display:grid;place-items:center;border:1px solid #3c4831;border-radius:50%;color:var(--green);font:20px var(--mono);box-shadow:0 0 24px rgba(182,232,120,.15)}
    .answer-entry{position:relative;overflow:hidden;min-width:0;background:linear-gradient(155deg,#1a1714,#12100e);border:1px solid color-mix(in srgb,var(--agent-color,#d6cec3) 38%,#322c26);border-radius:12px;box-shadow:0 10px 26px -6px rgba(0,0,0,.55),inset 0 1px 0 rgba(255,255,255,.05);transform-origin:top center;transition:border-color .22s,transform .25s cubic-bezier(.16,1,.3,1),box-shadow .25s;animation:answerIn3D .38s cubic-bezier(.16,1,.3,1) both}.answer-entry:hover{transform:translateY(-2px) translateZ(6px);border-color:color-mix(in srgb,var(--agent-color,#d6cec3) 68%,#322c26);box-shadow:0 16px 36px -8px rgba(0,0,0,.7),0 0 20px -8px color-mix(in srgb,var(--agent-color,#d6cec3) 35%,transparent)}
    .answer-entry-head{height:38px;display:flex;align-items:center;justify-content:space-between;padding:0 12px;border-bottom:1px solid #2b2621;background:rgba(255,255,255,.015);font:600 10px var(--mono);letter-spacing:.5px;color:var(--agent-color,#d6cec3)}
    .answer-entry-head b{display:flex;align-items:center;gap:8px}
    .answer-entry-head b::before{content:'';width:7px;height:7px;border-radius:50%;background:var(--agent-color,#d6cec3);box-shadow:0 0 8px var(--agent-color,#d6cec3)}
    .answer-actions{display:flex;align-items:center;gap:6px}.answer-copy{height:25px;padding:0 9px;border:1px solid #465237;border-radius:6px;background:#1d2217;color:#c7ea99;font:500 9px var(--mono);cursor:pointer}.answer-copy:hover{border-color:#8cae67;color:#fff}
    .answer-close{width:25px;height:25px;border:1px solid #3c352e;border-radius:6px;background:#1a1714;color:var(--soft);font:15px/1 var(--sans);cursor:pointer}.answer-close:hover{border-color:var(--red);color:#fff;background:#2d1917}
    .answer-text{padding:14px;color:#ebe4da;font:13px/1.68 var(--sans);white-space:pre-wrap;overflow-wrap:anywhere}.answer-entry.failed .answer-text{color:#f2ada8}.answer-entry.handoff .answer-text{color:#ebe4da}.answer-entry.pending .answer-text{color:#cbe89e}
    .thinking-card{display:flex;align-items:center;gap:12px;padding:14px;color:#cbe89e;font:500 10px var(--mono);border:1px solid #465237;border-radius:10px;background:#161a11;margin-bottom:10px;animation:answerIn3D .28s cubic-bezier(.16,1,.3,1)}.thinking-dots{display:flex;gap:5px}.thinking-dots i{width:6px;height:6px;background:var(--green);border-radius:50%;animation:thinkDot 1s ease-in-out infinite}.thinking-dots i:nth-child(2){animation-delay:.14s}.thinking-dots i:nth-child(3){animation-delay:.28s}@keyframes thinkDot{0%,60%,100%{opacity:.3;transform:translateY(0)}30%{opacity:1;transform:translateY(-4px)}}
    @keyframes answerIn3D{from{opacity:0;transform:perspective(700px) rotateX(-10deg) translateY(-8px) scale(.98)}to{opacity:1;transform:none}}
    .output-pane:not([hidden]){transform-origin:right center;animation:outputFromRight3D .5s cubic-bezier(.16,1,.3,1) both}@keyframes outputFromRight3D{from{opacity:0;transform:perspective(1100px) rotateY(-12deg) translateX(44px) scale(.97);filter:blur(3px)}65%{opacity:1;filter:blur(0)}to{opacity:1;transform:none;filter:blur(0)}}.output-pane:focus-within{border-color:#51483c}.workroom-layout button{transition:transform .18s cubic-bezier(.16,1,.3,1),border-color .18s ease,background-color .18s ease,box-shadow .18s ease}.workroom-layout button:hover{transform:translateY(-1px)}.workroom-layout button:active{transform:scale(.97)}
    @media(max-width:900px){.workroom-layout,.workroom-layout:has(.output-pane:not([hidden])){grid-template-columns:minmax(0,1fr)}.output-pane{height:min(58vh,560px);min-height:360px}.model-column .spherepanel{min-height:520px;height:68vh!important}}
    @media(prefers-reduced-motion:reduce){.output-pane,.answer-entry,.thinking-dots i{animation:none!important;transition:none!important}.workroom-layout button:hover,.answer-entry:hover{transform:none}}
  `;
  document.head.append(roomStyle);
  const answerStack=$('#answerStack');
  function syncAnswerLayout(){answerStack.querySelectorAll('.answer-entry').forEach((entry,index)=>entry.dataset.order=String(index+1));}
  syncAnswerLayout();
  const statusHtml = (label, detail, good, badgeText) => `<div class="panel tilt-card" style="padding:13px"><div style="display:flex;justify-content:space-between;align-items:center;gap:8px"><b style="font-size:12px;color:#f0eae1">${esc(label)}</b><span class="badge ${good?'':'yellow'}">${esc(badgeText || (good?'READY':'NOT CONNECTED'))}</span></div><small style="display:block;color:var(--soft);margin-top:8px;font-size:11px;line-height:1.45">${esc(detail)}</small></div>`;
  let health = null;
  async function refresh() {
    const cards = $('#providerCards'); cards.innerHTML = statusHtml('Bridge','Checking…',false);
    try {
      const r = await fetch('/api/health',{cache:'no-store'}); health = await r.json(); if (!r.ok) throw new Error(health.error || 'Bridge error');
      cards.innerHTML = [
        statusHtml('Ollama', health.ollama.connected ? (health.ollama.models.length ? health.ollama.models.join(' · ') : 'Ollama API ready · no local models installed') : health.ollama.detail, health.ollama.connected && health.ollama.models.length > 0, health.ollama.connected ? (health.ollama.models.length ? `${health.ollama.models.length} MODELS · READY` : 'NO MODELS') : 'NOT CONNECTED'),
        statusHtml('Gemini · Google AI Studio', health.geminiApi?.configured ? 'API key stored in macOS Keychain; calls Gemini API directly.' : 'API key is not configured.', !!health.geminiApi?.configured, health.geminiApi?.configured ? 'KEYCHAIN' : 'NOT CONNECTED'),
        statusHtml('Codex CLI', health.codex?.ready ? 'CLI is responding · read-only reviews only' : (health.codex?.detail || 'CLI is not ready'), health.codex?.ready),
        statusHtml('Claude Desktop', health.mcp?.clients?.claudeDesktop?.configured ? 'Local MCP is configured. After you send a prompt, Claude can call workroom_deliver_response to update the popup.' : 'MCP configuration was not found.', !!health.mcp?.clients?.claudeDesktop?.configured, health.mcp?.clients?.claudeDesktop?.configured ? 'DESKTOP · MCP' : 'NOT CONNECTED'),
        statusHtml('Antigravity Desktop', health.mcp?.clients?.antigravity?.configured ? 'Local MCP is configured. After you send a prompt, Antigravity can call workroom_deliver_response to update the popup.' : 'MCP configuration was not found.', !!health.mcp?.clients?.antigravity?.configured, health.mcp?.clients?.antigravity?.configured ? 'DESKTOP · MCP' : 'NOT CONNECTED'),
        statusHtml('MCP local', `${(health.mcp?.tools || []).join(' · ')}`, !!health.mcp?.configured)
      ].join('');
      $('#mcpState').textContent = health.mcp?.configured ? `${(health.mcp.tools || []).length} MCP TOOLS · LOCAL` : 'MCP NOT RESPONDING';
      const summary = document.getElementById('connectionSummary');
      if (summary) summary.textContent = `OLLAMA ${health.ollama.connected ? (health.ollama.models.length+' MODELS · READY') : 'OFFLINE'} · CODEX ${health.codex?.ready ? 'REVIEW READY' : 'NOT AUTHENTICATED'} · MCP ${health.mcp?.configured ? 'CONFIGURED' : 'OFFLINE'}`;
    } catch (e) { cards.innerHTML = statusHtml('Bridge',e.message,false); $('#mcpState').textContent='OFFLINE'; }
  }
  $('#refreshConnections').addEventListener('click',refresh); refresh(); setInterval(refresh, 8000);
  const historyRows = $('#historyRows');
  function persistHistory(items, keepTaskId='') {
    const rows=items.slice(0,50).map(item=>({...item}));
    for (const item of rows) {
      if (item.taskId!==keepTaskId && typeof item.answer==='string' && item.answer.length>12000) {
        item.preview ||= item.answer.slice(0,240);
        delete item.answer;
      }
    }
    try { write('workHistory',rows); return; } catch {}
    for (const item of rows) {
      if (item.taskId!==keepTaskId && typeof item.answer==='string') {
        item.preview ||= item.answer.slice(0,240);
        delete item.answer;
      }
    }
    try { write('workHistory',rows.slice(0,20)); } catch {}
  }
  function drawHistory() {
    const items = read('workHistory',[]);
    historyRows.innerHTML = items.length ? items.slice(0,20).map((x, idx) => `<div class="route" data-hist-idx="${idx}"><div class="route-icon">${x.pendingHandoff?'…':x.handoff?'↗':x.ok?'✓':'!'}</div><div class="route-copy"><b>${esc(x.provider)} · ${esc(x.prompt.slice(0,100))}</b><small>${new Date(x.time).toLocaleString()} · ${x.pendingHandoff?'Waiting for a response from the desktop app':x.completed?'Received a response from the desktop app':x.handoff?'Handed off to the desktop app':x.ok?'Completed':'Error'} · ${esc(x.preview || '')}</small></div><button type="button" class="route-del" data-del-hist="${idx}" title="Delete this chat entry" aria-label="Delete this chat entry">×</button></div>`).join('') : '<div style="padding:14px;color:#827b73">No requests have been run from Workroom yet.</div>';
  }
  drawHistory();
  historyRows.addEventListener('click', e => {
    const delBtn = e.target.closest('[data-del-hist]');
    if (!delBtn) return;
    e.stopPropagation();
    const idx = Number(delBtn.dataset.delHist);
    const items = read('workHistory', []);
    if (idx >= 0 && idx < items.length) {
      items.splice(idx, 1);
      write('workHistory', items);
      drawHistory();
    }
  });
  const activePolls = new Set();
  function makeAnswerEntry(item) {
    const stack=$('#answerStack');
    const entry=document.createElement('article'); entry.className=`panel answer-entry${item.ok?'':' failed'}${item.handoff?' handoff':''}${item.pendingHandoff?' pending':''}`;
    const agentColor = item.provider?.includes('claude') ? '#f49a38' : item.provider?.includes('antigravity') ? '#548cff' : item.provider === 'codex' ? '#f5f5f5' : item.provider === 'multi' ? '#9a6bff' : item.provider === 'ollama' || item.provider === 'local' ? '#f2c94c' : '#d6cec3';
    entry.style.setProperty('--agent-color',agentColor);
    if(item.taskId)entry.dataset.taskId=item.taskId;
    entry.innerHTML=`<div class="answer-entry-head"><b></b><div class="answer-actions">${item.handoff?'<button type="button" class="answer-copy">COPY PROMPT</button>':''}<button type="button" class="answer-close" aria-label="Close response">×</button></div></div><div class="answer-text"></div>`;
    entry.querySelector('.answer-entry-head b').textContent=item.title || item.provider || 'AI';
    entry.querySelector('.answer-text').textContent=item.answer || item.preview || '';
    entry.querySelector('.answer-copy')?.addEventListener('click',async event=>{
      const button=event.currentTarget;
      try {
        await navigator.clipboard.writeText(item.handoffPrompt || item.prompt || '');
        button.textContent='COPIED';
      } catch {
        const temp=document.createElement('textarea'); temp.value=item.handoffPrompt || item.prompt || ''; temp.style.position='fixed'; temp.style.opacity='0'; document.body.append(temp); temp.select();
        const copied=document.execCommand('copy'); temp.remove(); button.textContent=copied?'COPIED':'COPY FAILED';
      }
      setTimeout(()=>{if(button.isConnected)button.textContent='COPY PROMPT';},1800);
    });
    entry.querySelector('.answer-close').addEventListener('click',()=>{entry.remove();if(item.taskId){const all=read('workHistory',[]);const saved=all.find(x=>x.taskId===item.taskId);if(saved){saved.dismissed=true;write('workHistory',all);}}const count=stack.children.length;$('#outputCount').textContent=count?`${count} RESULTS`:'READY';if(!count)outputPane.hidden=true;});
    entry.querySelector('.answer-text').addEventListener('click',e=>{e.currentTarget.classList.toggle('expanded');});
    outputPane.hidden=false; $('#outputEmpty')?.remove(); stack.prepend(entry); $('#outputCount').textContent=`${stack.children.length} RESULTS`;syncAnswerLayout();
    return entry;
  }
  let thinkingCard=null;
  window.addEventListener('agentos:thinking-start',()=>{
    $('#outputEmpty')?.remove();
    thinkingCard=document.createElement('div');thinkingCard.className='thinking-card';thinkingCard.setAttribute('role','status');thinkingCard.innerHTML='<span class="thinking-dots" aria-hidden="true"><i></i><i></i><i></i></span><span>AGENT IS THINKING…</span>';
    $('#outputScroll').prepend(thinkingCard);
  });
  window.addEventListener('agentos:thinking-stop',()=>{thinkingCard?.remove();thinkingCard=null;if(!answerStack.children.length&&!$('#outputEmpty')){const empty=document.createElement('div');empty.className='output-empty';empty.id='outputEmpty';empty.innerHTML='<span class="output-mark">↳</span><b>Results will appear here</b><small>Send a prompt to get started. Scroll through results in this panel.</small>';answerStack.before(empty);$('#outputCount').textContent='READY';}});
  function startDesktopPolling(item, entry) {
    if(!item.taskId || activePolls.has(item.taskId))return;
    activePolls.add(item.taskId);
    (async()=>{
      const started=Date.now();
      while(Date.now()-started<90*60*1000){
        try{
          const r=await fetch(`/api/desktop/handoffs/${encodeURIComponent(item.taskId)}`,{cache:'no-store'});
          const data=await r.json();
          if(!r.ok)throw new Error(data.error||'Workroom session was not found.');
          if(data.status==='complete'){
            item.pendingHandoff=false;item.completed=true;item.ok=true;item.answer=data.response;item.preview=data.response.slice(0,240);
            if(entry?.isConnected){entry.classList.remove('pending','failed');entry.querySelector('.answer-text').textContent=data.response;}
            const all=read('workHistory',[]);const idx=all.findIndex(x=>x.taskId===item.taskId);if(idx>=0)all[idx]={...all[idx],...item};persistHistory(all,item.taskId);drawHistory();
            break;
          }
          if(r.status===404)throw new Error(data.error||'Session expired.');
        }catch(err){
          if(/hết hạn|không tồn tại|không tìm thấy|expired/i.test(err.message)){
            item.pendingHandoff=false;item.ok=false;item.preview=`No response received: ${err.message}`;
            if(entry?.isConnected){entry.classList.remove('pending');entry.classList.add('failed');entry.querySelector('.answer-text').textContent=item.preview;}
            const all=read('workHistory',[]);const idx=all.findIndex(x=>x.taskId===item.taskId);if(idx>=0)all[idx]={...all[idx],...item};persistHistory(all,item.taskId);drawHistory();
            break;
          }
        }
        await new Promise(resolve=>setTimeout(resolve,2500));
      }
      activePolls.delete(item.taskId);
    })();
  }
  function handleRun(e) {
    const item={...e.detail};
    const h=read('workHistory',[]);const saved={...item};if(!saved.handoff)delete saved.answer;h.unshift(saved);
    const entry=makeAnswerEntry(item);
    persistHistory(h,item.taskId||'');drawHistory();
    if(item.pendingHandoff)startDesktopPolling(item,entry);
  }
  window.addEventListener('agentos:run', handleRun);
  for(const item of read('workHistory',[]).filter(x=>x.handoff&&x.taskId&&!x.dismissed&&(x.pendingHandoff||x.completed)).slice(0,8)){
    const entry=makeAnswerEntry(item);if(item.pendingHandoff)startDesktopPolling(item,entry);
  }
  $('#clearHistory').addEventListener('click',()=>{write('workHistory',[]);drawHistory();});


  // Skills are locally editable prompt recipes, never silently executed.
  let skills = read('skillsLocal', [
    {id:'summarize',name:'Summarize and extract actions',prompt:'Summarize the content below as: 1) key points, 2) action items, 3) open questions. Clearly identify any inferences.'},
    {id:'compare',name:'Compare options',prompt:'Compare the options by goals, pros and cons, cost, and risks. End with a reasoned recommendation.'},
    {id:'research',name:'Quick research',prompt:'Research the topic below. Distinguish known facts from assumptions, list questions to verify, and provide a concise conclusion.'}
  ]);
  const skillFileInput=$('#skillFileInput');
  function addInstalledSkill(name,promptText){
    const normalized=name.replace(/\.(md|txt|json)$/i,'').trim()||'New skill';
    const existing=skills.find(s=>s.name.toLowerCase()===normalized.toLowerCase());
    if(existing){existing.prompt=promptText;existing.source='file';}
    else skills.push({id:crypto.randomUUID(),name:normalized,prompt:promptText,source:'file'});
  }
  $('#installSkill').addEventListener('click',()=>skillFileInput.click());
  skillFileInput.addEventListener('change',async()=>{
    let installed=0;
    for(const file of skillFileInput.files){
      try{
        const text=await file.text();
        if(file.name.toLowerCase().endsWith('.json')){
          const data=JSON.parse(text);const entries=Array.isArray(data)?data:[data];
          for(const item of entries){const promptText=item.prompt||item.instructions||item.content;if(promptText)addInstalledSkill(item.name||file.name,promptText);}
        }else if(text.trim()) addInstalledSkill(file.name,text.trim());
        installed++;
      }catch{alert(`Could not install ${file.name}. Use a valid Markdown, TXT, or JSON file.`);}
    }
    if(installed){write('skillsLocal',skills);drawSkills();}
    skillFileInput.value='';
  });
  function drawSkills() {
    const q=$('#skillSearch').value.toLowerCase();
    const svgSpark='<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m12 3 1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z"/></svg>';
    $('#skillsAll').innerHTML=skills.filter(s=>(s.name+' '+s.prompt).toLowerCase().includes(q)).map(s=>`<article class="panel skill tilt-card" style="cursor:default;padding:16px"><div class="skilltop"><span class="skillico">${svgSpark}</span><b>${esc(s.name)}</b></div><p style="color:var(--soft);line-height:1.55;max-height:92px;overflow:hidden">${esc(s.prompt)}</p><div style="display:flex;gap:7px;margin-top:4px"><button class="btn primary" data-use-skill="${esc(s.id)}">Use prompt</button><button class="btn" data-edit-skill="${esc(s.id)}">Edit</button><button class="btn" data-del-skill="${esc(s.id)}">Delete</button></div><small style="display:block;color:var(--dim);margin-top:6px;font:500 9px var(--mono)">${s.source==='file'?'INSTALLED FROM FILE':'LOCAL SKILL'}</small></article>`).join('') || '<div style="color:var(--soft);padding:16px">No skills installed.</div>';
  }
  drawSkills(); $('#skillSearch').addEventListener('input',drawSkills);
  $('#skillsAll').addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;const s=skills.find(x=>x.id===b.dataset.useSkill||x.id===b.dataset.editSkill||x.id===b.dataset.delSkill);if(!s)return;if(b.dataset.useSkill){show('home');$('#commandInput').value=s.prompt+'\n\nContent/request:\n';$('#commandInput').focus();$('#commandInput').dispatchEvent(new Event('input',{bubbles:true}));return;}if(b.dataset.editSkill){const name=prompt('Skill name',s.name);if(name===null)return;const p=prompt('Prompt template',s.prompt);if(p===null)return;s.name=name;s.prompt=p;write('skillsLocal',skills);drawSkills();}else if(b.dataset.delSkill&&confirm(`Delete skill “${s.name}”?`)){skills=skills.filter(x=>x!==s);write('skillsLocal',skills);drawSkills();}});

  // Slash picker inserts an installed skill's prompt into the composer.
  const composer=$('#promptComposer'), commandInput=$('#commandInput'), slashPicker=$('#slashPicker');
  let slashMatches=[],slashIndex=0;
  function drawSlashPicker(){
    const value=commandInput.value,caret=commandInput.selectionStart,before=value.slice(0,caret),match=before.match(/(?:^|\s)\/([^\s/]*)$/);
    if(!match){slashPicker.hidden=true;return;}
    const query=match[1].toLowerCase();slashMatches=skills.filter(s=>s.name.toLowerCase().includes(query));slashIndex=0;
    slashPicker.innerHTML=slashMatches.length?slashMatches.map((s,i)=>`<button type="button" role="option" aria-selected="${i===0}" data-slash-skill="${esc(s.id)}"><b>/${esc(s.name)}</b><small>${esc(s.prompt.slice(0,120))}</small></button>`).join(''):'<div style="padding:10px;color:#978e83;font:9px var(--mono)">No matching skill · install a skill in Skills</div>';
    slashPicker.hidden=false;
  }
  function chooseSlashSkill(skill){
    if(!skill)return;const value=commandInput.value,caret=commandInput.selectionStart,before=value.slice(0,caret),match=before.match(/(?:^|\s)\/([^\s/]*)$/);if(!match)return;
    const start=caret-match[0].length,insert=skill.prompt+'\n\nContent/request:\n';commandInput.value=value.slice(0,start)+insert+value.slice(caret);const pos=start+insert.length;commandInput.setSelectionRange(pos,pos);slashPicker.hidden=true;commandInput.focus();commandInput.dispatchEvent(new Event('input',{bubbles:true}));
  }
  commandInput.addEventListener('input',drawSlashPicker);
  commandInput.addEventListener('keydown',e=>{
    if(slashPicker.hidden)return;
    if(e.key==='Escape'){slashPicker.hidden=true;return;}
    if((e.key==='ArrowDown'||e.key==='ArrowUp')&&slashMatches.length){e.preventDefault();slashIndex=(slashIndex+(e.key==='ArrowDown'?1:-1)+slashMatches.length)%slashMatches.length;slashPicker.querySelectorAll('[data-slash-skill]').forEach((b,i)=>b.setAttribute('aria-selected',String(i===slashIndex)));}
    if(e.key==='Enter'&&!e.shiftKey&&slashMatches.length){e.preventDefault();chooseSlashSkill(slashMatches[slashIndex]);}
  });
  slashPicker.addEventListener('click',e=>{const b=e.target.closest('[data-slash-skill]');if(b)chooseSlashSkill(skills.find(s=>s.id===b.dataset.slashSkill));});
  document.addEventListener('click',e=>{if(!e.target.closest('#promptComposer'))slashPicker.hidden=true;});

  // Browser-local schedules: only run while this page is open; every new schedule starts paused.
  const isNewsAutomation=a=>a?.kind==='ai-research-news'||/AI research news/i.test(a?.name||'');
  const newsRetentionMs=24*60*60*1000;
  let autos=read('autosLocal',[]);
  let repairedAutos=false;
  autos.forEach(a=>{
    if(a.name==='AI research news mi ngy'||a.name==='AI research news mỗi ngày'){a.name='AI research news daily';repairedAutos=true;}
    const prompt=repairNewsPrompt(a.prompt);
    if(prompt!==a.prompt){a.prompt=prompt;repairedAutos=true;}
    if(isNewsAutomation(a)&&a.kind!=='ai-research-news'){a.kind='ai-research-news';repairedAutos=true;}
    if(isNewsAutomation(a)&&a.autoApprove!==true){a.autoApprove=true;repairedAutos=true;}
    if(isNewsAutomation(a)&&a.reviewStatus==='pending'&&String(a.lastResult||'').startsWith('SOURCE: Hacker News')){a.reviewStatus='auto-approved';a.reviewedAt=new Date().toISOString();repairedAutos=true;}
    const fetchedAt=Date.parse(a.lastSourceAt||a.lastRun||'');
    if(isNewsAutomation(a)&&a.lastResult&&Number.isFinite(fetchedAt)&&Date.now()-fetchedAt>=newsRetentionMs){a.lastResult='';a.lastError='';a.lastSource='';a.lastSourceAt='';a.reviewStatus='';repairedAutos=true;}
    if(a.lastResult&&!a.reviewStatus){a.reviewStatus='pending';repairedAutos=true;}
  });
  if(repairedAutos){try{write('autosLocal',autos);}catch{}}
  const pad=n=>String(n).padStart(2,'0');
  function drawAutos(){
    $('#autoLive').textContent=autos.filter(a=>a.enabled).length;$('#autoPaused').textContent=autos.filter(a=>!a.enabled).length;$('#autoRuns').textContent=autos.reduce((n,a)=>n+(a.runs||0),0);$('#autoReview').textContent=autos.filter(a=>a.reviewStatus==='pending').length;
    $('#automationsAll').innerHTML=autos.length?autos.map(a=>`<article class="panel tilt-card" style="padding:16px"><div class="auto-card-head"><b class="auto-topic ${a.enabled?'is-on':'is-off'}">${esc(a.name)}</b><button type="button" class="auto-toggle ${a.enabled?'is-on':'is-off'}" role="switch" aria-checked="${a.enabled}" aria-label="${a.enabled?'Turn off':'Turn on'} schedule ${esc(a.name)}" title="${a.enabled?'Turn off schedule':'Turn on schedule'}" data-toggle-auto="${esc(a.id)}"><span></span></button></div><small style="display:block;color:var(--soft);margin:8px 0;font:10px var(--mono)">Every ${a.minutes} min · ${esc(a.provider)}${a.lastRun?' · last run '+new Date(a.lastRun).toLocaleString():''}${a.lastSource?' · '+esc(a.lastSource):''}</small><p style="color:var(--soft);line-height:1.55">${esc(a.prompt)}</p><div style="display:flex;gap:7px;flex-wrap:wrap">${isNewsAutomation(a)?`<button class="btn" data-toggle-auto-approval="${esc(a.id)}">${a.autoApprove?'Auto-approve: On':'Auto-approve: Off'}</button>`:''}<button class="btn" data-edit-auto="${esc(a.id)}">Edit</button><button class="btn primary" data-run-auto="${esc(a.id)}">Run now</button><button class="btn" data-delete-auto="${esc(a.id)}">Delete</button></div>${a.lastResult?`<div class="auto-review"><small>${a.reviewStatus==='pending'?'PENDING REVIEW':a.reviewStatus==='approved'?'APPROVED':a.reviewStatus==='auto-approved'?'AUTO-APPROVED':'REJECTED'} · LATEST RUN</small><pre>${esc(a.lastResult)}</pre>${a.reviewStatus==='pending'?`<div class="review-actions"><button class="btn primary" data-approve-auto="${esc(a.id)}">Approve</button><button class="btn" data-reject-auto="${esc(a.id)}">Reject</button></div>`:''}</div>`:''}</article>`).join(''):'<div style="color:var(--soft);padding:16px">No automations yet.</div>';
  }
  const saveAutos=()=>{write('autosLocal',autos);drawAutos();};
  if(autos.some(a=>!a.reviewStatus&&a.lastResult))write('autosLocal',autos);
  async function runAuto(a){
    if(a.running)return;
    a.running=true;
    const provider=a.provider==='codex'?'codex':'ollama';
    const approvalMode=localStorage.getItem('agentos:automationApprovalMode')||(localStorage.getItem('agentos:automationApproval')==='false'?'full':'manual');
    const isResearchNews=isNewsAutomation(a);
    const requireApproval=!(isResearchNews&&a.autoApprove)&&approvalMode!=='full';
    try{
      if(!health)await refresh();
      if(isResearchNews){
        const feedResponse=await fetch('/api/news',{cache:'no-store'});
        const feed=await feedResponse.json();
        if(!feedResponse.ok)throw new Error(feed.error||'Could not load Hacker News data.');
        const fetchedAt=feed.fetchedAt||new Date().toISOString();
        a.lastSourceAt=fetchedAt;
        const cutoff=Date.now()-24*60*60*1000;
        const stories=(feed.stories||[]).filter(story=>Number(story.time)*1000>=cutoff).slice(0,20);
        a.lastSource=`${feed.source||'Hacker News'} · ${new Date(fetchedAt).toLocaleString()}`;
        if(!stories.length){
          a.lastResult=`Source: ${feed.source||'Hacker News'} · fetched at ${new Date(fetchedAt).toLocaleString()}\n\nNo new AI stories were found on Hacker News in the last 24 hours.`;
          a.lastError='';
        }else{
          const sourceList=stories.map((story,index)=>`${index+1}. ${story.title}\n   Author: ${story.by||'unknown'} · Score: ${story.score||0} · Comments: ${story.comments||0} · Posted: ${new Date(Number(story.time)*1000).toLocaleString()}\n   Link: ${story.url||`https://news.ycombinator.com/item?id=${story.id}`}`).join('\n');
          const summaryPrompt=`You are an AI research news editor. Summarize the following stories in English. Workroom fetched this data directly from the Hacker News API at ${new Date(fetchedAt).toLocaleString()}. Do not claim that you lack internet access. Use only the supplied data and do not invent details beyond the titles. Prioritize the requested scope/topic: ${a.prompt}. Briefly explain the topic and why it matters, and distinguish inferences from facts.\n\n${sourceList}`;
          let summary='';
          try{
            const r=await fetch('/api/run',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({provider,model:a.model,prompt:summaryPrompt})});
            const d=await r.json();if(!r.ok)throw new Error(d.error||'Failed to generate summary.');
            summary=String(d.text||'').trim();
            if(/tôi là một mô hình ngôn ngữ|không thể .*?(đồng bộ|truy cập|internet|cập nhật)|không có khả năng .*?(internet|kết nối)/i.test(summary))summary='The model could not produce a useful summary from the downloaded data. The story list and source links below are still direct data from Hacker News.';
            a.lastError='';
          }catch(error){
            a.lastError=`Could not generate summary: ${error.message}`;
            summary=`Summary could not be generated (${error.message}). The story list fetched directly from Hacker News is preserved below.`;
          }
          a.lastResult=`SOURCE: ${feed.source||'Hacker News'} · SYNCED AT ${new Date(fetchedAt).toLocaleString()} · ${stories.length} STORIES IN 24 HOURS\n\nSUMMARY\n${summary}\n\nSTORIES AND ORIGINAL LINKS\n${sourceList}`;
        }
      }else{
        const r=await fetch('/api/run',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({provider,model:a.model,prompt:a.prompt})});
        const d=await r.json();if(!r.ok)throw new Error(d.error||'Error');
        a.lastResult=d.text||'';a.lastError='';
      }
      a.reviewStatus=requireApproval?'pending':'auto-approved';
    }catch(e){
      a.lastResult='Could not update news: '+e.message;a.lastError=e.message;a.reviewStatus=requireApproval?'pending':'auto-approved';
    }
    a.running=false;
    a.runs=(a.runs||0)+1;a.lastRun=new Date().toISOString();saveAutos();
    const h=read('workHistory',[]);h.unshift({provider,prompt:a.prompt,time:a.lastRun,ok:!a.lastError,preview:(a.lastResult||'').slice(0,240)});try{write('workHistory',h.slice(0,50));}catch{}drawHistory();
  }
  const editAutoModal=$('#editAutoModal'),editAutoName=$('#editAutoName'),editAutoPrompt=$('#editAutoPrompt'),editAutoMinutes=$('#editAutoMinutes');
  let editingAutoId='';
  function closeAutoEditor(){editAutoModal.classList.remove('show');editingAutoId='';}
  $('#cancelEditAuto').addEventListener('click',closeAutoEditor);
  editAutoModal.addEventListener('click',event=>{if(event.target===editAutoModal)closeAutoEditor();});
  $('#saveEditAuto').addEventListener('click',()=>{
    const a=autos.find(item=>item.id===editingAutoId);if(!a)return;
    const name=editAutoName.value.trim(),promptText=editAutoPrompt.value.trim(),minutes=Number(editAutoMinutes.value);
    if(!name||!promptText){alert('Enter a topic name and tracking instructions.');return;}
    if(!Number.isFinite(minutes)||minutes<15){alert('The minimum refresh interval is 15 minutes.');return;}
    a.name=name;a.prompt=promptText;a.minutes=minutes;saveAutos();closeAutoEditor();
  });
  $('#automationsAll').addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;const a=autos.find(x=>x.id===b.dataset.toggleAuto||x.id===b.dataset.runAuto||x.id===b.dataset.editAuto||x.id===b.dataset.deleteAuto||x.id===b.dataset.approveAuto||x.id===b.dataset.rejectAuto||x.id===b.dataset.toggleAutoApproval);if(!a)return;if(b.dataset.toggleAutoApproval){a.autoApprove=!a.autoApprove;saveAutos();}else if(b.dataset.toggleAuto){a.enabled=!a.enabled;saveAutos();}else if(b.dataset.editAuto){editingAutoId=a.id;editAutoName.value=a.name;editAutoPrompt.value=a.prompt;editAutoMinutes.value=String(a.minutes);editAutoModal.classList.add('show');editAutoName.focus();}else if(b.dataset.runAuto){runAuto(a);}else if(b.dataset.approveAuto){a.reviewStatus='approved';a.reviewedAt=new Date().toISOString();saveAutos();}else if(b.dataset.rejectAuto){a.reviewStatus='rejected';a.reviewedAt=new Date().toISOString();saveAutos();}else if(confirm(`Delete schedule “${a.name}”?`)){autos=autos.filter(x=>x!==a);saveAutos();}});
  $('#toggleAll').addEventListener('click',()=>{const enable=autos.length>0&&autos.every(a=>!a.enabled);autos.forEach(a=>a.enabled=enable);saveAutos();});
  drawAutos();
  setInterval(()=>{const now=Date.now();let expired=false;for(const a of autos){const fetchedAt=Date.parse(a.lastSourceAt||a.lastRun||'');if(isNewsAutomation(a)&&a.lastResult&&Number.isFinite(fetchedAt)&&now-fetchedAt>=newsRetentionMs){a.lastResult='';a.lastError='';a.lastSource='';a.lastSourceAt='';a.reviewStatus='';expired=true;}if(a.enabled&&!a.running&&(!a.lastRun||now-Date.parse(a.lastRun)>=a.minutes*60000))runAuto(a);}if(expired)saveAutos();},15000);

  let newsStories=[],lastNewsFetch=0,newsSource='Hacker News';
  function renderNews(){
    const host=$('#hnfull'),updated=$('#newsUpdated'),cutoff=Date.now()-newsRetentionMs;
    newsStories=newsStories.filter(story=>Number(story.time)*1000>=cutoff);
    updated.textContent=`${newsSource} · ${lastNewsFetch?new Date(lastNewsFetch).toLocaleString():''} · ${newsStories.length} stories · 24 hours`;
    host.innerHTML=newsStories.length?newsStories.map(story=>`<div class="feedrow"><span class="score">${story.score||0}</span><div><a href="${esc(story.url)}" target="_blank" rel="noopener noreferrer" style="color:#ddd5ca;text-decoration:none">${esc(story.title)}</a><small>${esc(story.by||'')} · ${story.comments||0} comments · ${new Date(story.time*1000).toLocaleString()}</small></div><a class="btn" href="${esc(story.url)}" target="_blank" rel="noopener noreferrer">OPEN</a></div>`).join(''):'<div style="padding:14px;color:#aaa">No new AI stories on Hacker News in the last 24 hours.</div>';
  }
  async function syncNews(){
    const host=$('#hnfull'),updated=$('#newsUpdated');lastNewsFetch=Date.now();host.innerHTML='<div style="padding:14px;color:#aaa">Loading news…</div>';
    try{const r=await fetch('/api/news',{cache:'no-store'});const d=await r.json();if(!r.ok)throw new Error(d.error||'Could not load feed');newsSource=d.source||'Hacker News';newsStories=(d.stories||[]).filter(story=>Number(story.time)*1000>=Date.now()-newsRetentionMs);renderNews();}
    catch(e){newsStories=[];updated.textContent='Unavailable';host.innerHTML=`<div style="padding:14px;color:#ed7871">${esc(e.message)}. Check your connection and try again.</div>`;}
  }
  $('#syncResearch').addEventListener('click',syncNews);syncNews();
  setInterval(()=>{const previous=newsStories.length;newsStories=newsStories.filter(story=>Number(story.time)*1000>=Date.now()-newsRetentionMs);if(newsStories.length!==previous)renderNews();if(document.visibilityState==='visible'&&Date.now()-lastNewsFetch>=15*60*1000)syncNews();},60*1000);
  document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible'&&Date.now()-lastNewsFetch>=15*60*1000)syncNews();});

  // 3D interactive card tilt & specular spotlight tracking
  if (!window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    document.addEventListener('pointermove', e => {
      const panel = e.target.closest('.panel');
      if (panel) {
        const r = panel.getBoundingClientRect();
        panel.style.setProperty('--mx', `${e.clientX - r.left}px`);
        panel.style.setProperty('--my', `${e.clientY - r.top}px`);
      }
      const card = e.target.closest('.tilt-card');
      if (!card) return;
      const r = card.getBoundingClientRect();
      const nx = (e.clientX - r.left) / Math.max(1, r.width) - 0.5;
      const ny = (e.clientY - r.top) / Math.max(1, r.height) - 0.5;
      card.style.transform = `perspective(800px) rotateX(${(-ny * 6).toFixed(2)}deg) rotateY(${(nx * 7).toFixed(2)}deg) translateY(-2px)`;
    });
    document.addEventListener('pointerout', e => {
      const card = e.target.closest('.tilt-card');
      if (card && !card.contains(e.relatedTarget)) card.style.transform = '';
    });
  }
})();
