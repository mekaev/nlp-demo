"use strict";
let units=[], ideas=[], track="advanced", scope="all", library, choosing=false;
const node=(tag,text,cls)=>{
  const el=document.createElement(tag);
  if(text) el.textContent=text;
  if(cls) el.className=cls;
  return el;
};
function link(title,url){
  const el=node("a",title);
  el.href=url;
  el.target="_blank";el.rel="noopener";
  return el;
}
function action(text,callback,cls="link"){
  const button=node("button",text,cls);
  button.type="button";
  button.onclick=callback;
  return button;
}
function goHome(){
  location.hash="builder";
  $("builder").hidden=false;
}
function useTopic(topic,notes,run){
  if(busy || choosing) return;
  const wasDemo=$("provider").value==="demo";
  goHome();
  if(wasDemo){
    $("provider").value=info.models.length?"ollama":info.codex?"codex":"openai";
    $("provider").dispatchEvent(new Event("input",{bubbles:true}));
  }
  $("topic").value=topic;
  $("notes").value=notes;
  $("brief").open=!!notes;
  preview();
  if(wasDemo || $("submit").disabled) $("generation").open=true;
  if(!run || wasDemo || $("submit").disabled){
    $(wasDemo?"provider-button":"topic").focus();
    return;
  }
  if(form.reportValidity()){
    form.requestSubmit();
    $("message").scrollIntoView({block:"center"});
  }
}
function routeSettings(){
  const cfg=collect().settings;
  const demo=cfg.provider==="demo";
  $("route-provider").textContent=modelSummary();
  const level=info.levels[cfg.level];
  const sections=level.sections+" "+plural(level.sections,"раздел","раздела","разделов");
  $("route-blocks").textContent=[level.label,sections,$("counts").textContent].filter(Boolean).join(" · ");
  $("route-features").textContent=demo?"":toggles.filter(input=>input.checked && !["image","practice","quiz"].includes(input.id))
    .map(input=>input.labels[0].textContent).join(" · ");
  $("route-cost").textContent=demo?"Для своей темы выбери модель.":$("charge").textContent;
  $("suggest-map").disabled=busy || choosing || demo || !cfg.model;
  $("topic-info").textContent=demo?"Выбери текстовую модель в конструкторе.":"";
}
function topicRow(item){
  const row=node("div",null,"topic-row");
  const title=action(item.topic,()=>useTopic(item.topic,item.notes,false),"topic-link");
  title.title="Открыть в конструкторе";
  const run=$("provider").value!=="demo" && !!modelId() && !$("submit").disabled &&
      !$("credentials").querySelector("input:required:invalid");
  title.disabled=busy || choosing;
  row.append(title);
  if(run){
    const create=action("Создать",()=>useTopic(item.topic,item.notes,true));
    create.setAttribute("aria-label","Создать урок. "+item.topic);
    create.disabled=busy || choosing;
    create.title="Сразу создать урок с выбранными параметрами";
    row.append(create);
  }
  return row;
}
const expanded=new Map();
function renderUnits(){
  const query=$("find-topic").value.toLocaleLowerCase().trim();
  $("ideas").replaceChildren(...ideas.map(topicRow));
  $("units").replaceChildren();
  let i=0, group;
  const tracks=[...$("tracks").querySelectorAll("button")];
  for(const button of tracks) button.setAttribute("aria-pressed",String(!query && button.dataset.track===track));
  for(const unit of units){
    if(!query && unit.track!==track) continue;
    const matches=unit.topics.filter(t=>[unit.title,t].join(" ").toLowerCase().includes(query));
    if(!matches.length) continue;
    if(query && group!==unit.track){
      group=unit.track;
      $("units").append(node("h2",tracks.find(b=>b.dataset.track===group).textContent,"track-title"));
    }
    i++;
    const section=node("details",null,"unit");
    const heading=node(query?"h3":"h2",unit.title);
    const head=node("summary",null,"unit-head");
    head.append(heading,node("span",matches.length+" "+plural(matches.length,"тема","темы","тем"),"unit-count"));
    section.open=!!query || (expanded.get(unit) ?? i===1);
    section.ontoggle=()=>{if(section.isConnected && !query) expanded.set(unit,section.open)};
    section.append(head);
    for(const topic of matches) section.append(topicRow({topic,notes:unit.notes?.[topic] || unit.goal}));
    section.append(action("Ещё темы по разделу",()=>{
      $("suggestions").open=true;
      $("direction").value=unit.title;
      $("direction").focus();
      $("direction").scrollIntoView({block:"center"});
    },"more"));
    $("units").append(section);
  }
  if(!i) {
    $("units").append(node("p","Такой темы на карте пока нет."),action("Взять запрос как тему урока",()=>useTopic($("find-topic").value.trim(),"",false)));
  }
}
$("suggest-map").onclick=async()=>{
  if(choosing || busy) return;
  const {settings,keys}=collect();
  const provider=settings.provider;
  if(["openai","openrouter"].includes(provider) && !keys[provider] && !info.keys[provider]){
    goHome();
    $(provider).focus();
    return;
  }
  settings.topic=$("direction").value.trim() || (track==="classic"?"Классические методы NLP":"Современные LLM");
  settings.notes="";
  settings.image=false;
  choosing=true;
  $("suggest-map").disabled=$("fields").disabled=$("submit").disabled=true;
  $("topic-info").textContent="Подбираю пять тем…";
  ideas=[];
  renderUnits();
  try{
    const reply=await post("topics",{settings,keys:keys[provider]?{[provider]:keys[provider]}:{}});
    ideas=reply.topics;
    $("topic-info").textContent="Темы для «"+settings.topic+"». Нажми на название, чтобы уточнить урок.";
  }catch(e){$("topic-info").textContent=e.message}
  finally{
    if(keys[provider]) $(provider).value="";
    choosing=false;
    $("fields").disabled=$("suggest-map").disabled=false;
    $("submit").disabled=false;
    renderUnits();
  }
};
function depthLabel(name){
  const level=Object.keys(info.levels).find(key=>info.levels[key].name===name);
  return info.levels[level]?.label||name;
}
function renderBooks(){
  const q=$("find-lesson").value.trim().toLowerCase();
  $("books").replaceChildren();
  for(const [key,name] of [["saved","Созданные уроки"],["examples","Готовые примеры"]]){
    if(scope!=="all" && scope!==key) continue;
    const items=library[key].filter(x=>[x.topic,x.model,x.provider,x.effort,x.description,x.level,depthLabel(x.level)].join(" ").toLowerCase().includes(q));
    if(!items.length) continue;
    const head=node("div",null,"book-head");
    head.append(node("h2",name));
    if(key==="saved") head.append(node("span","Глубина"),node("span","Модель"),node("span","Дата создания"));
    $("books").append(head);
    for(const item of items){
      const row=link("",item.url);
      row.className="book";
      row.append(node("span",item.topic,"book-title"));
      if(item.description){
        row.append(node("span",item.description,"description"));
      }else{
        const effort=({false:"без рассуждения",true:"с рассуждением"})[item.effort]||item.effort;
        const model=item.provider==="demo"?"Демо":[item.model,effort].filter(Boolean).join(" · ");
        row.append(node("span",depthLabel(item.level)), node("span",model,"book-model"),node("span",item.date,"book-date"));
      }
      $("books").append(row);
    }
  }
  if(!$("books").children.length){
    if(q){
      $("books").append(node("p","В выбранном разделе ничего не найдено."),
        action("Сбросить поиск",()=>{$("find-lesson").value="";renderBooks();$("find-lesson").focus()}));
    }else{
      $("books").append(node("p","Пока нет сохранённых уроков."),action("Перейти в конструктор",goHome));
    }
  }
}
async function loadBooks(){
  $("refresh-library").disabled=true;
  try{
    library=await (await fetch("/library")).json();
    renderBooks();
  }catch(e){$("books").textContent="Не удалось загрузить библиотеку. Проверь подключение к конструктору."}
  finally{$("refresh-library").disabled=false}
}
function switchPage(){
  if(!info || !form.elements.level) return;
  const page=location.hash==="#library"?"library":location.hash==="#roadmap"?"roadmap":"builder";
  for(const a of document.querySelectorAll("nav a")){
    if(a.hash==="#"+page) a.setAttribute("aria-current","page");
    else a.removeAttribute("aria-current");
  }
  $("map").hidden=page!=="roadmap";
  $("shelf").hidden=page!=="library";
  $("builder").hidden=page!=="builder";
  if(page==="library") loadBooks();
  if(page==="roadmap"){
    routeSettings();renderUnits();
  }
  if(!busy && !form.contains(document.activeElement)) window.scrollTo(0,0);
}
$("pick-provider").onclick=()=>{
  goHome();
  $("generation").open=true;
  $("provider-button").focus();
};
$("find-topic").oninput=renderUnits;
$("find-lesson").oninput=()=>{if(library)renderBooks()};
$("refresh-library").onclick=loadBooks;
for(const group of ["tracks","collection"]){
  const buttons=$(group).querySelectorAll("button");
  for(const option of buttons) option.onclick=()=>{
    for(const b of buttons) b.setAttribute("aria-pressed",String(b===option));
    if(group==="tracks"){track=option.dataset.track;$("find-topic").value="";renderUnits()}
    else {scope=option.dataset.scope;if(library)renderBooks()}
  };
}
window.addEventListener("hashchange",switchPage);
document.addEventListener("form-ready",switchPage);
document.addEventListener("lesson-saved",()=>{if(!$("shelf").hidden) loadBooks()});
fetch("/roadmap.json").then(r=>r.json()).then(data=>{units=data;switchPage()})
  .catch(()=>{$("units").textContent="Не удалось загрузить карту тем."});
