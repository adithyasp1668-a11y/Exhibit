// Run against the production preview with playwright-core and local Chrome.
// Browser-only fixtures. No test requests reach the backend.
const { chromium } = require("playwright-core");
const assert = require("node:assert/strict");
const time = "2026-12-13T08:15:00Z";
const items = {
  "MET-1": { type:"metric", unit:"ms", baseline:"20ms", anomaly_peak:"950ms", threshold:100,
    series:[{time:"08:14",value:20},{time:"08:15",value:950,anomaly:true}] },
  "LOG-2": { type:"log", lines:["cart timeout","connection refused"].map(message => ({
    message, level:"ERROR", timestamp:time, count:3, pod:"cartservice-775b6c8964-9kttt" })) },
  "TRACE-3": { type:"trace", total_duration_ms:100, trace_id:"abc",
    spans:[{span_id:"abc",service:"cart",operation:"GET /cart",start_ms:25,duration_ms:50,status:"slow"}] },
  "EVT-4": { type:"event", events:[{time, type:"Warning",reason:"BackOff",object:"cart",message:"Restarting"}] },
  "CHG-5": { type:"change", revision:2,actor:"test",timestamp:time,diff:[{key:"timeout",before:"50ms",after:"10ms"}] },
};
const adapter = process.env.QA_ADAPTERS;
const records = adapter && JSON.parse(require("node:fs").readFileSync(adapter,"utf8"));
if (records) for (const id of Object.keys(items)) items[id] = records[id];
const ids = Object.keys(items);
const incident = { id:"test-case", status:"diagnosed", service:"cart", summary:"Cart latency", alert_name:"Slow cart",
  severity:"critical", firing_time:time, metric:"latency", threshold:"100ms", observed_value:"950ms",
  timeline:[{time,source:"gemini",text:"Latency increased",exhibits:["MET-1"]}],
  causes:[{rank:1,service:"cart",cause_type:"latency",confidence:0.7,summary:"Investigate cart",
    claims:[{text:"Latency reached 950ms",status:"supported",exhibits:ids}]}],
  tool_log:ids.map((id,i)=>({step:i+1,tool:"get_"+items[id].type,kind:"tool",status:"ok",duration_ms:100,
    args:records?.window ?? {start:"2026-12-13T08:14:00Z",end:time},summary:records?.summaries[id] ?? "cart latency 950ms",exhibits:[id]})),
  reviews:[],unknowns:[],action_log:[],similar_incidents:[] };

async function run(browser,width) {
  const page=await browser.newPage({viewport:{width,height:844}});
  page.setDefaultTimeout(4500);
  const errors=[];
  page.on("pageerror",e=>{errors.push(e.message); console.error(e.message)});
  let fail=true;
  const action = {id:"test-action", description:"Test proposal", command:"test-only", status:"dry_run_ready",dry_run_output:"Passed"};
  await page.route("**/api/**",route=>{
    const path=new URL(route.request().url()).pathname;
    const id=path.split("/").pop();
    let json=[];
    if (path.endsWith("/config")) json={models:[],reviewers_configured:false,data_source:"simulated"};
        if (id==="test-case") json={...incident,proposed_action:action,data_source:"simulated"};
    if (id==="dry-run") {
      action.status="pending";
      action.dry_run_output="Test server refused repeat dry run";
      return route.fulfill({status:400,json:{detail:action.dry_run_output}});
    }
    if (id==="incidents") json=[incident];
    if (items[id]) {
      if(id==="EVT-4" && fail){fail=false;return route.fulfill({status:404,json:{detail:"Missing test record"}})}
      json={id,title:id+" test record",service:"cart",...items[id]};
    }
    if(id==="ask") json=route.request().postDataJSON().question==="Unsupported?"
      ? {answer:"Unsubstantiated claim",cited_exhibits:["MET-99"]}
      : {answer:"Cart latency reached 950ms",cited_exhibits:["MET-1"]};
    return route.fulfill({json});
  });
  await page.goto("http://127.0.0.1:3000/incidents/test-case");
  const open=(root,id)=>root.getByRole("button",{name:new RegExp("Open .*"+id+"$")}).first().click();
  const view=page.locator(width>=1024?'aside[aria-label="Exhibit viewer"]':'dialog[open]');
  const show=async text=>view.getByText(text,{exact:false}).first().waitFor();
  const overflow=[];
  async function check(id){
    if(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1)) overflow.push(id+" page");
    if(await view.evaluate(el=>el.scrollWidth>el.clientWidth+1)) overflow.push(id+" viewer");
  }
  await open(page.locator("#findings"),"MET-1");
  await view.getByRole("slider").press("Home");
  await show(items["MET-1"].series[0].time+" UTC"); await check("metric");
  await open(view,"LOG-2");
  await show("Cause #1 · Claim 1");
  await show(records ? records.window.start.slice(11,19) : "08:14:00 → 08:15:00 UTC");
  if (records) await show(records.summaries["LOG-2"].slice(0,35));
  await view.getByText("How logs are grouped").click();
  await show("400 characters");
  await view.getByRole("searchbox").fill(adapter ? "50052" : "timeout");
  await show(adapter ? "50052" : "cart timeout");
  await show("1 of " + items["LOG-2"].lines.length + " saved patterns");
  assert.equal(await view.locator(".max-h-80").getByText(adapter ? "50051" : "connection refused").count(),0); await check("logs");
  if(process.env.QA_SHOTS && [1440,390].includes(width)){
    await page.waitForTimeout(400);
    await page.screenshot({path:process.env.QA_SHOTS+"/logs-"+width+".png"});
  }
  await open(view,"TRACE-3"); await show(adapter ? "Self " + items["TRACE-3"].spans[0].self_ms + " ms" : "Start +25 ms"); await check("trace");
  await open(view,"EVT-4"); await view.getByText("Retry EVT-4").click(); await show("BackOff"); await check("event");
  await open(view,"CHG-5"); await show("After · " + items["CHG-5"].diff[0].after); await check("change");
  if(width<1024) {await page.keyboard.press("Escape");await view.waitFor({state:"hidden"});}
  const input=page.getByLabel("Ask about case evidence");
  await input.fill("Unsupported?"); await input.press("Enter"); await page.getByText(/Answer withheld/).waitFor();
  assert.equal(await page.getByText("Unsubstantiated claim").count(),0);
  await input.fill("What changed?");await input.press("Enter");await page.getByText("Cart latency reached 950ms",{exact:true}).waitFor();
  await page.locator('section[aria-labelledby="copilot-heading"]').getByRole("button",{name:/MET-1/}).click();
  await show("Copilot question");await check("copilot");
  await open(view,"LOG-2");await show(adapter ? "50052" : "cart timeout");
  assert.equal(await view.getByText("Copilot question").count(),0);
  if(width<1024) await page.keyboard.press("Escape");
  const approve = page.getByRole("button",{name:"Approve",exact:true});
  assert.ok(await approve.isEnabled());
  await page.getByRole("button",{name:"Run dry run again"}).click();
  await page.getByText("Dry run failed",{exact:true}).waitFor();
  assert.ok(await approve.isDisabled());
  console.log(width,{overflow,errors});
  await page.close();
  return !overflow.length && !errors.length;
}
(async()=>{
 const browser=await chromium.launch({channel:"chrome",headless:true});
 try { for(const width of [1440,390,320,768]) if(!await run(browser,width)) process.exitCode=1; }
 finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
