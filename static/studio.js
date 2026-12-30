// Intake and read-only evidence share the studio's existing modal.
const samples=[];
function recordLatency(visit,ms){
  samples.push({visit,ms});
  if(samples.length>200) samples.shift();
}
function panel(title,content){
  const dialog=$("jsonbox");
  dialog.innerHTML='<div class="row"><h2>'+esc(title)+'</h2><button id="closePanel">Close</button></div>'+content;
  $("closePanel").onclick=()=>dialog.close();
  dialog.showModal();
  dialog.scrollTop=0;
}
async function newCustomer(){
  if(busy)return;
  stop();render();
  panel("Add a mock customer",`
    <form id="intakeForm" class="intake">
      <p>Tomorrow’s repair visit · Pune, IST · Simulator only</p>
      <label>Customer name<input required minlength="2" maxlength="60" id="customerName" placeholder="Fictional name" autocomplete="off"></label>
      <label>Appliance<select id="appliance"><option>AC</option><option>Washer</option><option>Fridge</option><option>Dishwasher</option></select></label>
      <label>Booking type<select id="kind"><option value="book">Reserve an available slot</option><option value="wait">Join the waiting list</option></select></label>
      <fieldset><legend id="slotTitle">Checking availability…</legend><div id="slotOptions"></div></fieldset>
      <span id="intakeError" role="alert"></span>
      <button id="saveCustomer" class="green" disabled>Save &amp; open call</button>
    </form>`);
  const form=$("intakeForm"),save=$("saveCustomer"),err=$("intakeError");
  const token=crypto.randomUUID();
  let generation=0,created=null;
  async function load(){
    const version=++generation;
    save.disabled=true;
    const wait=$("kind").value==="wait";
    save.textContent=wait?"Add to waiting list":"Save & open call";
    err.textContent="";
    try{
      const r=await api("availability?appliance="+encodeURIComponent($("appliance").value));
      if(version!==generation||!form.isConnected)return;
      $("slotTitle").textContent=(wait?"Preferred time":"Available times")+" · "+r.day;
      $("slotOptions").innerHTML=r.counts.map((n,i)=>`<label><input type="radio" required name="slot" value="${i}" ${n||wait?"":"disabled"}><span>${data.slots[i]}<small>${n?n+" available":"Full"}</small></span></label>`).join("");
      const first=form.querySelector('input[type=radio]:enabled');
      if(first){first.checked=true;save.disabled=false;}
      else err.textContent="No matching slots left. Choose the waiting list above.";
    } catch(e){err.textContent=e.message}
  }
  $("kind").onchange=$("appliance").onchange=load;
  form.onsubmit=async e=>{
    e.preventDefault();
    if(save.disabled)return;
    const wait=$("kind").value==="wait";
    const body={request_id:token,name:$("customerName").value.trim(),slot:Number(form.elements.slot.value),appliance:$("appliance").value,queue:wait};
    save.disabled=true;
    try{
      created=created||await api("customers",body);
      data=await api("state");
      id=created.id;page=wait?1:0;
      $("jsonbox").close();render();
      toast(wait?"Customer added to waiting list":id+" saved. Start a voice call or type a reply.");
    }catch(e){
      if(!created)await load();
      err.textContent=created?"Saved. Refresh the studio to see your customer.":e.message.includes("[object")?"Enter a fictional name using letters.":e.message;
    }
  };
  $("customerName").focus();await load();
}
function openReport(){
  if(busy)return;
  stop();render();
  const turns=data.logs.filter(x=>x.visit===id).reverse();
  const times=samples.map(s=>s.ms).sort((a,b)=>a-b);
  const percentile=p=>times.length?times[Math.ceil(times.length*p)-1]+" ms":"—";
  const section=turns.map(t=>`<details class="decision"><summary>${esc(t.status)} · ${esc(t.input)} · ${esc(t.ms)} ms</summary>
  <div class="nodes">${(t.nodes||[]).map(n=>`<span>${esc(n.node)} · ${esc(n.ms)} ms</span>`).join("")||"Node timings unavailable for this older turn"}</div>
  <p>${esc(t.reason)}</p><p>FAQ source · ${esc(t.source||"None recorded")}</p><pre>${esc(JSON.stringify(t.extraction,null,2))}</pre></details>`).join("");
  panel("Call insights",`<div class="insights">
    <p>Voice replies in this tab · ${times.length} samples · Estimated end of speech to playback</p>
    <div class="nodes"><span>Median ${percentile(.5)}</span><span>95th percentile ${percentile(.95)}</span><span>${data.visits.filter(v=>v.position&&["Confirmed","Rescheduled"].includes(v.status)).length} waitlist bookings recovered</span></div>
    <h3>Assignment checks</h3><p>Runs eight mock scenarios in a temporary SQLite database. Your bookings stay unchanged.</p>
    <button id="evaluate" class="green">Run 8 checks</button><div id="results" aria-live="polite"></div>
    <h3>${esc(current().name)} · Decision history</h3><p>Turn duration includes agent processing. Node times cover only work inside each graph node.</p>
    ${section||"Start a call to see its execution history."}</div>`);
  const first=document.querySelector(".decision");if(first)first.open=true;
  const run=$("evaluate"),out=$("results");
  run.onclick=async()=>{
    run.disabled=true;out.textContent="Running checks…";
    try{
      const cases=await api("evaluate",{});
      out.innerHTML=`<h3>${cases.filter(c=>c.passed).length} / 8 passed</h3>`+cases.map(c=>`<details class="decision"><summary>${c.passed?"Pass":"Fail"} · ${esc(c.input)} → ${esc(c.actual)}</summary><p>Expected ${esc(c.expected)} · ${c.events} SQL events</p>${esc(c.reason)}</details>`).join("");
    }catch(e){out.textContent=e.message}
    finally{run.disabled=false}
  };
}
