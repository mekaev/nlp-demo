"use strict";
const $=id=>document.getElementById(id);
const contents=document.querySelector(".contents"), toc=contents.querySelector("nav");
const compact=matchMedia("(max-width: 960px)");
const handle=contents.querySelector("summary");
function adjustContents(){
  contents.open=!compact.matches;
  handle.tabIndex=compact.matches?0:-1;
  if(compact.matches) document.querySelector(".reading-tools").before(contents);
  else document.querySelector(".reader-layout").prepend(contents);
}
adjustContents();
compact.addEventListener("change",adjustContents);
document.addEventListener("pointerdown",event=>{
  if(compact.matches && !contents.contains(event.target)) contents.open=false;
});
document.addEventListener("keydown",event=>{
  if(event.key==="Escape" && compact.matches && contents.open){contents.open=false;handle.focus()}
});
if(location.protocol==="file:"){
  const brand=document.querySelector(".brand");
  brand.href="#start";
  brand.textContent="NLP в движении";
}
const shortcuts={terms:"Определения",qkv:"Запрос, ключ и значение",formula:"Формула внимания",
  numbers:"Числовой пример",diagram:"Схема",image:"Инфографика",interactive:"Эксперимент",
  practice:"Практика",quiz:"Тест",summary:"Итог"};
const chapters=[], navlinks=[];
let chapterNo=0, formulaNo=0;
function heading(node){
  const copy=node.cloneNode(true);
  copy.querySelectorAll(".katex-mathml").forEach(k=>k.remove());
  return copy.textContent.trim();
}
for(const block of document.querySelector("main").children){
  const link=document.createElement("a");
  if(block.classList.contains("part")){
    block.id="chapter-"+(++chapterNo);
    const number=document.createElement("span");
    number.textContent=String(chapterNo).padStart(2,"0");
    link.append(number,heading(block.querySelector("h2")));
  }else{
    if(!block.id && block.querySelector(".terms"))block.id="terms";
    let label=shortcuts[block.id];
    if(block.querySelector(".mathnote")){
      if(!block.id) block.id="formula";
      label="Формула "+(++formulaNo);
      const h=block.querySelector("h3");
      if(h && heading(h).length<=44)label=heading(h);
    }
    if(block.id==="gif") label=block.querySelector("canvas")?.getAttribute("aria-label") || "Разбор по шагам";
    if(!label) continue;
    link.className="shortcut";
    link.textContent=label;
  }
  link.href="#"+block.id;
  link.onclick=()=>{
    if(compact.matches){
      contents.open=false;
      block.tabIndex=-1;
      block.focus({preventScroll:true});
    }
  };
  toc.append(link);
  chapters.push(block);
  navlinks.push(link);
}
const progress=document.querySelector(".reading-progress");
const runningTitle=document.querySelector(".running-title"), title=document.querySelector(".intro h1");
const header=document.querySelector("header");
let current=-1;
function follow(){
  const link=navlinks[current];
  if(!link)return;
  const box=compact.matches?toc:contents;
  const item=link.getBoundingClientRect(), region=box.getBoundingClientRect();
  if(item.top<region.top || item.bottom>region.bottom)
    box.scrollTop+=item.top-region.top-box.clientHeight/3;
}
contents.addEventListener("toggle",()=>{if(contents.open)follow()});
function reading(){
  if(title) runningTitle.hidden=title.getBoundingClientRect().bottom>header.getBoundingClientRect().bottom;
  let idx=0;
  for(let i=0;i<chapters.length;i++){
    if(chapters[i].getBoundingClientRect().top<=Math.min(168,innerHeight/3))idx=i;
  }
  const remaining=document.documentElement.scrollHeight-innerHeight;
  if(scrollY>=remaining-2 && remaining>0)idx=chapters.length-1;
  if(current!==idx && navlinks.length){
    current=idx;
    for(const link of navlinks) link.removeAttribute("aria-current");
    navlinks[idx].setAttribute("aria-current","location");
    if(!compact.matches) follow();
  }
  progress.style.transform="scaleX("+Math.min(1,scrollY/Math.max(1,remaining))+")";
}
addEventListener("scroll",reading,{passive:true});
addEventListener("resize",reading);
function openReview(){
  if(location.hash==="#review" && $("review")) $("review").open=true;
}
addEventListener("hashchange",openReview);
addEventListener("load",()=>{
  openReview();
  if(location.hash) $(location.hash.slice(1))?.scrollIntoView();
  reading();
});

