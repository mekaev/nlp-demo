"use strict";
const $ = id => document.getElementById(id);
const fmt = (n, digits = 3) => n.toLocaleString("ru-RU", { maximumFractionDigits: digits });
const pct = n => fmt(100*n, 1) + "%";
const colors = TOPIC.tokens.map((_, i) => getComputedStyle(document.documentElement).getPropertyValue("--c" + i).trim());
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)");
const fields = {T: $("temp"), p: $("cut"), u: $("draw")};
const state = () => Object.fromEntries(Object.entries(fields).map(([k, input]) => [k, Number(input.value)]));
let frame, last, timer, slide = 0;

// The five inputs have a fixed descending order. Temperature preserves that order.
function distribution({T, p, u}) {
  const logits = TOPIC.base.map(x => Math.log(x)/T);
  const exp = logits.map(x => Math.exp(x - logits[0]));
  const total = exp.reduce((sum, x) => sum + x, 0);
  const before = exp.map(x => x / total);
  let mass = 0, count = 0;
  while (count < before.length && mass < p - 1e-12) mass += before[count++];
  const after = before.map((x, i) => i < count ? x / mass : 0);
  let first = 0, index = 0;
  while (index < count - 1 && first + after[index] <= u + 1e-12) first += after[index++];
  return {before, after, mass, count, first, index};
}

function svg(tag, attributes, content = "") {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k,v] of Object.entries(attributes)) node.setAttribute(k, v);
  node.textContent = content;
  return node;
}

const keys = TOPIC.tokens.map((word, i) => {
  const label = document.createElement("div");
  label.className = "word";
  label.style.setProperty("--color", colors[i]);
  const name = document.createElement("b");
  name.textContent = word;
  label.append(name, document.createElement("small"));
  $("key").append(label);
  return label;
});

function ribbons({before,after,p,u}, phase) {
  const width = $("flow").clientWidth, height = $("flow").clientHeight, y1 = 36, y2 = height-40;
  const band = 31;
  const group = document.createDocumentFragment();
  let start=0, end=0;
  before.forEach((value,i) => {
    const a=start, b=start+width*value, c=end, d=end+width*after[i];
    const y = after[i] > 0 ? y2 : y1+(y2-y1)*.32;
    const finalLeft = after[i] > 0 ? c : (a+b)/2;
    const finalRight = after[i] > 0 ? d : (a+b)/2;
    const m = (y1+y)/2;
    const path = "M"+a+" "+y1+" C"+a+" "+m+" "+finalLeft+" "+m+" "+finalLeft+" "+y+
      " L"+finalRight+" "+y+" C"+finalRight+" "+m+" "+b+" "+m+" "+b+" "+y1+"Z";
    group.append(svg("path", {d:path, fill:colors[i], opacity:after[i] > 0 ? .24 : .13}));
    if (after[i] > 0 && phase < 1) {
      const t=phase, x=(a+b)/2, z=(c+d)/2;
      const cy=(1-t)**3*y1 + 3*(1-t)*t*m + t**3*y;
      group.append(svg("circle",{cx:x+(z-x)*t*t*(3-2*t),cy,r:4.5,fill:colors[i]}));
    }
    for (const [left, right, yPos, prob] of [[a,b,y1-band,value],[c,d,y2,after[i]]]) {
      const w = right-left;
      if (w < .01) continue;
      group.append(svg("rect",{x:left,y:yPos,width:w,height:band,fill:colors[i],rx:Math.min(4,w/3),
        stroke:"#fff","stroke-width":Math.min(1.3,w/4)}));
      const label = pct(prob);
      if (w > 10 + 7.6*label.length) {
        group.append(svg("text",{x:(left+right)/2,y:yPos+band/2+5,"text-anchor":"middle",
          fill:i<2 ? "#fff" : "#18253b"},label));
      }
    }
    start=b; end=d;
  });
  $("ribbons").replaceChildren(group);
  const threshold=Math.min(width-1,p*width), mark=u*width;
  $("markers").replaceChildren(
    svg("path",{d:"M"+threshold+" 0v11 M"+threshold+" "+(y1-5)+"v20",
      stroke:"#1c2847","stroke-width":2.4,"stroke-dasharray":"4 3"}),
    svg("path",{d:"M"+(mark-6)+" "+(y2-9)+"h12l-6 8Z",fill:"#192a47"}),
    svg("path",{d:"M"+mark+" "+(y2-4)+"v9 M"+mark+" "+(y2+band-5)+"v12",
      stroke:"#192a47","stroke-width":2.5}),
    svg("circle",{cx:mark,cy:height-2,r:3.6,fill:"#192a47"})
  );
  $("spot").style.left = Math.max(49, Math.min(mark, width-49)) + "px";
}

