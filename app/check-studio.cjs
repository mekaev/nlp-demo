// Offline UI check. Uses a disposable server, local Chrome and isolated lesson fixtures.
const assert=require("node:assert/strict");
const { chromium }=require("playwright");
const { spawn, execFileSync }=require("node:child_process");
const { once }=require("node:events");
const { mkdtempSync, rmSync }=require("node:fs");
const { tmpdir }=require("node:os");
const { join }=require("node:path");
const { pathToFileURL }=require("node:url");

async function fit(p,width) {
  await p.setViewportSize({width,height:820});
  assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true,"Overflow at "+width);
}

async function choose(p,selector,value){
  await p.click(selector+"-button");
  const option=await p.locator(selector+' option[value="'+value+'"]').evaluate(o=>o.index);
  await p.click(selector+"-opt-"+option);
  assert.equal(await p.inputValue(selector),value);
}

async function noExports(p){
  assert.equal(await p.locator("[download],#files,#download,#save-image").count(),0);
  assert.doesNotMatch(await p.locator("body").innerText(),/Скачать|Выгрузить|GIF/);
}

async function checkActivities(p,dir){
  const file=join(dir,"activities.html");
  execFileSync("python3",["-B","-c",
    "import sys,pathlib; from test_activities import offline_example; pathlib.Path(sys.argv[1]).write_text(offline_example(),encoding='utf-8')",
    file],{cwd:__dirname});
  await p.context().setOffline(true);
  await p.setViewportSize({width:1366,height:900});
  await p.goto(pathToFileURL(file).href);
  assert.ok(await p.isHidden(".start-over"));
  assert.deepEqual(await p.locator(".track i").evaluateAll(items=>items.map(i=>i.style.width)),["50%","100%"]);
  await p.locator(".settings button").last().press("Enter");
  assert.equal(await p.locator(".trial:visible").count(),0);
  await p.locator(".guesses button").last().click();
  assert.match(await p.innerText(".verdict"),/не совпал/);
  assert.match(await p.locator(".measure b").first().innerText(),/25 % → 12,5 %/);
  assert.ok(await p.isVisible("#trial-2"));
  await p.locator(".settings button").nth(1).click();
  assert.ok(await p.isHidden("#trial-2"));
  await p.locator(".guesses button").first().click();
  assert.match(await p.innerText(".verdict"),/верный/);
  for(const [text,correct] of [["0,60",false],["1/0",false],["0.38",true],["3/8",true]]){
    await p.fill("#answer-1",text);
    await p.press("#answer-1","Enter");
    assert.equal(await p.getAttribute(".answer","data-answer"),String(correct));
    assert.equal(await p.isVisible(".answer .reply p"),text==="0,60");
  }
  await p.locator(".task summary").last().click();
  await p.click(".start-over");
  assert.ok(await p.isHidden(".start-over"));
  assert.equal(await p.inputValue("#answer-1"),"");
  assert.equal(await p.locator(".task details[open]").count(),0);
}

