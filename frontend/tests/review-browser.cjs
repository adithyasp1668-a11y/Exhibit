const {chromium}=require("playwright-core");
const assert=require("node:assert/strict");
const [api,...cases]=process.argv.slice(2);
async function run(){
  assert.match(api,/^http:\/\/127\.0\.0\.1:\d+$/);
  const browser=await chromium.launch({channel:"chrome",headless:true});
  try {
    for(const [i,id] of cases.entries()){
      const page=await browser.newPage({viewport:{width:i===1?390:1440,height:900}});
      page.setDefaultTimeout(5500);
      await page.route("**/api/**",async route=>{
        const original=new URL(route.request().url());
        const response=await route.fetch({url:api+original.pathname,headers:{"content-type":"application/json",authorization:"Bearer "+process.env.QA_TOKEN}});
        if(response.status()>=400) console.log(original.pathname,response.status(),(await response.text()).slice(0,130));
        await route.fulfill({response,headers:{...response.headers(),"access-control-allow-origin":"http://127.0.0.1:3000"}});
      });
      page.on("pageerror",e=>console.log(e.message));
      await page.goto("http://127.0.0.1:3000/incidents/"+id);
      const button=name=>page.getByRole("button",{name,exact:true});
      await page.getByRole("radio",{name:["Reject","Correct","Accept"][i]}).click();
      if(i===1){
        await page.locator("#corr-service").selectOption("paymentservice");
        await page.locator("#corr-summary").fill("Test correction");
      }
      const save=button(["Reject diagnosis","Save correction","Accept diagnosis"][i]);
      await save.click();
      await page.getByText(/Add a reason/).waitFor();
      await page.locator("#review-reason").fill("Reviewed test evidence");
      await save.click();
      await page.locator('section[aria-labelledby="review-heading"]').getByText("Reviewed test evidence",{exact:true}).waitFor();
      assert.ok(await button("Approve").isDisabled());
      if(i<2){
        assert.ok(await button("Run dry run").isDisabled());
        await button("Block").click();
        await page.locator("#block-reason").fill("Overruled in test");
        await button("Block action").click();
        await page.locator('section[aria-labelledby="action-heading"]').getByText(/Blocked by tester/).waitFor();
      } else {
        await button("Run dry run").click();
        await button("Approve").click();
        await button("Cancel").click();
        await button("Approve").click();
        await button("Approve and run").click();
        await page.getByText(/Recovery unverified/).waitFor();
        await button("Check recovery").click();
        await page.getByText(/Wait 12 seconds/).waitFor();
        for (let attempt=0;attempt<12;attempt++) {
          await page.waitForTimeout(attempt===0 ? 12000 : 3500);
          const response=page.waitForResponse(r=>r.url().endsWith("/recovery") && r.request().method()==="POST");
          await button("Check recovery").click();
          assert.equal((await response).status(),200);
          await button("Check recovery").waitFor();
          await page.getByText(/Three readings below threshold|Threshold still reached/).waitFor();
          if(await page.getByText("Three readings below threshold").count()) break;
        }
        await page.reload();
        await page.getByText("Three readings below threshold").waitFor();
      }
      console.log("review",i,"passed");
      await page.unrouteAll({behavior:"wait"});
      await page.close();
    }
  }finally{await browser.close();}
}
run().catch(e=>{console.error(e.message);process.exitCode=1});
