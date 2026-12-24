"use strict";
const $=id=>document.getElementById(id);
const form=$("lesson-form");
const providerNames={demo:"Демо",codex:"Codex CLI",ollama:"Ollama",openai:"OpenAI",openrouter:"OpenRouter"};
const toggles=[...form.querySelectorAll('input[type="checkbox"]')];
const models={openai:"gpt-5-mini",openrouter:"openai/gpt-5-mini",codex:"gpt-6.2-sol"};
let info, previous, custom, busy=false;
const plural=(n,one,few,many)=>n===1 ? one : n>=2 && n<=4 ? few : many;

const catalogs={}, selection={}, previousEffort={};
let reloadTicket=0;
const modelId=()=>$("model").value==="manual"?$("remote").value.trim():$("model").value;
function setProvider() {
  const name=$("provider").value, demo=name==="demo";
  reloadTicket++;
  if(demo && previous!==name) {
    custom={topic:$("topic").value,notes:$("notes").value,image:$("image").checked};
    $("topic").value=info.topic;
    $("notes").value="";
    $("image").checked=false;
  } else if(!demo && previous==="demo") {
    $("topic").value=custom.topic;
    $("notes").value=custom.notes;
    $("image").checked=custom.image;
  }
  $("brief").hidden=demo;
  $("own-topic").hidden=!demo;
  $("topic").readOnly=demo;
  $("models").hidden=$("model").disabled=$("reasoning").hidden=demo;
  $("refresh-models").disabled=false;
  previous=name;
  $("image-option").hidden=demo;
  $("model-state").textContent="";
  fillModels(name);
  if(!demo && !catalogs[name] && (name!=="openai" || info.keys.openai || $("openai").value)) refreshModels();
}

function fillModels(name, wanted=selection[name]) {
  const list=catalogs[name]||[];
  const sel=$("model");
  sel.replaceChildren();
  for(const item of list) sel.add(new Option(item.id,item.id));
  const remote=["openai","openrouter"].includes(name);
  if(remote) sel.add(new Option("Другая модель…","manual"));
  if(!sel.options.length) sel.add(new Option("Нет доступных моделей",""));
  const target=wanted||models[name];
  if(list.some(x=>x.id===target)) sel.value=target;
  else if(wanted && wanted!=="manual") {
    sel.add(new Option("Модель недоступна · выбери другую",""),0);
    sel.value="";
  } else if(remote && (wanted==="manual" || !list.length)) sel.value="manual";
  else if(name==="codex" && list.length && !list.some(x=>x.id==="gpt-6.2-sol")){
    sel.add(new Option("Выбери модель",""),0);
    sel.value="";
  }
  $("remote").value=models[name]||"";
  chooseModel();
}

function chooseModel(){
  const name=$("provider").value;
  const manual=$("model").value==="manual";
  $("remote").hidden=$("remote").disabled=!manual;
  $("remote").required=manual;
  const item=catalogs[name]?.find(m=>m.id===modelId());
  const choices=item?.efforts || (manual ? ["low","medium","high"] : []);
  const effort=$("effort");
  const suffix=item?.default?" · "+(item.default==="false"?"без рассуждений":item.default):"";
  effort.replaceChildren(new Option(choices.length?"Авто"+suffix:"Выбирает модель",""));
  effort.disabled=!choices.length;
  for (const id of choices) effort.add(new Option(({false:"Выключено",true:"Включено"})[id]||id,id));
  const previous=previousEffort[name+"/"+modelId()];
  if(choices.includes(previous)) effort.value=previous;
  if($("effort").value && !$("model").value) effort.value="";
  if($("model").value && catalogs[name]) selection[name]=$("model").value;
}

async function refreshModels(){
  const name=$("provider").value;
  if(name==="openai" && !info.keys.openai && !$("openai").value.trim()){
    $("model-state").textContent="Укажи ключ OpenAI и нажми «Обновить»";
    $("openai").focus();
    return;
  }
  const ticket=++reloadTicket;
  $("refresh-models").disabled=true;
  $("model-state").textContent="Получаю список моделей…";
  try{
    const keys=name==="openai"?{openai:$("openai").value}:{};
    const data=await post("models",{provider:name,keys});
    if(ticket!==reloadTicket) return;
    const wanted=selection[name];
    catalogs[name]=data.models;
    fillModels(name,wanted);
    const count=data.models.length;
    $("model-state").textContent=count ? ""
      : "Моделей не найдено. Проверь подключение.";
  }catch(e){
    if(ticket===reloadTicket) $("model-state").textContent=e.message+(catalogs[name]?" Оставил предыдущий список.":"");
  }finally{
    if(ticket===reloadTicket){
      $("refresh-models").disabled=false;
      if($("ready").hidden) preview();
      if(!$("model").value) $("generation").open=true;
      if(!$("map").hidden){routeSettings();renderUnits()}
    }
  }
}