async function test(){
  const dir=mkdtempSync(join(tmpdir(),"nlp-ui-"));
  const env={...process.env,OPENAI_API_KEY:"",OPENROUTER_API_KEY:""};
  const server=spawn("python3",["-B","-m","studio","--port","0","--output",dir],{cwd:__dirname,env,stdio:["ignore","pipe","inherit"]});
  let browser;
  try {
    const [log]=await Promise.race([once(server.stdout,"data"),once(server,"exit").then(()=>{throw Error("Server failed")})]);
    const url=log.toString().match(/http:\/\/127\.0\.0\.1:\d+\//)[0];
    browser=await chromium.launch({channel:"chrome",headless:true});
    const p=await browser.newPage({reducedMotion:"reduce"});
    p.setDefaultTimeout(7500);
    const errors=[];
    let sent;
    await p.route("**/models", route=>route.fulfill({json:{models:[{id:"listed",efforts:["low","high"],default:"low"}]}}));
    await p.route("**/topics", route=>route.fulfill({json:{topics:[1,2,3,4,5].map(i=>({topic:"Урок "+i,notes:"Объяснить алгоритм"}))}}));
    await p.route("**/generate",route=>{
      const data=route.request().postDataJSON();
      if(data.settings.provider==="demo") return route.continue();
      sent=data.settings;
      return route.fulfill({status:422,json:{error:"Тест отправки"}});
    });
    p.on("pageerror",err=>errors.push(err.message));
    await p.goto(url);
    await p.waitForSelector("#levels label");
    for(const width of [1440,1024,820,768,390,320]){
      await fit(p,width);
      const bottom=await p.locator("#submit").evaluate(b=>b.getBoundingClientRect().bottom);
      assert.ok(bottom<=820,"Primary action below the first screen at "+width);
    }
    assert.ok(await p.isHidden("#provider-button") && await p.isHidden("#quiz"));
    assert.ok(await p.isVisible("#topic") && await p.isVisible("#model-brief"));
    assert.equal(await p.locator("#sample,#requests,#connection,#key-info,#image_kind,#cover").count(),0);
    assert.ok(await p.isVisible("#map-link"));
    assert.ok(await p.locator("#lesson-form").evaluate(form=>{
      const r=form.getBoundingClientRect();
      return Math.abs(r.left+r.right-document.documentElement.clientWidth)<2;
    }));
    for(const name of ["example","tfidf","sampling","cosine","word-weight","attention","add-k","lora"]){
      assert.ok((await p.request.get(url+name)).ok());
      const gif=await p.request.get(url+name+".gif");
      assert.equal(gif.status(),404);
    }
    assert.equal((await p.request.post(url+"generate",{headers:{Origin:"https://other.invalid"},data:{}})).status(),403);
    await p.locator("#generation summary").press("Enter");
    await choose(p,"#provider","openrouter");
    await p.locator("#materials>summary").press("Space");
    assert.ok(await p.isHidden("#image_provider-button"));
    assert.doesNotMatch(await p.innerText("#builder"),/запросов|Тип изображения|Иллюстрация/);
    await p.fill("#topic","Своя тема");
    await p.click("#brief summary");
    await p.fill("#notes","Уточнение");
    await p.check("#image");
    await choose(p,"#image_provider","openai");
    assert.equal(await p.textContent("#image_provider-button"),"GPT Image");
    assert.ok(await p.isVisible("#openai") && await p.isVisible("#openrouter"));
    assert.match(await p.locator("#counts").textContent(),/инфографика \(GPT Image\)/i);
    await p.fill("#openrouter","discard-this");
    await choose(p,"#provider","codex");
    assert.equal(await p.inputValue("#openrouter"),"");
    assert.ok(await p.isHidden("#openrouter") && await p.isVisible("#openai"));
    await choose(p,"#provider","demo");
    assert.ok(await p.isHidden("#image-option") && await p.isHidden("#credentials"));
    assert.ok(!await p.isChecked("#image"));
    await choose(p,"#provider","openai");
    assert.ok(await p.isChecked("#image"));
    assert.equal(await p.inputValue("#topic"),"Своя тема");
    assert.equal(await p.inputValue("#notes"),"Уточнение");
    assert.equal(await p.textContent("#image_provider-button"),"GPT Image");
    await choose(p,"#provider","demo");
    await p.click("#generation summary");
    await p.click("#materials>summary");
    await p.locator('#levels label').last().click();
    assert.match(await p.textContent("#counts"),/3.задания · 5.вопросов/);
    await p.evaluate(()=>{
      window.stages=[];
      new MutationObserver(records=>{
        for(const record of records) for(const n of record.addedNodes) window.stages.push(n.textContent);
      }).observe(document.querySelector("#message"),{childList:true});
    });
    const response=p.waitForResponse(r=>r.url()===url+"generate");
    await p.click("#submit");
    await p.waitForSelector("#ready");
    const stream=await response;
    assert.match(stream.headers()["content-type"],/application\/x-ndjson/);
    assert.deepEqual(await p.evaluate(()=>window.stages),["Отправляю запрос…","Собираю демоурок…",
      "Собираю анимацию…","Сохраняю урок в библиотеке…","Урок сохранён в библиотеке."]);
    assert.ok(await p.isHidden("#message a"));
    assert.ok(await p.isHidden("#problem"));
    assert.equal(await p.locator("#cover,#sample").count(),0);
    const folder=await p.locator("#open").getAttribute("href");
    assert.equal((await p.request.get(new URL(folder.replace("index.html","settings.json"),url).href)).status(),404);
    await noExports(p);
    await p.goto(pathToFileURL(join(dir,folder.replace("/lessons/",""))).href);
    assert.equal(await p.locator("section>aside").count(),10);
    assert.equal(await p.locator("#practice .task").count(),3);
    assert.equal(await p.locator("#quiz form").count(),5);
    assert.equal(await p.locator(".part>p").count(),40);
    assert.equal(await p.locator('.contents a[href^="#chapter-"]').count(),10);
    await noExports(p);
    assert.equal(await p.locator("#play").textContent(),"Смотреть");
    await p.locator("#film").scrollIntoViewIfNeeded();
    await p.locator("#play").press("Enter");
    await p.waitForFunction(()=>Number(document.querySelector("#seek").value)>15);
    await p.locator("#play").press("Space");
    const still=await p.inputValue("#seek");
    await p.waitForTimeout(140);
    assert.equal(await p.inputValue("#seek"),still);
    const pixels=()=>p.locator("canvas").evaluate(c=>c.toDataURL());
    const first=await pixels();
    await p.fill("#seek","950");
    assert.notEqual(await pixels(),first);
    await p.click("#replay");
    await p.click("#play");
    for(const width of [1440,820,768,390,320]) await fit(p,width);
    await p.locator(".modes button").nth(2).press("Enter");
    await p.locator("#panel2 summary").press("Enter");
    assert.ok(await p.isVisible("#panel2 strong") && await p.isHidden("#panel0"));
    await p.locator(".modes button").nth(1).press("Enter");
    assert.ok(await p.isHidden("#panel2") && await p.isHidden("#panel1 strong"));
    await p.locator(".task summary").first().press("Space");
    assert.ok(await p.locator(".task details p").first().isVisible());
    const q=p.locator("#quiz form").first();
    assert.ok(await p.isHidden("#retry"));
    await q.locator("input").first().check();
    await q.locator("button").click();
    assert.match(await q.locator(".reply").textContent(),/Верный ответ/);
    await q.locator("input").nth(1).check();
    await q.locator("button").click();
    assert.match(await p.locator("#score").innerText(),/Верно 1 из 5/);
    await p.click("#retry");
    assert.equal(await p.locator("#quiz input:checked").count(),0);
    assert.ok(await p.isHidden("#retry"));
    await p.goto(url);
    await p.waitForSelector("#levels label");
    await p.click("#generation summary");
    await choose(p,"#provider","demo");
    await p.click("#materials>summary");
    await p.locator("#levels label").first().click();
    for(const option of await p.locator('input[type="checkbox"]:visible').all()) await option.uncheck();
    await p.click("#submit");
    await p.waitForSelector("#ready");
    await noExports(p);
    await p.goto(new URL(await p.locator("#open").getAttribute("href"),url).href);
    assert.equal(await p.locator("section.part").count(),4);
    assert.equal(await p.locator("figure,aside,#interactive,#quiz,#summary,#practice").count(),0);
    await p.goto(url+"#library");
    await p.waitForSelector(".book");
    await noExports(p);
    await p.click('[data-scope="saved"]');
    assert.equal(await p.locator(".book").count(),2);
    assert.deepEqual(await p.locator(".book-model").allInnerTexts(),["Демо","Демо"]);
    assert.equal(await p.locator("a.book[href]").count(),2);
    assert.match(await p.locator(".book").first().innerText(),/Основы|Глубоко/);
    await p.fill("#find-lesson","demo");
    assert.equal(await p.locator(".book-model:visible").count(),2);
    await p.fill("#find-lesson","неизвестная тема");
    assert.equal(await p.locator(".book").count(),0);
    await p.click("#books button");
    assert.equal(await p.inputValue("#find-lesson"),"");
    assert.equal(await p.locator(".book").count(),2);
    await p.click('[data-scope="examples"]');
    for(const width of [320,390,820,1440]) await fit(p,width);
    // A real Ollama typo used to make KaTeX swallow the following sentence and equation.
    const raw=await (await p.request.get(url+"attention")).text();
    const fragment='<p id="malformed">Ранг \\(r = 4\\"], затем поправка \\(BA\\).</p>';
    await p.route("**/inline-test",r=>r.fulfill({contentType:"text/html; charset=utf-8",body:raw.replace("<main>","<main>"+fragment)}));
    await p.goto(url+"inline-test");
    assert.equal(await p.locator("#malformed .katex").count(),2);
    assert.equal(await p.locator("#malformed .math-error").count(),0);
    assert.match(await p.locator("#malformed").innerText(),/затем поправка/);
    await p.goto(url+"attention");
    await noExports(p);
    assert.ok(await p.isHidden(".running-title"));
    assert.equal(await p.locator('.contents a[href^="#chapter-"]').count(),10);
    assert.equal(await p.locator("#diagram svg path").count(),4);
    assert.ok(await p.isVisible("#formula .equation:nth-of-type(2)"));
    for (const id of ["formula","numbers","diagram","interactive","practice","quiz"]) {
      await p.click('.contents a[href="#'+id+'"]');
      await p.waitForSelector('a[aria-current="location"][href="#'+id+'"]');
      assert.ok(await p.isVisible(".running-title"));
      assert.ok(await p.locator("#"+id).evaluate(e=>e.getBoundingClientRect().top>=60));
    }
    await fit(p,390);
    await p.click(".contents summary");
    await p.click('.contents a[href="#formula"]');
    assert.ok(!await p.isVisible(".contents nav"));
    assert.ok(await p.locator("#formula").evaluate(e=>e.getBoundingClientRect().top<120));
    await p.click("#theme");
    await p.click("[data-type-settings] summary");
    await p.click('button[data-font="mono"]');
    await p.reload();
    assert.equal(await p.locator("html").getAttribute("data-theme"),"dark");
    assert.match(await p.locator(".part p").first().evaluate(e=>getComputedStyle(e).fontFamily),/mono/i);
    await p.click("[data-type-settings] summary");
    await p.click('button[data-font="serif"]');
    await p.click("#theme");
    await fit(p,1440);
    await p.click('a[href="#chapter-8"]');
    await p.waitForSelector('a[aria-current="location"][href="#chapter-8"]');
    // Sample one transition. A sequence of stills cannot supply intermediate positions.
    const distinct=await p.locator("#film").evaluate(canvas=>{
      const slider=document.querySelector("#seek"), frames=new Set();
      for(let pos=200;pos<300;pos+=10){
        slider.value=pos;
        slider.dispatchEvent(new Event("input"));
        frames.add(canvas.toDataURL());
      }
      return frames.size;
    });
    assert.ok(distinct>=7,"Expected continuous movement in the cache diagram");
    const before=await p.locator(".part p").first().evaluate(e=>getComputedStyle(e).fontFamily);
    await p.click("[data-type-settings] summary");
    await p.click('button[data-font="sans"]');
    await p.click('[aria-label="Увеличить шрифт"]');
    await p.reload();
    assert.notEqual(await p.locator(".part p").first().evaluate(e=>getComputedStyle(e).fontFamily),before);
    assert.equal(await p.locator("output").first().textContent(),"110 %");
    assert.ok(await p.locator(".katex").count()>6);
    assert.equal(await p.locator(".math-error").count(),0);
    await p.context().setOffline(true);
    for(const [delta,answer] of [["0","6,00"],["-100","4,00"],["100","8,00"]]){
      await p.locator('[data-delta="'+delta+'"]').press("Enter");
      assert.ok((await p.locator("#result").innerText()).endsWith(answer));
    }
    await p.locator("#delta").press("ArrowLeft");
    assert.equal(await p.locator("#delta").inputValue(),"99");
    for(const width of [1280,390,320]) await fit(p,width);
    await p.context().setOffline(false);
    await p.goto(url+"#builder");
    await p.waitForSelector("#levels label");
    await p.click("#generation summary");
    await choose(p,"#provider","openai");
    await p.fill("#openai","test-token");
    await p.click("#refresh-models");
    await p.waitForSelector("#refresh-models:enabled");
    assert.equal(await p.inputValue("#model"),"listed");
    await p.locator("#effort-button").press("Enter");
    await p.keyboard.press("End");
    await p.keyboard.press("Enter");
    assert.equal(await p.inputValue("#effort"),"high");
    await p.click("#refresh-models");
    await p.waitForSelector("#refresh-models:enabled");
    assert.equal(await p.inputValue("#effort"),"high");
    await p.click("#generation summary");
    assert.match(await p.innerText("#model-brief"),/listed · high/);
    await p.click('nav [href="#roadmap"]');
    await p.waitForSelector(".topic-row");
    await p.click("#pick-provider");
    assert.ok(await p.isVisible("#provider-button"));
    await p.click("#generation summary");
    await p.click('nav [href="#roadmap"]');
    await p.fill("#find-topic","Собственная редкая тема");
    await p.click("#units .link");
    assert.equal(await p.inputValue("#topic"),"Собственная редкая тема");
    assert.equal(sent,undefined);
    await p.click('nav [href="#roadmap"]');
    await p.fill("#find-topic","");
    assert.equal(await p.locator(".unit[open]").count(),1);
    await p.fill("#find-topic","BPE");
    assert.equal(await p.innerText(".track-title"),"Классический NLP");
    assert.equal(await p.locator('#tracks [aria-pressed=true]').count(),0);
    await p.fill("#find-topic","");
    assert.equal(await p.getAttribute('[data-track=advanced]',"aria-pressed"),"true");
    await p.click('[data-track="classic"]');
    await p.fill("#find-topic","BPE");
    assert.equal(await p.locator("#units .topic-row").count(),1);
    assert.ok(await p.isHidden("#direction"));
    await p.locator(".unit .more").first().click();
    assert.ok(await p.isVisible("#direction"));
    await p.fill("#direction","Токенизация");
    await p.click("#suggest-map");
    await p.waitForSelector("#ideas .topic-row");
    assert.equal(await p.locator("#ideas .topic-row").count(),5);
    assert.equal(await p.inputValue("#openai"),"");
    assert.equal(await p.locator("#ideas .link").count(),0);
    for(const width of [1440,820,390,320]) await fit(p,width);
    await p.locator("#ideas .topic-link").first().click();
    assert.equal(await p.inputValue("#topic"),"Урок 1");
    assert.equal(await p.inputValue("#notes"),"Объяснить алгоритм");
    assert.ok(await p.isVisible("#notes") && await p.isVisible("#openai"));
    assert.ok(await p.isHidden("#provider-button") && await p.isHidden("#practice"));
    assert.ok(await p.isVisible("#charge"));
    assert.match(await p.innerText("#charge"),/Платный API · OpenAI/);
    await p.fill("#openai","test-token");
    await p.click('nav [href="#roadmap"]');
    await p.waitForSelector("#map:not([hidden])");
    assert.equal(await p.locator("#ideas .link").first().innerText(),"Создать");
    await p.locator("#units .topic-row .link").first().click();
    await p.waitForSelector("#problem");
    assert.equal(await p.locator("#problem").textContent(),"Тест отправки");
    assert.equal(sent.topic,"Как BPE учится объединять токены");
    assert.equal(sent.effort,"high");
    assert.equal(sent.model,"listed");
    const simulate=async (...records)=>p.route("**/generate",route=>route.fulfill({
      contentType:"application/x-ndjson",body:records.map(x=>JSON.stringify(x)+"\n").join("")
    }),{times:1});
    await simulate({stage:"Проверяю урок"},{error:"Не удалось завершить проверку.",status:422});
    await p.fill("#openai","test-token");
    await p.click("#submit");
    await p.waitForFunction(()=>document.querySelector("#problem").textContent.includes("завершить проверку"));
    assert.ok(await p.isHidden("#ready") && await p.isEnabled("#submit"));
    await simulate({stage:"Пишу главу"});
    await p.fill("#openai","test-token");
    await p.click("#submit");
    await p.waitForFunction(()=>document.querySelector("#problem").textContent.includes("Проверь библиотеку"));
    assert.ok(await p.isHidden("#ready"));
    await simulate({stage:"Проверяю урок"},{url:"/lessons/example/",review:{passes:2,corrected:3},warnings:[],image:false});
    await p.fill("#openai","test-token");
    await p.click("#submit");
    await p.waitForSelector("#ready");
    assert.match(await p.getAttribute("#message a","href"),/\/lessons\/example\/index.html#review$/);
    assert.ok(await p.isHidden("#problem"));
    await checkActivities(p,dir);
    assert.deepEqual(errors,[]);
    console.log("OK · 2 demo builds · offline reader · motion · typography · controls, error and layout checks");
  } finally {
    if(browser) await browser.close();
    if(server.exitCode===null){server.kill("SIGINT");await once(server,"exit")}
    rmSync(dir,{recursive:true,force:true});
  }
}
test().catch(error=>{console.error(error);process.exitCode=1});
