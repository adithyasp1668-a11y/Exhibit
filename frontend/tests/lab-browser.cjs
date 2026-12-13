// Isolated browser contract. The backend suite separately exercises the simulator.
const { chromium } = require("playwright-core");
const assert = require("node:assert/strict");

async function check() {
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    for (const width of [390, 1440]) {
      const page = await browser.newPage({ viewport: { width, height: 930 } });
      page.setDefaultTimeout(10000);
      let active = false;
      let done = false;
      const errors = [];
      page.on("pageerror", error => errors.push(error.message));
      await page.addInitScript(() => {
        sessionStorage.setItem("exhibit.reviewer", JSON.stringify({ name: "tester", token: "fixture" }));
      });
      await page.route("**/api/**", async route => {
        const path = new URL(route.request().url()).pathname;
        if (path === "/api/lab/start/blind") active = true;
        if (path === "/api/lab/INC-A/clear") active = false;
        const data = {
          "/api/config": { data_source:"simulated", reviewers_configured:true, models:[] },
          "/api/me": { reviewer: "tester" },
          "/api/incidents": active ? [{id:"INC-A",status:done?"diagnosed":"new",service:"checkout",alert_name:"HighLatency",severity:"critical",firing_time:new Date().toISOString()}] : [],
          "/api/health/checkout": {source:"Simulator",time:new Date().toISOString(),metrics:{cpu:{status:"ok",value:0.35,unit:" cores"}}},
          "/api/lab": { active, incident:active?"INC-A":null, options:{S01:"Catalog delay"}, can_reveal:done, status:done?"diagnosed":"new" },
          "/api/lab/start/blind": {incident:"INC-A"},
          "/api/lab/INC-A/result": {name:"Catalog delay",service:"catalog",cause_type:"latency",rank:1},
          "/api/lab/INC-A/clear": {cleared:true}
        };
        await route.fulfill({json:data[path] ?? {}, headers:{"access-control-allow-origin":"*"}});
      });
      await page.goto((process.env.QA_BASE || "http://127.0.0.1:3000") + "/incidents");
      const button = name => page.getByRole("button",{name});
      await button(/Fault Lab/).click();
      await button(/Approve simulation/).click();
      await page.getByText("0.35 cores").waitFor();
      assert(await button("Reveal cause").isDisabled());
      assert.equal(await page.getByRole("link",{name:/Open INC-A/}).getAttribute("href"),"/incidents/INC-A");
      done = true;
      await button("Refresh lab").click();
      await button("Reveal cause").click();
      await page.getByText(/Matched rank 1/).waitFor();
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      await button(/Clear exercise/).click();
      await button(/Approve simulation/).waitFor();
      assert.deepEqual(errors, []);
      console.log("Fault Lab and health passed", width);
      await page.close();
    }
  } finally { await browser.close(); }
}
check().catch(error=>{console.error(error);process.exitCode=1;});
