// Read-only rehearsal against an existing diagnosed simulator case.
const { chromium } = require("playwright-core");
const assert = require("node:assert/strict");
const id = process.argv[2];
assert.match(id, /^INC-[A-Z0-9-]+$/);
const api = "http://127.0.0.1:8000/api";
async function run() {
  const incident = await (await fetch(api+"/incidents/"+id)).json();
  assert.equal(incident.data_source,"simulated");
  const ids = [...new Set(incident.tool_log.flatMap(step => step.exhibits))];
  assert.ok(ids.length);
  const browser = await chromium.launch({channel:"chrome",headless:true});
  try {
    for (const width of [1440,390]) {
      const page = await browser.newPage({viewport:{width,height:900}});
      const errors = [];
      page.setDefaultTimeout(6000);
      page.on("pageerror",e=>errors.push(e.message));
      await page.goto("http://127.0.0.1:3000/incidents/"+id);
      await page.getByText("Simulated telemetry",{exact:true}).first().waitFor();
      const first = page.locator("#findings button[aria-label^='Open Exhibit']").first();
      await first.click();
      const view = page.locator(width<1024?"dialog[open]":'aside[aria-label="Exhibit viewer"]');
      await view.getByText(/Step \d+ ·/).first().waitFor();
      for(const ex of ids) {
        const button=view.getByRole("button",{name:new RegExp("Open .*"+ex+"$")});
        await button.click();
        const item=await (await fetch(api+"/exhibits/"+ex)).json();
        await view.getByText(item.title,{exact:true}).first().waitFor();
        if(item.type==="metric") await view.getByRole("slider").waitFor();
        if(item.type==="trace") await view.getByText(/Start \+/).first().waitFor();
        if(item.type==="log") await view.getByRole("searchbox").waitFor();
        if(await view.evaluate(el=>el.scrollWidth>el.clientWidth+1)) errors.push("Overflow "+ex);
        if(process.env.QA_SHOTS && ex==="MET-1") {
          await page.waitForTimeout(350);
          await page.screenshot({path:process.env.QA_SHOTS+"/case-"+width+".png"});
        }
      }
      if(width<1024) await page.keyboard.press("Escape");
      await page.getByRole("button",{name:"Load audit"}).click();
      await page.getByText(/saved events/).waitFor();
      const download = page.waitForEvent("download");
      await page.getByRole("button",{name:"Case JSON"}).click();
      const file = await download;
      const exported = JSON.parse(require("node:fs").readFileSync(await file.path(),"utf8"));
      assert.equal(exported.id,id);
      assert.ok(exported.audit_available && exported.audit_summary.length);
      assert.ok(exported.exhibits.length >= ids.length && exported.exhibits.every(item=>!item.missing));
      assert.equal(exported.data_source,"simulated");
      await file.delete();
      await page.reload();
      await page.locator("#findings").waitFor();
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
      console.log(width, ids.length, "saved exhibits inspected",errors);
      assert.deepEqual(errors,[]);
      await page.close();
    }
  } finally { await browser.close(); }
}
run().catch(error=>{console.error(error);process.exitCode=1});
