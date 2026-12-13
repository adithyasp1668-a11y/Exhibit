// Isolated browser recovery test. Every API request is intercepted.
const {chromium}=require("playwright-core");
const assert=require("node:assert/strict");
async function verify(){
  const browser=await chromium.launch({channel:"chrome",headless:true});
  try {
    const page=await browser.newPage({viewport:{width:390,height:844}});
    page.setDefaultTimeout(7500);
    let reads=0, streams=0, starts=0;
    const base={id:"check",alert_name:"Latency",severity:"critical",service:"cartservice",summary:"Recovery test",
      metric:"latency",observed_value:"900ms",threshold:"100ms",firing_time:"2026-12-13T04:00:00Z",
      timeline:[],reviews:[],causes:[],action_log:[],unknowns:[],tool_log:[],data_source:"simulated"};
    await page.route("**/api/**",route=>{
      const path=new URL(route.request().url()).pathname;
      if(path.endsWith("/investigate")) starts++;
      if(path.endsWith("/stream")){
        streams++;
        if(streams===1) return route.abort();
        return route.fulfill({contentType:"text/event-stream",body:'data: {"type":"error","message":"Interrupted"}\n\n'});
      }
      if(path.endsWith("/check")){
        reads++;
        return route.fulfill({json:reads<3?{...base,status:"investigating"}:{...base,status:"failed",error:"Interrupted",
          tool_log:[{kind:"tool",tool:"get_logs",step:1,exhibits:["LOG-1"],status:"ok",summary:"Saved before interruption"}]}});
      }
      if(path.endsWith("/LOG-1")) return route.fulfill({json:{type:"log",id:"LOG-1",title:"Partial evidence",lines:[{message:"Saved timeout",count:1}]}});
      return route.fulfill({json:path.endsWith("config")?{models:[],data_source:"simulated"}:[]});
    });
    await page.goto("http://127.0.0.1:3000/incidents/check?autorun=1");
    await page.getByRole("button",{name:"Retry investigation"}).waitFor();
    await page.locator("#activity button[aria-label^='Open Exhibit']").first().click();
    await page.getByText("Saved timeout").waitFor();
    await page.keyboard.press("Escape");
    await page.reload();
    await page.getByRole("button",{name:"Retry investigation"}).waitFor();
    assert.equal(starts,0);
    assert.equal(streams,2);
    console.log({reads,streams,starts});
  } finally {await browser.close();}
}
verify().catch(e=>{console.error(e);process.exitCode=1});
