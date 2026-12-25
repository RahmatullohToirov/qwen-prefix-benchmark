"use strict";
const select = id => document.getElementById(id);
const label = (id,text) => select(id).textContent=text;
const names = {apple:"Apple M5",x64:"Linux x64",arm:"Linux Arm64"};
const paths = {whole:"Whole",split:"Split",reuse:"Split first",whole_first:"Whole first"};
const pairs = {whole:["Whole first","Reread"],split_first:["Whole first","Split first"],split:["Split first","Fresh split"]};
const descriptions = {
  whole:"Read the first request whole, then keep only the list. The baseline rereads the entire prompt each time.",
  split_first:"Both methods reuse the same list. One processes the first request whole and the other processes it in two calls.",
  split:"Read the list and question separately. Compare reusing the list with computing both parts again on every request."
};
const element = (tag,text,cls) => {
  const e = document.createElement(tag);
  if (text!==undefined) e.textContent=text;
  if (cls) e.className=cls;
  return e;
};
const controls = ["model","language","size","comparison","path","host"];
let index=0;
let section="speed";
let selected=[];
let examples=[];
const ratio = v=>v.toFixed(Math.abs(v-1)<0.01?3:2)+"×";
const duration = ns=>(ns/1e6).toFixed(1)+" ms";
const field = key=>select(key).value;
const match = r=>r.model===field("model") && r.language===field("language") &&
  String(r.rows)===field("size") && r.comparison===field("comparison");

function hardware(platform) {
  const host=platforms.hosts.find(v=>v.platform===platform && v.model===field("model"));
  return host.cpu.startsWith("0x") ? "CPU part "+host.cpu : host.cpu;
}

function plot() {
  label("hardware",field("model").toUpperCase()+" · x64 on "+hardware("x64")+" · Arm64 on "+hardware("arm")+". Each Linux format ran on a separate VM.");
  selected=platforms.pairs.filter(match);
  const stats=platforms.speed.filter(match);
  const values=selected.map(r=>r.ratio);
  const low=Math.min(...values,1);
  const high=Math.max(...values,1);
  const increment = [0.01,0.02,0.05,0.1,0.2,0.25,0.5,1,2,5,10].find(v=>(high-low)/v<=4) || Math.ceil((high-low)/4);
  const start=Math.floor(low/increment)*increment;
  const count=Math.max(1,Math.ceil((high-start)/increment));
  const x=v=>(4+92*(v-start)/(count*increment))+"%";
  const root=select("plot");
  root.replaceChildren();
  select("subset").replaceChildren();
  for(const r of stats) {
    const line=element("div",undefined,"series");
    const rail=element("div",undefined,"line");
    const reference=element("span",undefined,"reference");
    reference.style.left=x(1);
    rail.append(reference);
    selected.filter(v=>v.platform===r.platform).forEach((v,i)=>{
      const pt=element("span",undefined,"dot");
      pt.style.left=x(v.ratio);
      pt.style.top=(10+80*((i*5)%12)/11)+"%";
      pt.title=v.view+" · "+v.ratio.toFixed(4)+"×";
      rail.append(pt);
    });
    const center=element("span",undefined,"median");
    center.style.left=x(r.ratio);
    center.title="Median "+r.ratio.toFixed(4)+"×";
    rail.append(center);
    line.append(element("b",names[r.platform]),rail,element("strong",ratio(r.ratio)),element("small",r.wins+"/"+r.lists+" wins"));
    root.append(line);
    const detail=element("p");
    detail.append(element("b",names[r.platform]+" · "));
    const matched=r.matched ? r.matched_wins+" wins in "+r.matched+" pairs with identical outputs, median "+ratio(r.matched_ratio) : "No pairs had identical outputs";
    detail.append(document.createTextNode(matched+". Leaving out one list at a time gives "+ratio(r.low)+"–"+ratio(r.high)+" across all pairs."));
    select("subset").append(detail);
  }
  const axis=element("div",undefined,"axis");
  const ticks=element("div",undefined,"ticks");
  for(let i=0;i<=count;i++) {
    const value=start+increment*i;
    const tick=element("span",Number(value.toFixed(2))+"×","tick");
    tick.style.left=x(value);
    ticks.append(tick);
  }
  axis.append(element("span",""),ticks,element("span","Median"),element("span","Faster"));
  root.append(axis);
  label("explain",descriptions[field("comparison")]+" Each dot is a four-question session. Its horizontal position is baseline time divided by tested time. Vertical spacing separates lists. Timings are paired within each machine.");
  const body=select("lists").tBodies[0];
  body.replaceChildren();
  const [test,base]=pairs[field("comparison")];
  label("test-label",test);
  label("base-label",base);
  for(const v of selected) {
    const row=body.insertRow();
    for (const item of [names[v.platform],v.view,duration(v.tested_ns),duration(v.baseline_ns),v.ratio.toFixed(4)+"×",v.identical?"Yes":"No"]) row.insertCell().textContent=item;
  }
}

