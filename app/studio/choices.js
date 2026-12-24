/* One keyboard-operable list for the generator's selects. The form remains the source of truth. */
function setupChoices(form){
  let active;
  for(const field of form.querySelectorAll("select")){
    const wrap=document.createElement("div"), trigger=document.createElement("button");
    const popup=document.createElement("div"),list=document.createElement("div");
    const filter=document.createElement("input"), label=field.labels[0];
    const id=field.id;
    field.before(wrap);
    wrap.className="choice";
    trigger.type="button";
    trigger.id=id+"-button";
    label.htmlFor=trigger.id;
    label.id=id+"-label";
    trigger.setAttribute("aria-labelledby",label.id+" "+trigger.id);
    trigger.setAttribute("aria-haspopup","listbox");
    trigger.setAttribute("aria-controls",id+"-list");
    trigger.setAttribute("aria-expanded","false");
    field.hidden=true;
    popup.className="choice-popup";
    popup.hidden=true;
    list.id=id+"-list";
    list.tabIndex=-1;
    list.setAttribute("role","listbox");
    list.setAttribute("aria-labelledby",label.id);
    filter.type="search";
    filter.placeholder="Поиск модели";
    filter.setAttribute("aria-label",filter.placeholder);
    filter.setAttribute("aria-controls",list.id);
    filter.setAttribute("role","combobox");
    filter.setAttribute("aria-expanded","true");
    popup.append(filter,list);
    wrap.append(trigger,popup);
    let at=0, options=[], focus;
    function sync(){
      const selected=field.selectedOptions[0];
      trigger.textContent=selected?.textContent||"Выбрать";
      trigger.title=trigger.textContent;
      trigger.disabled=field.disabled;
      if(!popup.hidden) close();
    }
    function close(){
      popup.hidden=true;
      trigger.setAttribute("aria-expanded","false");
      active=null;
    }
    function highlight(n){
      at=Math.max(0, Math.min(n,options.length-1));
      for(const row of list.children) row.classList.toggle("pointed",row===list.children[at]);
      const row=list.children[at];
      if(row&&options.length){
        focus.setAttribute("aria-activedescendant",row.id);
        list.scrollTop+=Math.min(0,row.offsetTop-list.scrollTop)+Math.max(0,row.offsetTop+row.offsetHeight-list.scrollTop-list.clientHeight);
      }else focus.removeAttribute("aria-activedescendant");
    }
    function choose(i){
      if(!options[i]) return;
      field.selectedIndex=options[i].index;
      close();
      field.dispatchEvent(new Event("input",{bubbles:true}));
      field.dispatchEvent(new Event("change",{bubbles:true}));
      trigger.focus({preventScroll:true});
    }
    function draw(){
      const term=filter.value.trim().toLowerCase();
      options=[...field.options].filter(o=>!o.disabled && (o.value!=="" || id==="effort"))
        .filter(o=>o.textContent.toLowerCase().includes(term));
      list.replaceChildren();
      options.forEach((o,i)=>{
        const row=document.createElement("div");
        row.textContent=o.textContent;
        row.id=id+"-opt-"+o.index;
        row.setAttribute("role","option");
        row.setAttribute("aria-selected",String(o.selected));
        row.onclick=()=>choose(i);
        list.append(row);
      });
      if(!options.length) list.textContent="Нет подходящих вариантов";
      highlight(options.findIndex(o=>o.selected));
    }
    function open(){
      active?.();
      active=close;
      trigger.setAttribute("aria-expanded","true");
      popup.hidden=false;
      filter.hidden=id!=="model" || field.options.length<10;
      filter.value="";
      focus=filter.hidden?list:filter;
      const rect=trigger.getBoundingClientRect();
      const above=innerHeight-rect.bottom<290 && rect.top>innerHeight-rect.bottom;
      popup.classList.toggle("above",above);
      popup.style.setProperty("--list-height",Math.max(94,Math.min(330,(above?rect.top:innerHeight-rect.bottom)-(filter.hidden?36:91)))+"px");
      popup.style.left=Math.min(0,innerWidth-rect.left-popup.offsetWidth-12)+"px";
      draw();
      focus.focus({preventScroll:true});
    }
    trigger.onclick=()=>popup.hidden?open():close();
    trigger.onkeydown=e=>{
      if(["ArrowDown","ArrowUp"].includes(e.key)){e.preventDefault();open()}
    };
    filter.oninput=e=>{e.stopPropagation();draw()};
    popup.onkeydown=e=>{
      if(e.key==="Tab"){close();return}
      if(e.key==="Escape"){close();trigger.focus()}
      else if(e.key==="Enter" || (e.key===" "&&filter.hidden)) choose(at);
      else if(e.key==="ArrowDown") highlight(at+1);
      else if(e.key==="ArrowUp") highlight(at-1);
      else if(e.key==="Home"&&filter.hidden) highlight(0);
      else if(e.key==="End"&&filter.hidden) highlight(options.length-1);
      else if(filter.hidden&&e.key.length===1) highlight(options.findIndex(o=>o.textContent.toLowerCase().startsWith(e.key.toLowerCase())));
      else return;
      e.preventDefault();
    };
    document.addEventListener("pointerdown",e=>{if(active===close&&!wrap.contains(e.target)) close()});
    field.addEventListener("input",sync);
    field.addEventListener("invalid",e=>{e.preventDefault();trigger.focus()});
    new MutationObserver(sync).observe(field,{childList:true,attributes:true,attributeFilter:["disabled"]});
    sync();
  }
}
