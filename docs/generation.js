"use strict";
const $ = id => document.getElementById(id);
const node = (tag, text, cls) => {
  const result = document.createElement(tag);
  if (text !== undefined) result.textContent = text;
  if (cls) result.className = cls;
  return result;
};
const methods = {whole:"Whole",split:"Split",reuse:"Split first",whole_first:"Whole first"};
const reasons = {exact:"Exact",limit:"Step limit",format:"Wrong format",other_row:"Other row",unknown_code:"Unknown code"};
const languages = {en:"English",uz:"Uzbek"};
const keys = Object.keys(methods);
const pad = n => String(n).padStart(2,"0");
const id = (list,rows,lang) => "g"+pad(list)+"-"+pad(rows)+"-"+lang;
const byID = new Map(generation.views.map(v=>[v.id,v]));
const ms = ns => (ns/1e6).toFixed(1)+" ms";
const answer = v => v.output === "" ? "∅" : v.output;
const active = () => byID.get(id($("list").value,$("size").value,$("language").value));
let section = "comparison";
let cells;
for(let i=1;i<=12;i++) $("list").add(new Option(pad(i),i));
for(let i=1;i<=4;i++) $("query").add(new Option(pad(i),i));
for(const k of keys) $("path").add(new Option(methods[k],k));
$("path").value="whole_first";

function chart(view,model) {
  cells = generation.summary.filter(r=>r.model===model && r.language===view.lang && r.rows===view.rows);
  const p=generation.policies.find(r=>r.model===model && r.language===view.lang && r.rows===view.rows);
  $("policy").textContent="Whole first beat split first on " + p.wins + " of " + p.lists +
    " lists. With all four output sequences identical, it won " + p.matched_wins + " of " + p.matched_lists + ".";
  const maximum = Math.max(...cells.map(r=>r.total_ms));
  const labels = node("div",undefined,"metric labels");
  for (const name of ["Path","","Total","Speedup","Exact"]) labels.append(node("span",name));
  $("chart").replaceChildren(labels);
  for (const r of cells) {
    const row = node("div",undefined,"metric");
    const rail = node("div",undefined,"rail");
    const total = node("div");
    total.style.width = 100*r.total_ms/maximum+"%";
    const prefill = node("i");
    prefill.style.width = 100*r.prefill_ms/r.total_ms+"%";
    total.append(prefill);
    rail.append(total);
    const info = r.prefill_ms.toFixed(1)+" ms prefill · " + r.prefill_speedup.toFixed(2)+"× prefill speedup";
    rail.title = info;
    rail.setAttribute("role","img");
    rail.setAttribute("aria-label",info);
    row.append(node("b",methods[r.method]),rail,node("output",r.total_ms.toFixed(1)+" ms"),
      node("strong",r.total_speedup.toFixed(2)+"×"),node("output",r.exact+"/"+r.questions));
    $("chart").append(row);
  }
  $("budget").textContent=(34+10*view.rows)+" shared + 13 question tokens";
}

function tokenTrace(result) {
  $("tokens").replaceChildren();
  result.ids.forEach((n,i)=>{
    const end = generation.stops.includes(n);
    const chip=node("span",end?"Stop":"#"+n);
    chip.title="Step "+(i+1)+" · token "+n;
    chip.append(node("small",ms(result.elapsed_ns[i])));
    $("tokens").append(chip);
  });
  $("completion").textContent = "Prefill "+ms(result.ready_ns)+" · "+reasons[result.kind];
}

function templates(view,j,model) {
  $("cross").replaceChildren();
  const score=$("scoring").value;
  const exact=score==="exact24";
  $("score-note").textContent=exact ? "Only the code, followed by a stop token." : "Counts the code inside longer answers, even when the output is cut off.";
  $("cross-context").textContent=model.toUpperCase()+" · "+view.rows+" rows · parcel "+view.queries[j].parcel+" · expected "+view.queries[j].expected;
  for (const cell of crossed.summary.filter(r=>r.model===model)) {
    const s=byID.get(id(view.list,view.rows,cell.system));
    const q=byID.get(id(view.list,view.rows,cell.question));
    const value=crossed.examples[model][s.id][cell.question][j];
    const tile=node("article");
    const head=node("div",undefined,"crosshead");
    head.append(node("b",languages[cell.system]+" → "+languages[cell.question]),
      node("strong",cell[score]+"/"+cell.questions+(exact?" exact":" contain it")));
    const more=node("details");
    more.append(node("summary","Inspect wording"),node("pre",s.head.split("\n")[1].split("<|")[0]+"\n"+q.queries[j].tail.split("<|")[0]));
    const match=exact ? value.kind==="exact" : value.contains;
    const tag=exact ? reasons[value.kind] : (match ? "Code present" : "Code absent");
    tile.append(head,node("p","Instruction → question"),node("div",answer(value),"cross-output"),
      node("span",tag,"verdict"+(match?" exact":"")),more);
    $("cross").append(tile);
  }
}