// Arrows follow the measured text boxes, including when fonts or viewport change.
const flow=$("diagram")?.querySelector("ol");
if(flow){
  const parallel=$("diagram").dataset.flow==="parallel";
  const boxes=[...flow.children];
  const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
  svg.setAttribute("aria-hidden","true");
  flow.before(svg);
  function connect(){
    svg.replaceChildren();
    const base=svg.getBoundingClientRect();
    const points=boxes.map(box=>{
      const r=box.getBoundingClientRect();
      return {x:r.left-base.left+r.width/2,top:r.top-base.top,bottom:r.bottom-base.top};
    });
    function arrow(from,to){
      const a=points[from],b=points[to],y=b.top-4,m=(a.bottom+y)/2;
      const end=b.x+(parallel&&to===3?(from===1?-20:20):0);
      const path=document.createElementNS(svg.namespaceURI,"path");
      path.setAttribute("d","M"+a.x+" "+a.bottom+" C"+a.x+" "+m+" "+end+" "+m+" "+end+" "+y+" m-5 -6 l5 6 5 -6");
      path.setAttribute("class","to-"+to);
      svg.append(path);
    }
    if(parallel){arrow(0,1);arrow(0,2);arrow(1,3);arrow(2,3)}
    else boxes.slice(1).forEach((_,i)=>arrow(i,i+1));
  }
  const watch=new ResizeObserver(connect);
  for(const node of [flow,...boxes])watch.observe(node);
}
if($("legacy-play")){
  const pic=$("legacy-film"), still=pic.src;
  $("legacy-play").onclick=()=>{
    const start=pic.src===still;
    pic.src=start?pic.dataset.motion:still;
    $("legacy-play").textContent=start?"Остановить":"Смотреть";
  };
}
const modes=[...document.querySelectorAll(".modes button")];
const paths=[...document.querySelectorAll(".paths path")];
modes.forEach((button,index)=>{
  button.onclick=()=>{
    paths.forEach((path,i)=>path.classList.toggle("active",i===index));
    for(const option of modes) {
      const current=button===option, panel=$(option.getAttribute("aria-controls"));
      option.setAttribute("aria-pressed",current);
      panel.hidden=!current;
      if(!current) panel.querySelector("details").open=false;
    }
  };
});
if (modes.length) modes[0].click();
// Only numbers and escaped text are read from the generated lesson.
const investigation=document.querySelector(".investigation");
if(investigation){
  const area=investigation;
  const rows=JSON.parse(area.dataset.values), answers=JSON.parse(area.dataset.answers);
  const settings=[...area.querySelectorAll(".settings button")];
  const guesses=[...area.querySelectorAll(".guesses button")];
  const measures=[...area.querySelectorAll(".measure")];
  const trials=area.querySelectorAll(".trial"), forecast=area.querySelector(".forecast");
  const verdict=area.querySelector(".verdict"), skip=area.querySelector(".skip");
  const format=new Intl.NumberFormat("ru-RU",{maximumSignificantDigits:5});
  let current=0;
  function showMetrics(i){
    if(!measures.length)return;
    area.querySelector(".measure-note").textContent=i?
      "Было → стало. Вертикальная черта показывает исходное значение.":"Исходные значения";
    measures.forEach((metric,j)=>{
      // Comparable quantities must share an axis, including its zero.
      const values=rows.flatMap(row=>row.filter((_,k)=>measures[k].dataset.unit===metric.dataset.unit));
      const first=rows[0][j], next=rows[i][j];
      const min=Math.min(0,...values), span=Math.max(0,...values)-min || 1;
      const position=n=>100*(n-min)/span+"%";
      const sameText=first!==next && format.format(first)===format.format(next);
      const label=n=>(sameText?String(n).replace(".",","):format.format(n))+metric.dataset.unit;
      metric.querySelector("b").textContent=i?label(first)+" → "+label(next):label(first);
      const bar=metric.querySelector("i");
      bar.style.left=position(Math.min(0,next));
      bar.style.width=100*Math.abs(next)/span+"%";
      const mark=metric.querySelector("em");
      mark.hidden=!i;
      mark.style.left=position(first);
    });
  }
  function select(i){
    current=i;
    settings.forEach((b,k)=>b.setAttribute("aria-pressed",k===i));
    guesses.forEach(b=>b.setAttribute("aria-pressed","false"));
    trials.forEach((t,k)=>t.hidden=i!==0 || k!==0);
    area.querySelector(".try-other").hidden=i!==0;
    forecast.hidden=i===0;
    skip.hidden=false;
    verdict.textContent="";
    showMetrics(0);
  }
  function reveal(guess){
    const correct=answers[current];
    guesses.forEach((b,k)=>b.setAttribute("aria-pressed",k===guess));
    verdict.textContent=guess===null?"Результат":guess===correct?"Прогноз верный":
      "Прогноз не совпал. Верный вариант – "+guesses[correct].textContent+".";
    skip.hidden=true;
    trials[current].hidden=false;
    showMetrics(current);
  }
  settings.forEach((b,i)=>b.onclick=()=>select(i));
  guesses.forEach((b,i)=>b.onclick=()=>reveal(i));
  skip.onclick=()=>reveal(null);
  select(0);
}

