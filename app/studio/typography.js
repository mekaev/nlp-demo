(()=>{
  const host=document.querySelector('[data-type-settings]');
  const key="nlp-reader-type";
  const root=document.documentElement;
  const theme=document.getElementById("theme");
  const moon='<path d="M20 14A9 9 0 0 1 10 4a8.5 8.5 0 1 0 10 10Z"/>';
  const sun='<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/>';
  let prefs={font:"serif",size:0};
  host.innerHTML='<summary aria-label="Шрифт и размер текста" title="Оформление текста">Аа</summary>'+
    '<div class="type-panel"><strong>Оформление текста</strong>'+
    '<div role="group" aria-label="Шрифт"><button type="button" data-font="serif">Serif</button>'+
    '<button type="button" data-font="sans">Sans</button>'+
    '<button type="button" data-font="mono">Mono</button></div>'+
    '<div class="size-row"><button type="button" aria-label="Уменьшить шрифт">А−</button>'+
    '<output aria-live="polite"></output><button type="button" aria-label="Увеличить шрифт">А+</button></div></div>';
  const down=host.querySelector('.size-row button'), up=host.querySelector('.size-row button:last-child');
  const fonts=host.querySelectorAll('button[data-font]');
  function apply(){
    root.dataset.font=prefs.font;
    if(theme){
      root.dataset.theme=prefs.dark ? "dark" : "light";
      theme.title=prefs.dark ? "Включить светлую тему" : "Включить тёмную тему";
      theme.setAttribute("aria-label",theme.title);
      theme.innerHTML='<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+(prefs.dark?sun:moon)+'</svg>';
    }
    root.style.setProperty("--type-scale",1+prefs.size*.1);
    fonts.forEach(button=>button.setAttribute("aria-pressed",String(prefs.font===button.dataset.font)));
    down.disabled=prefs.size<=-1;
    up.disabled=prefs.size>=3;
    host.querySelector("output").value=(100+prefs.size*10)+" %";
    window.dispatchEvent(new Event('resize'));
  }
  function load(){
    try{
      const data=JSON.parse(localStorage.getItem(key));
      if(data && ['serif','sans','mono'].includes(data.font) && Number.isInteger(data.size) && data.size>=-1 && data.size<=3) prefs=data;
    } catch { /* Offline documents may only have per-page preferences. */ }
    apply();
  }
  function save(){
    apply();
    try{localStorage.setItem(key,JSON.stringify(prefs))}
    catch{host.querySelector('output').title="Действует в этой вкладке"}
  }
  if(theme) theme.onclick=()=>{prefs.dark=!prefs.dark;save()};
  fonts.forEach(button=>button.onclick=()=>{prefs.font=button.dataset.font;save()});
  down.onclick=()=>{prefs.size--;save()};
  up.onclick=()=>{prefs.size++;save()};
  document.addEventListener("pointerdown",e=>{if(!host.contains(e.target)) host.open=false});
  document.addEventListener("keydown",e=>{
    if(e.key==="Escape"&&host.open){host.open=false;host.querySelector("summary").focus()}
  });
  window.addEventListener("storage",e=>{if(e.key===key) load()});
  load();
})();
