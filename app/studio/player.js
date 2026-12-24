/* A time-based diagram. The lesson supplies geometry and plain text only. */
(()=>{
  const canvas=document.getElementById("film"), ctx=canvas.getContext("2d");
  const scene=JSON.parse(canvas.dataset.scene);
  const el=id=>document.getElementById(id), play=el("play"), seek=el("seek");
  const caption=document.querySelector(".motion .explain");
  ctx.setTransform(2,0,0,2,0,0);
  ctx.lineCap="round";
  ctx.textAlign="center";
  ctx.textBaseline="middle";
  const clamp=f=>Math.min(1,Math.max(0,f));
  const ease=f=>f*f*(3-2*f);
  const mix=(a,b,t)=>a+(b-a)*t;
  function paint(node,opacity=1,enter=1){
    if(opacity<=0) return;
    const {x,y,w,h,shape,color,lines}=node;
    const ink="rgb("+color.join(",")+")";
    ctx.globalAlpha=opacity;
    ctx.strokeStyle=ink;
    ctx.fillStyle=ink;
    if(shape==="line" || shape==="arrow"){
      const dx=w*enter,dy=h*enter, len=Math.hypot(dx,dy);
      if(len<1)return;
      ctx.lineWidth=Math.min(5,len/5);
      ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(x+dx,y+dy);ctx.stroke();
      if(shape==="arrow"){
        const ux=dx/len,uy=dy/len,n=Math.min(20,len*.78);
        ctx.beginPath();ctx.moveTo(x+dx,y+dy);
        ctx.lineTo(x+dx-n*(ux+.47*uy),y+dy-n*(uy-.47*ux));
        ctx.lineTo(x+dx-n*(ux-.47*uy),y+dy-n*(uy+.47*ux));
        ctx.fill();
      }
      return;
    }
    if(shape!=="text"){
      ctx.beginPath();
      if(shape==="ellipse")ctx.ellipse(x+w/2,y+h/2,w/2,h/2,0,0,Math.PI*2);
      else ctx.roundRect(x,y,w,h,Math.min(15,w/4,h/4));
      ctx.lineWidth=3;
      if(shape==="solid") ctx.fill();
      else if(lines){
        ctx.fillStyle="rgb("+color.map(c=>Math.round(230+.1*c)).join(",")+")";
        ctx.fill();
      }
      ctx.stroke();
    }
    if(!lines) return;
    ctx.fillStyle=shape==="solid"?"#fff":ink;
    ctx.font="bold "+node.size+"px Arial,sans-serif";
    ctx.save();
    ctx.translate(x+w/2,y+h/2);
    if(node.vertical)ctx.rotate(-Math.PI/2);
    const lineWidth=Math.max(2,(node.vertical?h:w)-5);
    lines.forEach((s,i)=>ctx.fillText(s,0,(i-(lines.length-1)/2)*node.pitch+node.size*.035,lineWidth));
    ctx.restore();
  }
  // Start removing outgoing marks before the incoming ones cross their paths.
  function between(a,b,u){
    const t=ease(u);
    if(!a || !b || a.shape!==b.shape){
      if(a) paint(a,1-ease(clamp(u*2.35)));
      if(b){
        const pct=ease(clamp((u-(a ? .38 : .05))/(a ? .62 : .95)));
        const enter={...b};
        if(!["line","arrow"].includes(b.shape)){
          const zoom=.78+.22*pct;
          enter.x+=b.w*(1-zoom)/2;enter.y+=b.h*(1-zoom)/2;
          enter.w*=zoom;enter.h*=zoom;
          if(b.size)enter.size*=zoom;
        }
        paint(enter,pct,pct);
      }
      return;
    }
    const node={...(t<.5?a:b)};
    for(const k of ["x","y","w","h"])node[k]=mix(a[k],b[k],t);
    node.color=a.color.map((v,i)=>Math.round(mix(v,b.color[i],t)));
    if(a.size&&b.size) node.size=mix(a.size,b.size,t);
    paint(node);
  }
  let end=0;
  for(let i=0;i<scene.length;i++){
    const beat=scene[i];
    const prev=new Map((scene[i-1]?.nodes||beat.nodes).map(n=>[n.id,n]));
    const next=new Map(beat.nodes.map(n=>[n.id,n]));
    beat.pairs=[...new Set([...prev.keys(),...next.keys()])].map(id=>[prev.get(id),next.get(id)]);
    const layer=n=>["line","arrow"].includes(n.shape)?0:n.shape==="text"?2:1;
    beat.pairs.sort(([a,b],[c,d])=>layer(b||a)-layer(d||c));
    beat.start=end;
    beat.duration=i===0?Math.min(1800,beat.read*.53):Math.max(2000,beat.read*.7+beat.move*.38);
    beat.travel=Math.min(beat.duration*.88,beat.duration*.52+beat.move*.72);
    end+=beat.duration;
  }
  let elapsed=0,playing=!matchMedia("(prefers-reduced-motion: reduce)").matches,visible=false,raf=0,last=null;
  function draw(){
    const beat=scene.find(b=>elapsed<b.start+b.duration)||scene[scene.length-1];
    const t=clamp((elapsed-beat.start)/beat.travel);
    ctx.clearRect(0,0,1200,500);
    for(const [a,b] of beat.pairs) between(a,b,t);
    if(caption.textContent!==beat.caption) caption.textContent=beat.caption;
    seek.value=Math.round(1000*elapsed/end);
    seek.setAttribute("aria-valuetext",Math.round(elapsed/1000)+" из "+Math.round(end/1000)+" секунд");
  }
  function tick(now){
    if(last!==null) elapsed=Math.min(end,elapsed+now-last);
    last=now;
    draw();
    if(elapsed>=end){playing=false;sync()}
    else raf=requestAnimationFrame(tick);
  }
  function sync(){
    cancelAnimationFrame(raf);
    last=null;
    play.textContent=playing?"Пауза":elapsed===end?"Повторить":elapsed?"Продолжить":"Смотреть";
    if(playing&&visible&&!document.hidden) raf=requestAnimationFrame(tick);
  }
  play.onclick=()=>{if(elapsed===end) elapsed=0;playing=!playing;sync()};
  el("replay").onclick=()=>{elapsed=0;playing=true;sync()};
  seek.oninput=()=>{playing=false;elapsed=end*(Number(seek.value)/1000);draw();sync()};
  document.addEventListener("visibilitychange",sync);
  new IntersectionObserver(([entry])=>{visible=entry.intersectionRatio>=.35;sync()},{threshold:.35}).observe(canvas);
  draw();sync();
})();
