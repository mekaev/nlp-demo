// Optional export of the live chart. Run from this directory with Playwright, Chrome and sharp.
const { chromium } = require("playwright");
const { pathToFileURL } = require("node:url");
const sharp = require("sharp");

(async () => {
  const browser = await chromium.launch({channel: "chrome", headless: true});
  const images = [], delay = [];
  try {
    const page = await browser.newPage({offline: true, viewport: {width: 1250, height: 940}, reducedMotion: "reduce"});
    await page.goto(pathToFileURL(__dirname + "/dist/index.html").href);
    const area = page.locator("#lab");
    await area.evaluate(el => el.scrollIntoView());
    const bounds = await area.boundingBox();
    // Traverse all slider positions in both directions. Pause on the three worked examples.
    for (let frame = 0; frame < 60; frame++) {
      const t = 40 - Math.abs(30-frame);
      await page.locator("#temp").fill(String(t/20));
      await page.locator("#temp").blur();
      const size = await area.boundingBox();
      if (Math.abs(size.height-bounds.height) > 1) throw Error("The chart height changed");
      images.push(await area.screenshot());
      delay.push([10,20,40].includes(t) ? 1750 : 60);
    }
  } finally {await browser.close()}
  const dest = __dirname + "/dist/temperature.gif";
  await sharp(images, {join: {animated: true}}).gif({loop: 0, delay, dither: 0, effort: 5}).toFile(dest);
  const meta = await sharp(dest, {animated: true}).metadata();
  console.log({width:meta.width, height:meta.pageHeight, frames:meta.pages, ms:meta.delay.reduce((a,b)=>a+b,0)});
})().catch(err=>{console.error(err);process.exitCode=1});