function phaseTable() {
  const body=select("phases").tBodies[0];
  body.replaceChildren();
  const panels=platforms.phases.filter(r=>r.model===field("model") && r.language===field("language") && String(r.rows)===field("size"));
  for(const first of panels.filter(r=>r.phase==="build")) {
    const hit=panels.find(r=>r.platform===first.platform && r.method===first.method && r.phase==="hit");
    const row=body.insertRow();
    const durations=[first.prefill_ms,hit.prefill_ms,first.total_ms,hit.total_ms];
    for (const value of [names[first.platform],paths[first.method],...durations.map(v=>v.toFixed(1)+" ms")]) row.insertCell().textContent=value;
  }
}

function sequence(title,output,ids,at) {
  const box=element("div",undefined,"sequence");
  const chips=element("div");
  const tokens=JSON.parse(ids);
  if (tokens.length<at) tokens.push("End");
  tokens.forEach((id,i)=>chips.append(element("small",id,i+1===at?"hot":"")));
  box.append(element("b",title),element("code",JSON.parse(output)||"∅"),chips);
  return box;
}

function audit() {
  const include=r=>r.platform===field("host") && r.method===field("path") && r.model===field("model");
  const r=platforms.drift.find(include);
  label("output-hardware",names[r.platform]+" · "+hardware(r.platform));
  examples=platforms.changed.filter(include);
  if (index>=examples.length || index<0 || !Number.isSafeInteger(index)) index=0;
  select("totals").replaceChildren();
  for(const [n,title] of [[r.same,"Identical"],[r.first,"First token differs"],[r.later,"Later difference"]]){
    const marker=element("div");
    marker.append(element("strong",n),element("span",title));
    select("totals").append(marker);
  }
  label("score","Exact answers · Apple M5 "+r.apple_exact+"/192, "+names[r.platform]+" "+r.linux_exact+"/192. Relative to Apple, "+r.gained+" gained and "+r.lost+" lost. Only an exact code followed by a stop counts.");
  select("example").hidden=examples.length===0;
  if (!examples.length) return;
  const v=examples[index];
  label("case-title","Parcel "+v.parcel+" · expected "+v.expected);
  label("position",(index+1)+" / "+examples.length);
  for (const button of ["prev","next"]) select(button).disabled=examples.length<2;
  label("caption",v.view+" · question "+v.question+" · first difference at step "+v.first_difference+". Highlighted numbers are token IDs.");
  select("sequences").replaceChildren(
    sequence(names.apple,v.apple_output,v.apple_ids,v.first_difference),
    sequence(names[v.platform],v.linux_output,v.linux_ids,v.first_difference));
  select("detail").href="generation.html#"+[v.model,v.view,v.question,v.method,"exact24","trace"].join("/");
}

function cache() {
  for(const [id,title] of Object.entries(names)){
    const rows=platforms.cache.filter(r=>r.platform===id);
    const attempts=rows.reduce((sum,v)=>sum+v.n,0);
    const changes=rows.reduce((sum,v)=>sum+v.sequence_changes,0);
    const box=element("div");
    box.append(element("b",title),element("strong",(attempts-changes)+"/"+attempts));
    for(const row of rows) box.append(element("p",row.model.toUpperCase()+" · "+(row.n-row.sequence_changes)+" of "+row.n+" match"));
    select("cache").append(box);
  }
}

function render() {
  select("output-model").value=field("model");
  plot();
  phaseTable();
  audit();
  const base="#"+[...controls.map(field),index+1].join("/");
  history.replaceState(null,"",base+"/"+section);
  select("jump").href=base+"/answers";
}

function restore() {
  const parts=location.hash.slice(1).split("/");
  if(parts.length===8 && controls.every((id,i)=>[...select(id).options].some(o=>o.value===parts[i]))) {
    controls.forEach((id,i)=>select(id).value=parts[i]);
    index=Number(parts[6])-1;
  }
  section=parts.at(-1)==="answers"?"answers":"speed";
  render();
  if(section==="answers") select(section).scrollIntoView();
}
select("jump").onclick=e=>{
  if(e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;
  e.preventDefault();
  section="answers";
  render();
  select(section).scrollIntoView();
};
for(const id of [...controls,"output-model"]){
  select(id).onchange=()=>{
    if(id==="output-model")select("model").value=field(id);
    section=["output-model","path","host"].includes(id)?"answers":"speed";
    index=0;
    render();
  };
}
for(const [name,delta] of [["prev",-1],["next",1]]) {
  select(name).onclick=()=>{
    if(!examples.length)return;
    section="answers";
    index=(index+delta+examples.length)%examples.length;
    render();
  };
}
select("export").onclick=()=>{
  const columns=Object.keys(selected[0]);
  const lines=[columns.join(","),...selected.map(row=>columns.map(k=>row[k]).join(","))];
  const link=element("a");
  link.download=controls.slice(0,4).map(field).join("-")+".csv";
  link.href=URL.createObjectURL(new Blob([lines.join("\n")+"\n"],{type:"text/csv"}));
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),1000);
};
cache();
window.addEventListener("hashchange",restore);
restore();
