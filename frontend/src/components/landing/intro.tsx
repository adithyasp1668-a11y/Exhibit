"use client";

import { InlineScript } from "./inline-script";
import { INTRO_KEY, markIntroSeen, useIntroSeen } from "./intro-state";
import { PixarPreloader } from "./pixar-preloader";

const HIDE_IF_SEEN = `try{if(sessionStorage.getItem("${INTRO_KEY}")==="1")document.getElementById("intro").hidden=true}catch(e){}`;

// Without JavaScript the intro can never finish, so leave it out.
const NO_SCRIPT = "#intro{display:none}html{overflow:auto!important}";

/** The brand intro. Plays once per browser session. */
export function Intro() {
  if (useIntroSeen()) return null;

  return (
    <>
      <div id="intro" suppressHydrationWarning>
        <PixarPreloader onDone={markIntroSeen} />
      </div>
      <InlineScript html={HIDE_IF_SEEN} />
      <noscript>
        <style>{NO_SCRIPT}</style>
      </noscript>
    </>
  );
}
