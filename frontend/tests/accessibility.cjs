const {chromium}=require("playwright-core");
const id=process.argv[2];
if(!/^INC-[A-Z0-9-]+$/.test(id)) throw new Error("Provide an incident ID");
async function verify(){
  const browser=await chromium.launch({channel:"chrome",headless:true});
  try{
    for(const width of [1440,390,768]){
      const page=await browser.newPage({viewport:{width,height:900},reducedMotion:"reduce"});
      page.on("pageerror",e=>{console.error(e.message);process.exitCode=1});
      for(const path of ["incidents","incidents/"+id,"evaluation"]){
        await page.goto("http://127.0.0.1:3000/"+path,{waitUntil:"networkidle"});
        await page.addScriptTag({path:require.resolve("axe-core/axe.min.js")});
        const result=await page.evaluate(async()=>{
          const scan=await window.axe.run({runOnly:{type:"tag",values:["wcag2a","wcag2aa","wcag21a","wcag21aa"]}});
          return {overflow:document.documentElement.scrollWidth>innerWidth+1,
            violations:scan.violations.map(v=>[v.id,v.nodes.length,v.nodes[0].target.join(" ").slice(-75)])};
        });
        console.log(width,path,JSON.stringify(result));
        if(result.overflow || result.violations.length) process.exitCode=1;
      }
      await page.close();
    }
  }finally{await browser.close();}
}
verify().catch(e=>{console.error(e.message);process.exitCode=1});