// Decimal and fractional input. Round the exact ratio with the same rule as Python.
function decimalAnswer(value, digits){
  const text=value.replace(/−/g,"-").replace(",",".").replace(/\s*\/\s*/g,"/");
  const match=/^([+-]?)(?:(\d+)\/(\d+)|(\d*)\.(\d+)|(\d+))$/.exec(text);
  if(!match)return null;
  const n=BigInt(match[2] || match[6] || match[4]+match[5]);
  const d=match[3]?BigInt(match[3]):10n**BigInt((match[5]||"").length);
  if(!d || (!digits && n%d))return null;
  const scaled=(n*10n**BigInt(digits)*2n+d)/(2n*d);
  const s=scaled.toString().padStart(digits+1,"0");
  const sign=scaled && match[1]==="-"?"-":"";
  return sign+(digits?s.slice(0,-digits)+"."+s.slice(-digits):s);
}
for(const form of document.querySelectorAll("#practice form.answer")){
  const key=JSON.parse(form.dataset.key), field=form.querySelector("input");
  const reply=form.querySelector(".reply");
  function reset(){
    reply.hidden=true;
    delete form.dataset.answer;
    field.removeAttribute("aria-invalid");
  }
  field.oninput=reset;
  form.onreset=()=>{
    reset();
    form.parentElement.querySelectorAll("details").forEach(d=>d.open=false);
    field.focus();
  };
  form.onsubmit=event=>{
    event.preventDefault();
    let value=field.value.trim();
    const numeric=form.dataset.kind==="number";
    if(numeric){
      if(form.querySelector(".answer-row span").textContent==="%")value=value.replace(/\s*%$/,"");
      value=decimalAnswer(value, Number(form.dataset.digits));
    }else{
      value=value.toLowerCase().replace(/ё/g,"е").replace(/\s+/g," ");
    }
    const ok=key.answers.includes(value), familiar=value===key.mistake;
    form.dataset.answer=String(ok);
    field.setAttribute("aria-invalid",String(!ok));
    reply.querySelector("strong").textContent=!value?
      (numeric?"Проверь формат числа и округление. Можно ввести дробь.":"Введи ответ перед проверкой."):
      ok?"Верно.":familiar?"Проверь ход решения.":
      (numeric?"Ответ не совпал. Проверь исходные данные и единицы.":"Проверь ответ и формулировку в условии.");
    reply.querySelector("p").hidden=!familiar;
    reply.hidden=false;
  };
}

