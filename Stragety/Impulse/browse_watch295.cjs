// node Stragety/Impulse/browse_watch295.cjs [--jan4]. See V295.md and V298.md. Playwright, local file only.
const assert = require("node:assert/strict");
const {chromium} = require("playwright");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const fs = require("node:fs");
const jan4 = process.argv[2] === "--jan4";
assert.ok(jan4 || process.argv.length === 2);
const pageUrl = pathToFileURL(path.join(__dirname,jan4?"V298_watch.html":"V295_watch.html")).href;
const out = path.resolve(__dirname,"../../output/impulse",jan4?"v298":"v295");
fs.mkdirSync(out,{recursive:true});

async function main(){
  const browser=await chromium.launch({headless:true,executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH || undefined});
  try {
    const logs=[];
    const external=[];
    const errors=[];
    for(const width of [1250,820,385,320]){
      const page=await browser.newPage({viewport:{width,height:905}});
      page.setDefaultTimeout(4000);
      page.on("pageerror",err=>errors.push(err.message));
      page.on("request",r=>{if(r.url()!==pageUrl)external.push(r.url())});
      await page.goto(pageUrl);
      const body=selector=>page.locator(selector).innerText();
      const total=()=>page.locator("#rows .trow:visible").count();
      const fits=async()=>assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      await fits();
      assert.equal(await total(),19);
      assert.match(await body("#dip"),/600588/);
      assert.match(await body("#jump"),/600085/);
      assert.match(await body("#dip"),jan4?/4\.58.*5\.54/:/4\.50.*5\.44/);
      assert.match(await body("#fundResult"),jan4?/21 档/:/39 档/);
      assert.match(await page.title(),jan4?/2027-01-04/:/2026-12-31/);
      if(jan4){
        assert.deepEqual(await page.locator("#dip .five").first().locator("small").allTextContents(),
                         ["002456","600588","603501","600183","600392"]);
        assert.deepEqual(await page.locator("#jump .five").first().locator("small").allTextContents(),
                         ["600570","600489","002456","600690","600085"]);
      }
      if(width===1250)await page.screenshot({path:path.join(out,"base.png")});
      await page.click("#fundDemo");
      assert.match(await body("#notice"),/方向分歧/);
      assert.match(await body("#fundResult"),/急跌.*未触发/);
      await page.click("#stockDemo");
      assert.match(await body("#notice"),/资格改变 1 只/);
      assert.match(await body("#jump"),/名单不同/);
      assert.deepEqual(await page.locator("#jump .item.diff small").allTextContents(),["600085","000568"]);
      assert.equal(await page.locator("#dip .item.diff").count(),0);
      await fits();
      if(width===385)await page.screenshot({path:path.join(out,"narrow.png")});
      await page.selectOption("#filter","edit");
      assert.equal(await total(),1);
      await page.fill("#query","欧菲光");
      assert.equal(await total(),1);
      assert.ok(await page.locator("#A002456").isVisible());
      await page.click("#reset");
      await page.uncheck("#v002456");
      assert.equal(await page.locator(".item small").filter({hasText:"002456"}).count(),0);
      assert.match(await body("#dip"),jan4?/000938/:/002008/);
      assert.match(await body("#jump"),/002415/);
      await page.check("#v002456");
      await page.fill("#A002456",jan4?"4.58":"4.50");
      await page.fill("#B002456",jan4?"5.54":"5.44");
      assert.match(await body("#dip"),/端点相同，中间可变/);
      assert.match(await body("#jump"),/端点相同，中间可变/);
      await page.selectOption("#filter","all");
      assert.equal(await total(),105);
      await fits();
      for(const value of ["","0","4.501","5.70","NaN","1e1","<img>"]){
        await page.fill("#A002456",value);
        assert.match(await body("#notice"),/请复核 002456/);
        assert.equal(await page.locator(".item").count(),0);
      }
      await page.click("#reset");
      await page.fill("#fa","4.0710");
      assert.match(await body("#notice"),/请复核 510300/);
      assert.equal(await page.locator(".item").count(),0);
      await page.reload();
      assert.equal(await page.inputValue("#fa"),jan4?"4.067":"4.032");
      assert.equal(await total(),19);
      await fits();
      logs.push({width,checks:"ok"});
      await page.close();
    }
    assert.deepEqual(external,[]);
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({viewports:logs,external,errors}));
  } finally {
    await browser.close();
  }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
