const el=id=>document.getElementById(id);
let latest=null, busy=false;
const set=(id,value)=>{el(id).textContent=value??"—"};
function table(id,headers,rows){
 const t=el(id), head=t.createTHead(), old=t.tBodies[0];
 head.replaceChildren();const tr=head.insertRow();
 headers.forEach(h=>{const th=document.createElement("th");th.textContent=h;tr.append(th)});
 if(old)old.remove();
 const b=t.createTBody();
 for(const values of rows){const r=b.insertRow();for(const v of values){r.insertCell().textContent=v??"—"}}
}
function documents(){
 if(!latest)return;
 const docs=el("docs"),open=new Set([...docs.querySelectorAll("details[open]")].map(d=>d.dataset.event));docs.replaceChildren();
 set("mongoQuery",el("humans").checked?"db.turns.find({human_required: true}).sort({at: -1}).limit(8)":"db.turns.find().sort({at: -1}).limit(8)");
 for(const d of (el("humans").checked?latest.human_documents:latest.documents)){
  const item=document.createElement("details");item.dataset.event=d.event;item.open=open.has(d.event);
  const title=document.createElement("summary");title.textContent=[d.visit,d.status,d.input].join(" · ");
  const body=document.createElement("pre");body.textContent=JSON.stringify(d,null,2);item.append(title,body);docs.append(item);
 }
 if(!docs.children.length)docs.textContent="No matching stored documents.";
}
async function refresh(){
 if(busy)return;busy=true;
 try{
  const res=await fetch("/api/database-evidence",{cache:"no-store"});if(!res.ok)throw Error("HTTP "+res.status);
  latest=await res.json();const d=latest;
  set("sql",d.sql_engine);el("sql").title=d.version;set("mongo",d.mongo_status);set("eventsCount",d.response_count);set("docCount",d.document_count);set("dupes",d.duplicates);
  set("pending",d.pending+" SQL events awaiting MongoDB sync");set("humanCount",(d.human_count??"—")+" archived escalations");
  table("visits",["Visit","Appliance","Date","Status","Reason"],d.visits.map(v=>[v.id,v.appliance,v.day,v.status,v.reason]));
  table("schedule",["Technician","Date","Slot","Visit","Status"],d.schedule.map(s=>[s.name,s.day,d.slots[s.slot],s.visit,s.status]));
  table("events",["Visit","Customer reply","Status","Created (UTC)","Mongo sync"],d.events.map(e=>[e.visit,e.input,e.status,e.created,e.synced?"Saved":"Pending"]));
  table("customers",["ID","Name","Do not call"],d.customers.map(v=>[v.id,v.name,v.suppressed?"Yes":"No"]));
  table("technicians",["ID","Name","Skills"],d.technicians.map(v=>[v.id,v.name,v.skills]));
  table("waiting",["Visit","Queue position","Preferred slot","Status"],d.waiting.map(v=>[v.id,v.position,d.slots[v.preferred],v.status]));
  const folder=await (await fetch("/api/live-status",{cache:"no-store"})).json();
  set("folder",folder.at?folder.folder+" · "+folder.state+" · "+new Date(folder.at).toLocaleTimeString()+" · SQL.json and MongoDB.json":folder.state);
  documents();set("updated","Updated "+new Date().toLocaleTimeString());el("updated").classList.remove("bad");
 }catch(e){set("updated","Connection failed: "+e.message);el("updated").classList.add("bad")}
 finally{busy=false}
}
el("refresh").onclick=refresh;el("humans").onchange=documents;setInterval(()=>{if(el("live").checked)refresh()},2000);refresh();
