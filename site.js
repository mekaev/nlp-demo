"use strict";
const byId=id=>document.getElementById(id);
const select=selector=>Array.from(document.querySelectorAll(selector));
const base=[.4,.25,.2,.1,.05];
const range=byId('temperature');
const bars=select('.branches path');
const labels=select('.chances text');
const endpoints=select('.nodes circle').slice(1);
const words=select('.tokens text').map(t=>t.textContent);
const percent=x=> (100*x).toLocaleString('ru-RU',{maximumFractionDigits:1})+'%';
function update(){
  const t=Number(range.value);
  const weights=base.map(x=>Math.pow(x,1/t));
  const sum=weights.reduce((a,b)=>a+b,0);
  const prob=weights.map(w=>w/sum);
  byId('temp').textContent=t.toFixed(2).replace('.',',');
  range.style.setProperty('--left',100*(t-.5)/1.5+'%');
  prob.forEach((v,i)=>{
    labels[i].textContent=percent(v);
    bars[i].setAttribute('stroke-width',1+33*v);
    endpoints[i].setAttribute('r',3.3+14*v);
  });
  byId('tree-desc').textContent=words.map((w,i)=>w+' '+percent(prob[i])).join(', ');
  byId('hint').textContent=t===1?'Что будет с шансом слова "клавиатуре", если повысить температуру?':
    t>1?'Шансы сблизились. Вероятность слова "клавиатуре" выросла с 5% до '+percent(prob[4])+'.':
    'Лидер стал заметнее. Вероятность слова "диване" выросла с 40% до '+percent(prob[0])+'.';
  byId('explore').href='lessons/sampling.html'+(t===1?'':'?T='+t+'#lab');
}
range.addEventListener('input',update);
byId('reset').onclick=()=>{range.value='1';update()};
update();
const stages=select('.stages button');
function step(number,focus=false){
  stages.forEach((button,j)=>{
    button.setAttribute('aria-expanded',String(j===number));
    byId(button.getAttribute('aria-controls')).hidden=j!==number;
  });
  if(focus)stages[number].focus({preventScroll:true});
}
stages.forEach((b,j)=>b.onclick=()=>step(j));
select('[data-step]').forEach(b=>b.onclick=()=>step(+b.dataset.step,true));
const options=select('.k button');
const rows=select('.probabilities div');
function smooth(k){
  options.forEach(b=>b.setAttribute('aria-pressed',String(+b.textContent===k)));
  const total=4+3*k;
  [3,1,0].forEach((v,j)=>{
    const p=(v+k)/total;
    rows[j].querySelector('span').style.setProperty('--chance',(100*p)+'%');
    rows[j].querySelector('b').textContent=percent(p);
  });
  const sign=(1000*k)%total===0?' = ':' ≈ ';
  byId('calculation').textContent='Сумма счётчиков равна 4 + 3 × '+k+' = '+total+'. Шанс слова "воду" равен '+k+' / '+total+sign+percent(k/total)+'.';
}
options.forEach(b=>b.onclick=()=>smooth(+b.textContent));
smooth(1);
const root=document.documentElement;
const pages=select('.page');
const player=document.querySelector('.player');
let page=-1;
function render(){
  const wasShowing=page>=0;
  page=pages.findIndex(s=>location.hash==='#show/'+s.id);
  const active=page>=0;
  root.classList.toggle('show',active);
  player.hidden=!active;
  pages.forEach((s,j)=>{s.hidden=active&&j!==page});
  if(active){
    byId('count').textContent=(page+1)+' / '+pages.length;
    byId('prev').disabled=page===0;
    byId('next').textContent=page===pages.length-1?'Завершить':'Дальше';
    document.title=pages[page].querySelector('h1,h2').innerText.replace(/\s+/g,' ')+' – NLP в движении';
    window.scrollTo(0,0);
    if(!wasShowing)byId('next').focus({preventScroll:true});
  }else if(wasShowing){
    document.title='NLP в движении – интерактивные уроки';
    (byId(location.hash.slice(1))||pages[0]).scrollIntoView({behavior:'instant'});
    byId('present').focus({preventScroll:true});
  }
}
function go(next){
  const toShow=next>=0&&next<pages.length;
  const hash=toShow?'#show/'+pages[next].id:'#'+pages[page].id;
  history.replaceState(null,'',hash);
  render();
}
byId('next').onclick=()=>go(page+1);
byId('prev').onclick=()=>go(page-1);
byId('exit').onclick=()=>go(-1);
document.addEventListener('keydown',e=>{
  if(page<0||e.altKey||e.ctrlKey||e.metaKey||e.shiftKey)return;
  if(e.key==='Escape'){go(-1);return}
  if(e.target.matches?.('input,textarea,select'))return;
  if(e.key==='ArrowRight'||e.key==='PageDown'){e.preventDefault();go(page+1)}
  if(e.key==='ArrowLeft'||e.key==='PageUp'){e.preventDefault();if(page>0)go(page-1)}
});
window.addEventListener('hashchange',render);
window.addEventListener('pageshow',()=>{update();render()});
render();
