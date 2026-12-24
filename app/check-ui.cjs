// Optional local browser check. Requires Playwright, Chrome and Python 3.
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const { pathToFileURL } = require("node:url");
const { chromium } = require("playwright");
const file = pathToFileURL(__dirname + "/dist/index.html").href;

async function verifyMath(page) {
  const cases = [];
  for (let t=10; t<=40; t++)
    for (let i=10; i<=100; i++)
      for (const u of [0, .4, .615, .63, .65, .85, .95, .999]) cases.push({T:t/20,p:i/100,u});
  const reference = JSON.parse(execFileSync("python3", ["-B", "-c",
    'import json,sys; from generate import simulate; print(json.dumps([simulate(c) for c in json.load(sys.stdin)]))'],
    {cwd:__dirname, input:JSON.stringify(cases), maxBuffer:16*1024*1024, encoding:"utf8"}));
  const results = await page.evaluate(cases=>cases.map(c=>{
    const d = distribution(c);
    return {count:d.count,token:TOPIC.tokens[d.index],after:d.after, before:d.before};
  }),cases);
  results.forEach((value,i)=>{
    const ref=reference[i], name=JSON.stringify(cases[i]);
    assert.equal(value.count,ref.count,name);
    assert.equal(value.token,ref.token,name);
    for (const key of ["before","after"]) {
      assert.ok(Math.abs(value[key].reduce((a,b)=>a+b,0)-1)<1e-12,name);
      value[key].forEach((x,j)=>assert.ok(Math.abs(100*x-(ref[key+"_pct"][j]||0))<=.000051,name));
    }
  });
  console.log(cases.length,"browser calculations match Python");
}

async function verifyPage(browser, width) {
  const page=await browser.newPage({viewport:{width,height:900},offline:true,
    reducedMotion:width===1280?"no-preference":"reduce"});
  const errors=[];
  page.on("pageerror",error=>errors.push(String(error)));
  page.on("request",r=>{if(!r.url().startsWith("file:")) errors.push(r.url())});
  await page.goto(file);
  const el=id=>page.locator("#"+id);
  const chosen=()=>el("chosen").textContent();
  const noOverflow=async()=>assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
  await noOverflow();
  assert.equal(await chosen(),"ковре");
  if (width===1280) {
    await verifyMath(page);
    await el("play").click();
    assert.equal(await chosen(),"диване");
    await page.waitForSelector("#ribbons circle",{timeout:1500});
    await page.waitForFunction(()=>document.querySelector("#chosen").textContent==="ковре");
    await page.waitForFunction(()=>document.querySelector("#chosen").textContent==="кресле");
    await el("play").click();
    await el("play").click();
    assert.equal(await el("play").textContent(),"Три температуры");
  }
  await el("reset").click();
  await el("temp").focus();
  await page.keyboard.press("Home");
  assert.equal(await chosen(),"диване");
  await page.keyboard.press("End");
  assert.equal(await chosen(),"кресле");
  await el("reset").click();
  await el("cut").fill("0.65");
  assert.equal(await page.locator(".word.dropped").count(),3);
  assert.equal(await chosen(),"ковре");
  await el("draw").fill("0.615");
  assert.equal(await chosen(),"диване");
  await el("draw").press("ArrowRight");
  assert.equal(await chosen(),"ковре");
  await el("cut").fill("1");
  await el("draw").press("End");
  assert.equal(await chosen(),"клавиатуре");
  await noOverflow();
  await el("random").click();
  assert.equal(await el("cut").inputValue(),"1");
  await el("reset").click();
  assert.equal(await chosen(),"ковре");
  await page.locator('[data-value="0.5"]').click();
  assert.equal(await page.locator("#bars b").first().textContent(),"58,2%");
  assert.match(await el("contrast").textContent(),/16 раз вероятнее/);
  await page.locator('[data-value="2"]').click();
  assert.equal(await page.locator("#bars b").first().textContent(),"29,8%");
  await page.locator(".math summary").focus();
  await page.keyboard.press("Enter");
  assert.ok(await page.locator(".formula").isVisible());
  await page.locator("nav a[href='#practice']").click();
  await page.locator("#case-1 summary").click();
  await page.locator("#case-1 input").first().check();
  await page.locator("#case-1 button").click();
  assert.match(await page.locator("#case-1 .feedback").textContent(),/Верный ответ/);
  const keys=[2,3,1,2,1,3];
  for (const [i,answer] of keys.entries()) {
    const form=page.locator("form").nth(i);
    await form.locator("input").nth(answer-1).check();
    await form.locator("button").click();
    assert.match(await form.locator(".feedback").textContent(),/^Верно/);
    if (i<3) {
      await form.locator("a").click();
      assert.equal(await chosen(),["диване","ковре","кресле"][i]);
      await el("return").click();
      assert.ok(page.url().endsWith("#case-"+(i+1)));
    }
  }
  assert.match(await el("score").textContent(),/верно 6/);
  await noOverflow();
  await el("again").click();
  assert.equal(await page.locator(":checked").count(),0);
  assert.ok(await page.evaluate(()=>Array.from(document.links).filter(l=>l.getAttribute("href").startsWith("#"))
    .every(l=>document.getElementById(l.hash.slice(1)))));
  assert.deepEqual(errors,[]);
  console.log(width,"px, offline session OK");
  await page.close();
}

(async()=>{
  const browser=await chromium.launch({channel:"chrome",headless:true});
  try {
    for (const width of [1280,900,390,320]) await verifyPage(browser,width);
    const page=await browser.newPage({javaScriptEnabled:false,offline:true});
    await page.goto(file);
    assert.equal(await page.getByText("Решение",{exact:true}).count(),6);
    await page.close();
    console.log("Offline text and solutions available with JS disabled");
  } finally {await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