// Move between distributions without changing the exact values used to check answers.
function animate(target, motion) {
  cancelAnimationFrame(frame);
  const from = last || target;
  if (reduceMotion.matches || !motion) {
    last=target;
    ribbons(target,1);
    return;
  }
  const start = performance.now();
  function tick(time) {
    const t=Math.max(0, Math.min(1,(time-start)/520)), s=t*t*(3-2*t);
    const blend = (a,b) => a+(b-a)*s;
    last = { p:blend(from.p,target.p),u:blend(from.u,target.u) };
    for (const key of ["before","after"]) last[key]=from[key].map((x,i)=>blend(x,target[key][i]));
    if (t===1) last=target;
    ribbons(last,t);
    if (t<1) frame=requestAnimationFrame(tick);
  }
  frame=requestAnimationFrame(tick);
}

function show(next, motion=true) {
  for (const [key, input] of Object.entries(fields)) {
    input.value=next[key];
    $(input.id+"-n").textContent=fmt(+input.value);
    input.style.setProperty("--at", (+input.value-input.min)/(input.max-input.min)*100+"%");
  }
  const {T,p,u}=state();
  const {before, after, mass, count, first, index}=distribution({T,p,u});
  $("chosen").textContent=TOPIC.tokens[index];
  $("chosen").style.backgroundColor=colors[index]+"30";
  $("threshold").textContent="порог top-p · "+pct(p);
  $("spot").textContent="u = "+fmt(u);
  keys.forEach((key,i)=>{
    key.classList.toggle("dropped",i>=count);
    key.querySelector("small").textContent=pct(before[i])+" → "+pct(after[i]);
  });
  const result="Модель оставила "+count+" из 5 слов. Их суммарный шанс до пересчёта – "+pct(mass)+
    ". Метка "+fmt(u)+" попала на участок \""+TOPIC.tokens[index]+"\" от "+fmt(first,4)+" до "+fmt(first+after[index],4)+".";
  $("outcome").textContent=result;
  $("graph-desc").textContent=result+" Чёрный пунктир – порог top-p, сплошная метка – число u.";
  animate({before, after, p, u},motion);
}

function stop() {
  clearTimeout(timer);
  timer=null;
  $("play").querySelector("span").textContent="Три температуры";
  $("play-icon").setAttribute("d","M7 5L18 12 7 19Z");
}
function play() {
  if (timer) { stop(); return; }
  slide=0;
  $("play").querySelector("span").textContent="Остановить";
  $("play-icon").setAttribute("d","M6 5H9V19H6ZM15 5H18V19H15Z");
  function next() {
    show({...TOPIC.default,T:[.5,1,2][slide++]});
    if (slide===3) stop();
    else timer=setTimeout(next,2200);
  }
  next();
}
$("play").onclick=play;
$("replay").onclick=()=>{stop();play();};
$("reset").onclick=()=>{stop();show(TOPIC.default);};
$("random").onclick=()=>{
  stop();
  show({...state(),u:Math.floor(Math.random()*1000)/1000});
};
Object.values(fields).forEach(input=>{
  input.oninput=()=>{stop();show(state(),false);};
  input.onchange=()=>show(state());
});
window.addEventListener("resize",()=>show(state(),false));
show(TOPIC.default);