function collect(){
  const provider=$("provider").value;
  const settings={provider,topic:$("topic").value,notes:$("notes").value,
    model:provider==="demo"?"":modelId(),effort:$("effort").value,
    level:form.elements.level.value,image_provider:$("image").checked?$("image_provider").value:""};
  for(const field of toggles) settings[field.id]=field.checked;
  const keys={};
  for(const id of ["openai","openrouter"]) if(!$(id).disabled && $(id).value) keys[id]=$(id).value;
  return {settings,keys};
}
function generationError(event){
  const error=new Error(event.error);
  error.report=event.report;
  return error;
}

function reportLink(path){
  if(!path) return;
  const link=document.createElement("a");
  link.href=path;
  link.target="_blank";
  link.rel="noopener";
  link.textContent="Отчёт о сборке";
  $("message").append(" ",link);
}

async function post(path,data,onStage){
  const headers={"Content-Type":"application/json"};
  if(onStage) headers.Accept="application/x-ndjson";
  const res=await fetch("/"+path,{method:"POST",headers,body:JSON.stringify(data)});
  if(onStage && res.headers.get("content-type")?.includes("application/x-ndjson")){
    // Both UTF-8 characters and JSON records can span network chunks.
    const stream=res.body.pipeThrough(new TextDecoderStream()).getReader();
    const interrupted=()=>{throw Error("Связь прервалась. Проверь библиотеку перед повторной отправкой.")};
    let tail="";
    while(true){
      const {done,value}=await stream.read().catch(interrupted);
      if(done) interrupted();
      const lines=(tail+value).split("\n");
      tail=lines.pop();
      for(const line of lines){
        const event=JSON.parse(line);
        if(event.error) throw generationError(event);
        if(event.stage) onStage(event.stage);
        if(event.url) return event;
      }
    }
  }
  if(!res.headers.get("content-type")?.includes("application/json")) throw Error("Сервер отклонил запрос.");
  const answer=await res.json();
  if(!res.ok) throw generationError(answer);
  return answer;
}

function credentials(name) {
  const demo=name==="demo", image=$("image").checked;
  $("image-source").hidden=$("image_provider").disabled=demo || !image;
  const paidImage=image && !demo && $("image_provider").value==="openai";
  const needed=[];
  if(name==="openrouter") needed.push("openrouter");
  if(name==="openai" || paidImage) needed.push("openai");
  for(const key of ["openai","openrouter"]) {
    const active=needed.includes(key);
    $(key+"-box").hidden=$(key).disabled=!active;
    $(key).required=active && !info.keys[key];
    $(key).placeholder=info.keys[key] ? "Уже задан в окружении" : "Введите ключ для запроса";
    if(!active) $(key).value="";
  }
  $("credentials").hidden=!needed.length;

  const costs=[];
  if(name==="openrouter" || name==="openai") costs.push(providerNames[name]);
  if(paidImage) costs.push("GPT Image");
  $("charge").hidden=!costs.length;
  $("charge").textContent=costs.length ? "Платный API · "+costs.join(" и ") : "";
}

function modelSummary(){
  const name=$("provider").value;
  if(name==="demo") return "Демо без модели";
  const effort=$("effort");
  const mode=effort.value?effort.selectedOptions[0].textContent:"";
  const model=modelId() || ($("refresh-models").disabled?"Загрузка…":"Выбери модель");
  return [providerNames[name],model,mode].filter(Boolean).join(" · ");
}

