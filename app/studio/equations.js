/* Typeset only text nodes. Model content is never interpreted as HTML. */
(()=>{
  function typeset(target,tex,display){
    const value=tex.trim().replace(/^\\\[|\\\]$|^\\\(|\\\)$|^\${1,2}|\${1,2}$/g,"");
    try {
      katex.render(value,target,{displayMode:display,trust:false,throwOnError:true,strict:"ignore",
                                maxSize:10,maxExpand:500,output:"htmlAndMathml"});
    } catch (error) {
      target.classList.add("math-error");
      target.textContent=value;
      target.title="Формулу нужно проверить";
    }
  }
  const main=document.querySelector("main");
  const walk=document.createTreeWalker(main,NodeFilter.SHOW_TEXT);
  const nodes=[];
  while(walk.nextNode()) {
    if(!walk.currentNode.parentElement.closest(".equation,script,style,svg,noscript")) nodes.push(walk.currentNode);
  }
  // A broken opener must never consume the next expression and the prose between them.
  const markup=/\\\(((?:(?!\\\().)+?)\\\)|\\\[([\s\S]+?)\\\]|\$\$([\s\S]+?)\$\$|\$([^\n$]+?)\$/g;
  for(const node of nodes) {
    // Some local JSON responses end a simple inline formula with a stray escaped quote and bracket.
    const repaired=new Set();
    const s=node.nodeValue.replace(/\\\(([^\\()\n"]{1,80})\\"\]/g,(_,formula)=>{
      repaired.add(formula);
      return "\\("+formula+"\\)";
    });
    const fragment=document.createDocumentFragment();
    let i=0;
    for(const match of s.matchAll(markup)){
      fragment.append(s.slice(i,match.index));
      const span=document.createElement("span");
      if(repaired.has(match[1])){
        span.title="Исправлен разделитель формулы. Проверь запись.";
        span.dataset.repaired="delimiter";
      }
      typeset(span,match[1]||match[2]||match[3]||match[4],!!(match[2]||match[3]));
      i=match.index+match[0].length;
      if(!match[2] && !match[3] && /[.,!?]/.test(s[i]||"")){
        span.style.whiteSpace="nowrap";
        span.append(s[i++]);
      }
      fragment.append(span);
    }
    if(i){fragment.append(s.slice(i));node.replaceWith(fragment)}
  }
  for(const box of main.querySelectorAll(".equation")) typeset(box,box.textContent,true);
  function fit(){
    for(const eq of document.querySelectorAll(".equation .katex-display")){
      if(!eq.clientWidth) continue;
      eq.style.fontSize="";
      if(eq.scrollWidth>eq.clientWidth){
        eq.style.fontSize=Math.max(.78,.97*eq.clientWidth/eq.scrollWidth)+"em";
      }
    }
  }
  document.fonts.ready.then(fit);
  main.addEventListener("toggle",fit,true);
  window.addEventListener("resize",fit);
})();