const quizzes=[...document.querySelectorAll("#quiz form")];
function score(){
  const answered=quizzes.filter(q=>q.dataset.answer);
  const hits=answered.filter(q=>q.dataset.answer==="true");
  $("score").textContent="Верно "+hits.length+" из "+quizzes.length+" · осталось "+(quizzes.length-answered.length);
  $("retry").hidden=!quizzes.some(q=>q.querySelector("input:checked"));
}
function clear(form) {
  form.querySelector(".reply").hidden=true;
  delete form.dataset.answer;
  score();
}
for (const form of quizzes) {
  form.onchange=()=>clear(form);
  form.onsubmit=event=>{
    event.preventDefault();
    const correct=form.querySelector('input[value="'+form.dataset.correct+'"]');
    const reply=form.querySelector(".reply");
    form.dataset.answer=String(correct.checked);
    reply.hidden=false;
    const heading=reply.querySelector("strong");
    heading.textContent=correct.checked ? "Верно" : "Верный ответ – ";
    if(!correct.checked) {
      for(const child of correct.parentElement.childNodes)
        if(child!==correct) heading.append(child.cloneNode(true));
    }
    score();
  };
}
if (quizzes.length) {
  score();
  $("retry").onclick=()=>{
    quizzes.forEach(form=>{form.reset();clear(form)});
    location.hash="quiz";
    quizzes[0].querySelector("input").focus({preventScroll:true});
  };
}
if ($("delta")) {
  const format=(x,n=2)=>x.toFixed(n).replace(".",",").replace("-","−");
  function recalculate() {
    const n=Number($("delta").value), delta=n*Math.log(3)/100;
    const a=1/(1+Math.exp(-delta)), b=1-a;
    for(const b of document.querySelectorAll("[data-delta]"))
      b.setAttribute("aria-pressed",String(Number(b.dataset.delta)===n));
    $("mix").firstElementChild.style.width=(100*a)+"%";
    $("diff").textContent=({"100":"ln 3","-100":"−ln 3","0":"0"})[n] || format(delta);
    $("w1").textContent=format(100*a,1)+"%";
    $("w2").textContent=format(100*b,1)+"%";
    $("result").textContent=format(10*a)+" + "+format(2*b)+(n%100===0?" = ":" ≈ ")+format(10*a+2*b);
    $("why").textContent=n===0?"При равных оценках оба веса равны половине. Получилось среднее значений 10 и 2.":
      n>0?"У «Кот» выше оценка, значит, больше вес. Смесь ближе к 10.":
      "Теперь ключ «пса» получил больший вес. Смесь ближе к 2, хотя сами значения не менялись.";
  }
  $("delta").oninput=recalculate;
  for(const btn of document.querySelectorAll("[data-delta]")){
    btn.onclick=()=>{$("delta").value=btn.dataset.delta;recalculate()};
  }
  recalculate();
}
if($("strength")){
  const fixed=(x,n)=>x.toFixed(n).replace(".",",");
  function predict(){
    const scale=Number($("strength").value)/100;
    const adjustment=scale/(1+Math.exp(-1));
    const p=1/(1+Math.exp(1-2*adjustment));
    for(const b of document.querySelectorAll("[data-gain]"))
      b.setAttribute("aria-pressed",String(b.dataset.gain===$("strength").value));
    $("gain").value=fixed(scale,2);
    $("mix").firstElementChild.style.width=(100*p)+"%";
    $("w1").textContent=fixed(100*p,1)+"%";
    $("w2").textContent=fixed(100*(1-p),1)+"%";
    $("result").textContent=p>.5?"Заказ отправлен":"Заказ уже…";
    $("why").textContent="Логиты "+fixed(adjustment,3)+" и "+fixed(1-adjustment,3)+
      ". Потеря "+fixed(-Math.log(p),3)+" ната.";
  }
  $("strength").oninput=predict;
  for(const b of document.querySelectorAll("[data-gain]")){
    b.onclick=()=>{$("strength").value=b.dataset.gain;predict()};
  }
  predict();
}