const rows=TOPIC.tokens.map((word,i)=>{
  const row=document.createElement("div"), track=document.createElement("i");
  const bar=document.createElement("span");
  bar.style.backgroundColor=colors[i];
  track.append(bar);
  row.append(word,track,document.createElement("b"));
  $("bars").append(row);
  return row;
});
function compare(T) {
  const {before}=distribution({T,p:1,u:0});
  rows.forEach((row,i)=>{
    row.querySelector("span").style.width=pct(before[i]).replace(",",".");
    row.querySelector("b").textContent=pct(before[i]);
  });
  document.querySelectorAll("[data-value]").forEach(b=>b.setAttribute("aria-pressed",+b.dataset.value===T));
  const ratio=Math.round(before[0]/before[3]);
  $("contrast").textContent='Слово "диване" в '+ratio+(ratio===16 ? " раз" : " раза")+' вероятнее слова "полке". '+
    (T===1 ? "Попробуй уменьшить или увеличить T." : "Порядок слов сохранился.");
}
document.querySelectorAll("[data-value]").forEach(b=>b.onclick=()=>compare(+b.dataset.value));
compare(1);

const forms=[...document.querySelectorAll("form")];
function progress() {
  const complete=forms.filter(f=>f.dataset.result);
  const right=complete.filter(f=>f.dataset.result==="yes").length;
  $("score").textContent="Отвечено "+complete.length+" из "+forms.length+" · верно "+right;
}
function clearFeedback(form) {
  delete form.dataset.result;
  form.querySelector(".feedback").textContent="";
  form.querySelectorAll("label").forEach(l=>l.classList.remove("correct","wrong"));
  const link=form.querySelector(".trycase");
  if (link) link.hidden=true;
}
forms.forEach(form=>{
  form.addEventListener("change",()=>{clearFeedback(form);progress();});
  form.onsubmit=event=>{
    event.preventDefault();
    const selected=form.querySelector(":checked");
    const ok=selected.value===form.dataset.key;
    form.dataset.result=ok?"yes":"no";
    form.querySelectorAll("input").forEach(item=>{
      item.parentNode.classList.toggle("correct",item.value===form.dataset.key);
      item.parentNode.classList.toggle("wrong",item.checked && !ok);
    });
    const text=form.querySelector(".feedback");
    text.classList.toggle("miss",!ok);
    const correct=form.querySelector('input[value="'+form.dataset.key+'"]').parentNode.textContent.trim();
    text.textContent=(ok ? "Верно. " : "Верный ответ – "+correct.replace(/\.$/,"")+". ")+form.dataset.explanation;
    const link=form.querySelector(".trycase");
    if (link) link.hidden=false;
    progress();
  };
});
document.querySelectorAll(".trycase").forEach(link=>{
  link.onclick=()=>{
    stop();show(TOPIC.cases[+link.dataset.case]);
    $("return").href="#"+link.closest("form").id;
    $("return").hidden=false;
  };
});
$("again").onclick=()=>{
  forms.forEach(f=>{f.reset();clearFeedback(f);});
  document.querySelectorAll("form details").forEach(d=>d.open=false);
  $("return").hidden=true;
  progress(); location.hash="practice"; forms[0].querySelector("input").focus({preventScroll:true});
};
const links=[...document.querySelectorAll("nav a")];
function readPosition() {
  $("reading").style.width=(scrollY/(document.documentElement.scrollHeight-innerHeight)*100)+"%";
  const current=links.filter(link=>document.querySelector(link.hash).getBoundingClientRect().top<=145).pop();
  links.forEach(l=>l.classList.toggle("active",l===current));
}
addEventListener("scroll",readPosition,{passive:true});
readPosition();
