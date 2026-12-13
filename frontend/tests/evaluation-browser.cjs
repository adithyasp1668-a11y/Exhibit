const { chromium } = require("playwright-core");
const assert = require("node:assert/strict");

async function verify() {
  const browser = await chromium.launch({channel:"chrome", headless:true});
  try {
    for(const width of [390,1440]) {
      const page=await browser.newPage({viewport:{width,height:880}});
      page.setDefaultTimeout(5000);
      let runs=0;
      const summary={runs:2,failed_runs:0,top1_accuracy:.5,top3_accuracy:1,median_time_s:10,
        tokens_per_incident:2000,cost_per_incident_usd:.001,evidence_backed_claims_pct:80,hypothesis_rate_pct:20};
      await page.route("**/api/eval/latest",route=>route.fulfill({json:{scenarios_count:0,scenarios:[]}}));
      await page.goto("http://127.0.0.1:3000/evaluation");
      await page.getByText("Inspect all scenarios").click();
      const archive = page.getByRole("region",{name:"Which service failed, and why?"});
      assert.equal(await archive.locator("li").count(),12);
      assert.equal(await archive.getByText(/Rule · No answer/).count(),3);
      assert.equal(await archive.getByText(/Rule · Hit/).count(),8);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
      await page.unroute("**/api/eval/latest");
      await page.route("**/api/eval/latest",route=>route.fulfill({json:{
        run_id:"test",model:"fixture",scenarios_count:2,runs_per_scenario:1,
        summary:{exhibit:summary,baseline:{...summary,runs}},
        scenarios:[true,false].map((hit,i)=>({id:"S"+i,name:"Case "+i,fault_type:"latency",target_service:"cart",
          exhibit_top1:hit,exhibit_top3:true,baseline_top1:hit,baseline_top3:true,time_s:1,tokens:3,evidence_pct:80})),
      }}));
      await page.goto("http://127.0.0.1:3000/evaluation");
      await page.getByText("Comparison incomplete").waitFor();
      runs=2;
      await page.getByText("Refresh results").click();
      await page.getByText("Download CSV").waitFor();
      assert.equal(await page.getByText(/Baseline · Not measured/).count(),2);
      await page.getByRole("checkbox").check();
      assert.equal(await page.locator("tbody tr").count(),1);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
      await page.close();
      console.log(width,"incomplete and paired views, unmeasured citations, misses filter passed");
    }
  } finally { await browser.close(); }
}
verify().catch(e=>{console.error(e);process.exitCode=1});
