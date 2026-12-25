"use strict";
const el = id => document.getElementById(id);
const sectionLinks = document.querySelectorAll('nav a[href^="#"], .explain a[href^="#"]');
const fields = el("controls").elements;
const methods = {whole:"Whole prompt",split:"Split, recompute",reuse:"Split, reuse"};
const letters = [..."ABCD"];
const median = values => [...values].sort((a,b)=>a-b)[Math.floor(values.length/2)];
const depths = [...el("depth").children];
let count = 4;
let current;
let selected;
let section = "";
const text = (id,value) => el(id).textContent = value;
function node(tag,content,cls) {
  const element = document.createElement(tag);
  if (content !== undefined) element.textContent = content;
  if (cls) element.className = cls;
  return element;
}

function winner(row) {
  const high = Math.max(...row.logits);
  return row.logits.filter(n => n === high).length === 1 ? letters[row.logits.indexOf(high)] : "tie";
}

function mismatch(q,trial) {
  return winner(q.answers.q4.whole[trial]) !== winner(q.answers.q8.whole[trial]);
}

function choose(card,question) {
  fields.lang.value = card.lang;
  fields.size.value = String(card.size);
  el("roster").value = String(card.roster);
  el("query").value = String(question);
}

function render() {
  const {model,lang,size} = Object.fromEntries(new FormData(el("controls")));
  const trial = Number(el("trial").value);
  const strategy = el("strategy").value;
  const roster = Number(el("roster").value);
  const question = Number(el("query").value);
  selected = lab.cards.filter(c => c.lang === lang && c.size === Number(size));
  const card = selected.find(c => c.roster === roster);
  current = card;
  const hash = "#"+[model,card.id,count,question+1,strategy,trial+1].join("/");
  history.replaceState(null,"",hash+section);
  for (const link of sectionLinks) {
    link.href = hash+"/"+link.dataset.target;
  }
  const cell = lab.speed.find(r => r.language === lang && r.rows === card.size && r.model === model && r.requests === count);
  depths.forEach((b,i) => b.setAttribute("aria-pressed",String(i+1 === count)));
  text("workload", card.tokens.prefix + " shared tokens · " + lab.metrics[model].file_mib.toFixed(0) + " MiB file");
  text("ratio",cell.whole_over_reuse.toFixed(2) + "×");
  text("omit","Omit one list: " + cell.omit_one_low.toFixed(2) + "–" + cell.omit_one_high.toFixed(2) + "×");
  text("savings",(cell.tokens_avoided*100).toFixed(1) + "% fewer tokens evaluated");
  const maximum = Math.max(...Object.keys(methods).map(k => cell[k+"_ms"]));
  el("bars").replaceChildren();
  for (const [key,title] of Object.entries(methods)) {
    const ms = cell[key+"_ms"];
    const line = node("div",undefined,"bar");
    const header = node("div",undefined,"bar-head");
    header.append(node("span",title),node("output",ms.toFixed(1)+" ms"));
    const track = node("div",undefined,"track");
    const fill = node("i");
    fill.style.width = 100*ms/maximum+"%";
    track.append(fill);
    line.append(header,track);
    el("bars").append(line);
  }
  const repeat = checkData.replication.find(r => r.language === lang && r.rows === card.size && r.model === model && r.requests === count);
  text("repeat","With the model order reversed, speedup was " + repeat.reverse.toFixed(2) + "×. " + (repeat.consistent ? "" : "The faster method changed between runs. ") + "Table and download use the initial run.");
  renderTable(model);
  renderCuts(card,question);
  const q = card.questions[question];
  const switches = lab.metrics.q8_to_q4;
  text("switches","On whole prompts, Q4 and Q8 chose different bins on " + switches.switch +
    " of 96 questions in the first trial. Select a list below or jump to one of those disagreements.");
  text("question", q.tail.split("<|")[0]);
  el("question").lang = lang;
  const rank = card.records.findIndex(r => r.parcel===q.parcel)+1;
  text("answer","Expected bin " + q.expected + " · row " + rank + " of " + size + " · " + (lang==="en" ? "English" : "Uzbek"));
  text("prompt",card.head + q.tail);
  const host = lab.hosts[model];
  text("host",host.os+" · "+host.machine+" · "+host.threads+" CPU threads.");
  const tokens = [];
  const labels=node("div",undefined,"letters");
  for (const letter of ["Bin",...letters]) labels.append(node("span",letter));
  el("choices").replaceChildren(labels);
  for (const key of ["q4","q8"]) {
    const response=q.answers[key][strategy][trial];
    const id = response.top;
    const vocabLetter = letters[lab.letter_ids.indexOf(id)];
    tokens.push(key.toUpperCase()+" #"+id+" ("+(vocabLetter || "outside A–D")+")");
    const line=node("div",undefined,"letters");
    line.append(node("span",key.toUpperCase()));
    response.logits.forEach((v,i) => {
      const correct = winner(response) === letters[i];
      const value = node(correct ? "strong" : "span", v.toFixed(2));
      value.title = String(v);
      value.setAttribute("aria-label",letters[i]+" "+v.toFixed(4)+(correct ? ", chosen" : ""));
      line.append(value);
    });
    el("choices").append(line);
  }
  text("top-token","Full vocabulary winner · " + tokens.join(" · "));
  el("different").disabled = switches.switch===0;
}

