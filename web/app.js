'use strict';
const $ = id => document.getElementById(id);
const token = document.querySelector('meta[name="winscope-token"]').content;
const state = {session: '', sessions: [], rows: [], report: null, sort: 'cpu_percent', ascending: false, polling: false};
const colors = ['#7fe3c4', '#9aa9ef', '#e8b878'];
const number = (n, digits=1) => n == null ? '—' : Number(n).toLocaleString(undefined, {maximumFractionDigits: digits});
const bytes = n => n == null ? '—' : n >= 1073741824 ? number(n/1073741824)+' GiB' : number(n/1048576)+' MiB';
function node(tag, text, className) { const e=document.createElement(tag); if(text != null)e.textContent=text; if(className)e.className=className; return e; }
function notice(text) { $('notice').textContent=text; $('notice').hidden=!text; }
async function api(path, body) {
  const options = body === undefined ? {} : {method:'POST', headers:{'Content-Type':'application/json','X-WinScope-Token':token}, body:JSON.stringify(body)};
  const response=await fetch('/api/'+path, options);
  const result=await response.json();
  if(!response.ok)throw new Error(result.error || 'Request failed');
  return result;
}
function chart(id, rows, getter, color, maximum) {
  const svg=$(id), ns='http://www.w3.org/2000/svg'; svg.replaceChildren();
  if(!rows.length)return;
  const minTime=rows[0].elapsed_ms, span=Math.max(1000,rows[rows.length-1].elapsed_ms-minTime);
  const values=rows.map(getter), max=maximum || Math.max(1,...values.filter(v=>v!=null));
  for(const y of [18,50,82]) {const line=document.createElementNS(ns,'line'); for(const [k,v] of Object.entries({x1:0,x2:400,y1:y,y2:y,stroke:'#243140','stroke-width':'.6'}))line.setAttribute(k,v);svg.append(line);}
  let points=[];
  const flush=()=>{if(!points.length)return;const line=document.createElementNS(ns,'polyline');line.setAttribute('points',points.join(' '));line.setAttribute('fill','none');line.setAttribute('stroke',color);line.setAttribute('stroke-width','2');svg.append(line);if(points.length===1){const c=document.createElementNS(ns,'circle');const [x,y]=points[0].split(',');c.setAttribute('cx',x);c.setAttribute('cy',y);c.setAttribute('r',2);c.setAttribute('fill',color);svg.append(c);}points=[];};
  rows.forEach((r,i)=>{const value=values[i];if(value==null){flush();return;}if(i && r.sequence!==rows[i-1].sequence+1)flush();points.push(((r.elapsed_ms-minTime)/span*400).toFixed(2)+','+(82-Math.min(1,value/max)*72).toFixed(2));});flush();
}
function metric(id,value,unit) {$(id).replaceChildren(node('span',number(value)),node('small',unit));}
function renderTimeline(rows) {
  const last=rows[rows.length-1];if(!last){for(const id of ['cpu-value','memory-value','disk-value'])$(id).textContent='—';for(const id of ['cpu-chart','memory-chart','disk-chart'])$(id).replaceChildren();$('memory-detail').textContent='No stored samples';$('disk-detail').textContent='No stored samples';$('collection-cost').textContent='';return;}
  metric('cpu-value',last.cpu_percent,'%');
  const memory=last.memory_total_bytes && last.memory_available_bytes != null ? (last.memory_total_bytes-last.memory_available_bytes)/last.memory_total_bytes*100 : null;
  metric('memory-value',memory,'%');
  $('memory-detail').textContent=memory==null ? 'Memory unavailable' : bytes(last.memory_total_bytes-last.memory_available_bytes)+' used / '+bytes(last.memory_total_bytes);
  const disk=last.disk_read_bps==null || last.disk_write_bps==null ? null : (last.disk_read_bps+last.disk_write_bps)/1048576;
  metric('disk-value',disk,'MiB/s');
  $('disk-detail').textContent='Read '+bytes(last.disk_read_bps)+'/s · Write '+bytes(last.disk_write_bps)+'/s';
  chart('cpu-chart',rows,r=>r.cpu_percent,colors[0],100);
  chart('memory-chart',rows,r=>r.memory_total_bytes && r.memory_available_bytes!=null ? (r.memory_total_bytes-r.memory_available_bytes)/r.memory_total_bytes*100 : null,colors[1],100);
  chart('disk-chart',rows,r=>r.disk_read_bps==null || r.disk_write_bps==null ? null : (r.disk_read_bps+r.disk_write_bps)/1048576,colors[2]);
  $('collection-cost').textContent='Last collection '+number(last.collection_ms)+' ms · t+'+number(last.elapsed_ms/1000,0)+' s';
}
function renderProcesses() {
  const body=$('process-body');body.replaceChildren();
  const rows=[...state.rows].sort((a,b)=>{let x=a[state.sort],y=b[state.sort];if(x==null)return 1;if(y==null)return -1;const result=typeof x==='string'?x.localeCompare(y):x-y;return state.ascending?result:-result;});
  if(!rows.length){const row=node('tr'),cell=node('td','No process data in this sample. Process collection may be disabled.','empty');cell.colSpan=6;row.append(cell);body.append(row);return;}
  for(const p of rows){const row=node('tr');for(const value of [p.name,p.pid,p.cpu_percent==null?'—':number(p.cpu_percent)+'%',bytes(p.working_set_bytes),bytes(p.private_bytes)])row.append(node('td',value));const status=node('td'),badge=node('span',p.status.replaceAll('_',' '),'status '+p.status);badge.title=p.error;status.append(badge);row.append(status);body.append(row);}
}
function finding(title,text,warning=false) {const e=node('div',null,'finding'+(warning?' warning':''));e.append(node('strong',title),node('p',text));return e;}
function renderReport(report) {
  state.report=report;const q=report.quality;
  $('quality').textContent=number(q.stored_samples,0)+' stored / '+number(q.expected_samples,0)+' expected · '+q.missing_samples+' missing'+(q.provisional?' · provisional · report refreshes every 10 s':'');
  const target=$('findings');target.replaceChildren();
  if(report.session.status==='failed')target.append(finding('Capture failed','Only committed observations are available. Completeness and expected sample counts may be unknown.',true));
  if(report.session.simulated)target.append(finding('Simulated session','Synthetic values exercise the pipeline. They are not measurements of this device.',true));
  if(q.missing_samples)target.append(finding('Collection gaps detected',q.dropped_samples+' queue drops · '+q.missed_intervals+' missed intervals. Missing intervals are excluded from threshold durations.',true));
  for(const alert of report.alerts)target.append(finding(alert.kind==='sustained_cpu'?'Sustained CPU load':'Low available memory',alert.interpretation,true));
  if(!report.alerts.length)target.append(finding('No sustained threshold findings','No CPU ≥ '+report.thresholds.cpu_percent+'% or low-memory window met the '+report.thresholds.sustained_seconds+'-second rule. This does not establish that the device is healthy.'));
  const cpu=report.metrics.cpu_percent;
  target.append(finding('CPU summary','Mean '+number(cpu.mean)+'% · p95 '+number(cpu.p95)+'% · peak '+number(cpu.maximum)+'% · '+cpu.count+' valid samples.'));
  const status=Object.entries(q.system_status_counts).map(([k,v])=>k+': '+v).join(' · ');
  target.append(finding('Measurement quality',status+'. Process exceptions: '+Object.entries(q.process_status_counts).map(([k,v])=>k+': '+v).join(' · ')));
  $('download').disabled=false;
}
function syncSessions(sessions) {
  const signature=JSON.stringify(sessions.map(s=>[s.id,s.status]));
  if(signature!==state.signature){
    for(const id of ['session','baseline','candidate']){
      const select=$(id),previous=select.value;select.replaceChildren();
      if(!sessions.length)select.append(new Option('No sessions yet',''));
      for(const s of sessions){const date=new Date(s.started_utc_ms).toLocaleString();select.append(new Option(date+' · '+(s.simulated?'SIM':(s.platform || 'OS'))+' · '+s.status+' · '+s.id.slice(-6),s.id));}
      if(sessions.some(s=>s.id===previous))select.value=previous;
    }
    state.signature=signature;
  }
  state.sessions=sessions;
  if(!state.session && sessions.length)state.session=sessions[0].id;
  if(sessions.some(s=>s.id===state.session))$('session').value=state.session;
}
async function refresh() {
  if(state.polling)return;state.polling=true;
  try{
    const control=await api('state');
    $('mode').textContent=control.simulated?'SIMULATION MODE':(control.platform || 'SYSTEM').toUpperCase()+' · PYTHON';$('mode').classList.toggle('simulated',control.simulated);
    notice(control.last_exit ? 'Collector exited with code '+control.last_exit+'. Inspect the collector log in the data directory.' : control.simulated?'Simulation is enabled. All generated telemetry is synthetic and explicitly labelled.':'');
    $('start').disabled=control.recording;$('stop').disabled=!control.recording;
    $('record-dot').classList.toggle('live',control.recording);$('record-status').textContent=control.recording?'Recording session':'Ready to record';
    $('record-detail').textContent=control.recording?'Capture '+control.session_id.slice(0,8)+' · stored locally':'All sessions stay on this device.';
    syncSessions(await api('sessions'));
    if(state.session && state.sessions.some(s=>s.id===state.session)){
      const requestedSession=state.session;
      const query='?session='+encodeURIComponent(requestedSession);
      const selected=state.sessions.find(s=>s.id===requestedSession);
      const reportKey=requestedSession+':'+selected.stored_samples+':'+selected.status;
      const needReport=!state.report || state.report.session.id!==requestedSession || (state.reportKey!==reportKey && (selected.status!=='recording' || Date.now()-(state.reportAt||0)>=10000));
      const [rows,processes,report]=await Promise.all([api('timeline'+query),api('processes'+query),needReport?api('report'+query):Promise.resolve(null)]);
      if(state.session===requestedSession){renderTimeline(rows);state.rows=processes;renderProcesses();if(report){renderReport(report);state.reportKey=reportKey;state.reportAt=Date.now();}}
    }
  }catch(error){notice(error.message);}finally{state.polling=false;}
}
$('start').addEventListener('click',async()=>{try{$('start').disabled=true;const result=await api('start',{duration:Number($('duration').value),interval:Number($('interval').value),processes:$('include-processes').checked});state.session=result.session_id;await refresh();}catch(e){notice(e.message);$('start').disabled=false;}});
$('stop').addEventListener('click',async()=>{try{await api('stop',{});$('record-status').textContent='Draining storage…';}catch(e){notice(e.message);}});
$('session').addEventListener('change',()=>{state.session=$('session').value;refresh();});
for(const button of document.querySelectorAll('[data-sort]'))button.addEventListener('click',()=>{const key=button.dataset.sort;state.ascending=state.sort===key?!state.ascending:key==='name';state.sort=key;renderProcesses();});
$('download').addEventListener('click',()=>{if(!state.report)return;const blob=new Blob([JSON.stringify(state.report,null,2)],{type:'application/json'}),url=URL.createObjectURL(blob),a=node('a');a.href=url;a.download='winscope-'+state.report.session.id+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);});
$('compare').addEventListener('click',async()=>{try{const baseline=$('baseline').value,candidate=$('candidate').value;if(!baseline||!candidate)throw new Error('Record two sessions first.');if(baseline===candidate)throw new Error('Choose two different sessions.');const result=await api('compare?baseline='+encodeURIComponent(baseline)+'&candidate='+encodeURIComponent(candidate));const table=node('table'),head=node('tr');for(const name of ['Mean metric','Baseline','Candidate','Change'])head.append(node('th',name));table.append(head);for(const [key,value]of Object.entries(result.metrics)){const row=node('tr');for(const text of [key.replaceAll('_',' '),number(value.baseline_mean),number(value.candidate_mean),value.change_percent==null?'—':number(value.change_percent)+'%'])row.append(node('td',text));table.append(row);}$('comparison').replaceChildren(table);}catch(e){$('comparison').textContent=e.message;}});
refresh();setInterval(refresh,2000);