function disagree(results) {
  return new Set(keys.map(k=>results[k].ids.join(","))).size>1;
}
function wrong(results) {
  return keys.some(k=>results[k].kind!=="exact");
}
function cases(model) {
  return generation.views.flatMap(v=>v.queries.map((q,i)=>({v,i,results:q.results[model]})));
}
function render() {
  const view=active();
  const model=$("format").value;
  const path=$("path").value;
  const j=Number($("query").value)-1;
  const query=view.queries[j];
  const results=query.results[model];
  const base="#"+[model,view.id,j+1,path,$("scoring").value].join("/");
  history.replaceState(null,"",base+"/"+section);
  for(const link of document.querySelectorAll("nav a[data-section]")) link.href=base+"/"+link.dataset.section;
  chart(view,model);
  $("ask").textContent=query.tail.split("<|")[0];
  $("ask").lang=view.lang;
  $("expected").textContent="Expected "+query.expected;
  $("context").textContent=model.toUpperCase()+" · "+languages[view.lang]+" · "+view.rows+" rows. Jump buttons scan all lists, sizes and languages for this format.";
  $("input").textContent=view.head+query.tail;
  $("outputs").replaceChildren();
  for(const k of keys) {
    const v=results[k];
    const row=node("div",undefined,"gen-answer");
    row.append(node("b",methods[k]),node("code",answer(v)),node("span",reasons[v.kind],"verdict "+v.kind),
      node("output",ms(v.elapsed_ns.at(-1))));
    $("outputs").append(row);
  }
  const all=cases(model);
  $("next-difference").disabled=!all.some(c=>disagree(c.results));
  $("next-error").disabled=!all.some(c=>wrong(c.results));
  tokenTrace(results[path]);
  templates(view,j,model);
}

function pick(view,j) {
  $("list").value=view.list;
  $("language").value=view.lang;
  $("size").value=view.rows;
  $("query").value=j+1;
}
function jump(predicate) {
  const all=cases($("format").value);
  const start=all.findIndex(c=>c.v===active() && c.i+1===Number($("query").value));
  const next=all.slice(start+1).concat(all.slice(0,start+1)).find(c=>predicate(c.results));
  if (!next) return;
  pick(next.v,next.i);
  section="trace";
  render();
}
function restore() {
  const [model,key,n,path,score,anchor]=location.hash.slice(1).split("/");
  if (byID.has(key)&&["q4","q8"].includes(model)&&/^[1-4]$/.test(n)&&keys.includes(path)) {
    pick(byID.get(key),Number(n)-1);
    $("format").value=model;
    $("path").value=path;
    $("scoring").value=score==="contains_code"?score:"exact24";
  }
  const target=anchor||model;
  section=["trace","templates"].includes(target)?target:"comparison";
  render();
  if (section!=="comparison") $(section).scrollIntoView();
}
for(const a of document.querySelectorAll('nav a[href^="#"]')) {
  a.dataset.section=a.hash.slice(1);
  a.onclick=event=>{
    if(event.ctrlKey||event.metaKey||event.shiftKey||event.altKey) return;
    event.preventDefault();
    section=a.dataset.section;
    render();
    $(section).scrollIntoView();
  };
}
$("next-error").onclick=()=>jump(wrong);
$("next-difference").onclick=()=>jump(disagree);
for (const control of document.querySelectorAll("select")) {
  control.onchange=()=>{
    section=control.id==="scoring"?"templates":(["list","query","path"].includes(control.id)?"trace":"comparison");
    render();
  };
}
$("download").onclick=()=>{
  const columns=Object.keys(cells[0]);
  const exported = (name,value) => {
    const decimal = name.endsWith("_speedup") || name.endsWith("_ms");
    return decimal && Number.isInteger(value) ? value.toFixed(1) : value;
  };
  const lines=[columns.join(","),...cells.map(row=>columns.map(k=>exported(k,row[k])).join(","))];
  const link=node("a");
  link.download="generation-"+$("format").value+"-"+active().lang+"-"+active().rows+".csv";
  link.href=URL.createObjectURL(new Blob([lines.join("\n")+"\n"],{type:"text/csv"}));
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),1000);
};
window.addEventListener("hashchange",restore);
restore();