function renderCuts(card,question) {
  const body = el("cuts").tBodies[0];
  body.replaceChildren();
  const answers = checkData.cuts[card.id];
  const changed = [];
  for (const key of ["q4","q8"]) {
    const row = body.insertRow();
    const heading = node("th",key.toUpperCase());
    heading.scope = "row";
    row.append(heading);
    const choices = answers[key][question];
    choices.forEach((choice,i) => {
      const cell = row.insertCell();
      cell.textContent = choice;
      if (choice !== choices[0]) {
        cell.className = "changed";
        changed.push(key.toUpperCase()+" "+["whole","split","−1","−8","−32"][i]);
      }
    });
  }
  text("change",changed.length ? "Different from whole · "+changed.join(", ") : "All splits agree with the whole prompt for both formats.");
}

function matrix(model) {
  return selected.flatMap(c => [0,1,2].map(t => {
    const times=Object.keys(methods).map(key => c.questions.slice(0,count)
      .reduce((total,q) => total + q.answers[model][key][t].ns,0));
    return [c.id,model,count,t+1,...times];
  }));
}
function renderTable(model) {
  const rows = matrix(model);
  const table = node("table");
  const head = table.createTHead().insertRow();
  for (const title of ["List","Whole (ms)","Split (ms)","Reuse (ms)","Speedup"]) head.append(node("th",title));
  const body = table.createTBody();
  for (const c of selected) {
    const times = rows.filter(r => r[0]===c.id);
    const line=body.insertRow();
    const values=[4,5,6].map(i => (median(times.map(r=>r[i]))/1e6).toFixed(1));
    const speed=median(times.map(r=>r[4]/r[6]));
    for (const v of [c.id,...values,speed.toFixed(2)+"×"]) line.insertCell().textContent = v;
  }
  el("table").replaceChildren(table);
}

function restore() {
  const [model,id,n,j,method,t,anchor] = location.hash.slice(1).split("/");
  const target = id ? anchor : model;
  section = ["time","answers","study"].includes(target) ? "/"+target : "";
  const card=lab.cards.find(c=>c.id===id);
  if (card && ["q4","q8"].includes(model) && /^[1-4]$/.test(n) && /^[1-4]$/.test(j) &&
    Object.keys(methods).includes(method) && /^[1-3]$/.test(t)) {
    count=Number(n);
    fields.model.value=model;
    choose(card,Number(j)-1);
    el("strategy").value=method;
    el("trial").value=String(t-1);
  }
  render();
  if (section) el(target).scrollIntoView();
}
for (const link of sectionLinks) {
  link.dataset.target = link.hash.slice(1);
  link.addEventListener("click",event=>{
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    section = "/"+link.dataset.target;
    render();
    el(link.dataset.target).scrollIntoView();
  });
}
depths.forEach((b,i)=>b.onclick=()=>{count=i+1;section="";render();});
el("controls").onchange=()=>{section="";render();};
for (const id of ["roster","query","strategy","trial"]) el(id).onchange=()=>{section="/answers";render();};
function findNext(predicate) {
  const rows = lab.cards.flatMap(c => c.questions.map((q,j)=>({c,q,j})));
  const start = rows.findIndex(r=>r.c===current && r.j===Number(el("query").value));
  const next = [...rows.slice(start+1),...rows.slice(0,start+1)].find(predicate);
  if (!next) return;
  choose(next.c,next.j);
  section="/answers";
  el("strategy").value="whole";
  el("trial").value="0";
  render();
}
el("different").onclick=()=>findNext(r=>mismatch(r.q,0));
el("flip").onclick=()=>findNext(({c,j})=>Object.values(checkData.cuts[c.id]).some(rows=>rows[j][0]!==rows[j][1]));
el("export").onclick=()=>{
  const rows=matrix(fields.model.value);
  const lines=["manifest,model,questions,trial,whole_ns,split_ns,reuse_ns",...rows.map(r=>r.join(","))];
  const link=node("a");
  link.download="timings-"+fields.model.value+"-"+current.lang+"-"+current.size+"-"+count+".csv";
  link.href=URL.createObjectURL(new Blob([lines.join("\n")+"\n"],{type:"text/csv"}));
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),1000);
};
window.addEventListener("hashchange",()=>{
  if (location.hash.includes("/")) restore();
});
restore();