function preview() {
  if(!info || busy) return;
  const provider=$("provider").value, demo=provider==="demo";
  credentials(provider);
  const level=info.levels[form.elements.level.value];
  $("brief").querySelector("summary").textContent=$("notes").value.trim()?"Пожелания к уроку":"Добавить пожелания";
  $("model-brief").textContent=modelSummary();
  const counts=[];
  function count(n,text) { counts.push(n+" "+text) }
  if($("practice").checked) count(level.practice,plural(level.practice,"задание","задания","заданий"));
  if($("quiz").checked) count(level.quiz,plural(level.quiz,"вопрос","вопроса","вопросов"));
  if($("image").checked) counts.push("инфографика ("+$("image_provider").selectedOptions[0].textContent+")");
  $("counts").textContent=counts.join(" · ");
  $("ready").hidden=$("problem").hidden=true;
  $("action").textContent=demo?"Собрать демоурок":"Создать урок";
  $("submit").hidden=false;
  $("submit").disabled=(!demo && !$("model").value) || (provider==="codex" && !info.codex);
  $("message").textContent="";
  if($("submit").disabled && !$("refresh-models").disabled){
    $("generation").open=true;
    if(provider==="codex" && !info.codex) $("model-state").textContent="Codex CLI не найден";
  }
}

function result(data) {
  $("open").href=data.url+"index.html";
  $("charge").hidden=true;
  $("submit").hidden=true;
  $("ready").hidden=false;
  $("message").textContent="Урок сохранён в библиотеке.";
  if(data.review){
    const review=document.createElement("a");
    review.href=$("open").href+"#review";
    review.target="_blank";
    review.rel="noopener";
    review.textContent="Что проверил агент";
    $("message").append(" ",review);
  }
  reportLink(data.report);
  if(data.warnings.length) {
    $("problem").textContent=data.warnings.join(" ");
    $("problem").hidden=false;
  }
  if(!$("builder").hidden) $("open").focus();
}

form.onsubmit=async event=>{
  event.preventDefault();
  if(busy || !info || $("submit").hidden) return;
  const {settings,keys}=collect();
  busy=true;
  $("fields").disabled=$("submit").disabled=$("problem").hidden=true;
  $("submit").setAttribute("aria-busy","true");
  $("message").textContent="Отправляю запрос…";
  $("message").scrollIntoView({block:"nearest"});
  try {
    const data=await post("generate",{settings,keys},stage=>{
      $("message").textContent=stage+"…";
    });
    result(data);
    document.dispatchEvent(new Event("lesson-saved"));
  } catch(e) {
    $("problem").hidden=false;
    $("problem").textContent=e instanceof TypeError ? "Сервер недоступен. Проверь, запущен ли конструктор." : e.message;
    $("action").textContent="Попробовать ещё раз";
    $("message").textContent="";
    reportLink(e.report);
  } finally {
    busy=false;
    $("submit").removeAttribute("aria-busy");
    $("openai").value=$("openrouter").value="";
    $("fields").disabled=$("submit").disabled=false;
    if(!$("map").hidden){routeSettings();renderUnits()}
  }
};

async function init() {
  info=await (await fetch("/config")).json();
  $("refresh-models").onclick=refreshModels;
  $("provider").value=info.models.length?"ollama":"demo";
  $("image_provider").options[0].disabled=!info.codex;
  $("image_provider").value=info.codex ? "codex" : "openai";
  for(const [id,level] of Object.entries(info.levels)) {
    const label=document.createElement("label"),radio=document.createElement("input"),note=document.createElement("span");
    radio.type="radio";
    radio.name="level";
    radio.value=id;
    radio.checked=id==="standard";
    note.textContent=level.sections+" "+plural(level.sections,"раздел","раздела","разделов");
    label.append(radio,level.label,note);
    $("levels").append(label);
  }
  $("fields").disabled=false;
  setProvider();
  setupChoices(form);
  preview();
  form.oninput=event=>{
    const key=event.target.id, provider=$("provider").value;
    if(key==="provider") setProvider();
    if(key==="model") chooseModel();
    if(key==="remote"){models[provider]=$("remote").value;selection[provider]="manual";chooseModel()}
    if(key==="effort") previousEffort[provider+"/"+modelId()]=$("effort").value;
    preview();
  };
  document.dispatchEvent(new Event("form-ready"));
  $("again").onclick=()=>{preview();$("submit").focus()};
  form.addEventListener("invalid",event=>{
    const panel=event.target.closest("details");
    if(panel) panel.open=true;
  },true);
  $("own-topic").onclick=()=>{
    $("generation").open=true;
    $("provider-button").focus();
    $("provider-button").click();
  };
}
init().catch(()=>{
  $("problem").textContent="Не удалось загрузить настройки";
  $("problem").hidden=false;
  $("message").textContent="Проверь, что конструктор запущен, и обнови страницу.";
});
