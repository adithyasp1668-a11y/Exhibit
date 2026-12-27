"use client";

import { useState } from "react";
import { ArrowDown, Check, X } from "lucide-react";
import { RIGHT_NAME, WRONG_NAME } from "./typo";

export function PortReplay() {
  const [broken, setBroken] = useState(true);
  return (
    <section
      className="port-replay"
      aria-labelledby="port-heading"
      data-broken={broken}
    >
      <div>
        <p className="story-label">Interactive example</p>
        <h2 id="port-heading">
          One typo.
          <br />
          Every checkout.
        </h2>
        <p>
          An update misspelled the name of the payment service. Switch between
          the two names and watch where the request goes.
        </p>
        <div
          className="port-choice"
          role="group"
          aria-label="Payment destination"
        >
          <button aria-pressed={!broken} onClick={() => setBroken(false)}>
            {RIGHT_NAME}
          </button>
          <button aria-pressed={broken} onClick={() => setBroken(true)}>
            {WRONG_NAME}
          </button>
        </div>
      </div>
      <div className="port-visual">
        <div className="port-source">
          checkoutservice <ArrowDown size={17} />
        </div>
        <svg viewBox="0 0 400 160" aria-hidden="true">
          {[
            "M200 0 V32 C200 93 100 62 100 130 V160",
            "M200 0 V32 C200 93 300 62 300 130 V160",
          ].map((path, index) => (
            <g key={path}>
              <path d={path} stroke="#514f48" strokeWidth="2" fill="none" />
              {Number(broken) === index && (
                <path
                  d={path}
                  className="port-current"
                  strokeWidth="4"
                  fill="none"
                  pathLength="100"
                />
              )}
              {Number(broken) === index && (
                <circle r="9" className="port-packet">
                  <animateMotion
                    dur="1.5s"
                    repeatCount="indefinite"
                    path={path}
                    calcMode="linear"
                    keyPoints={broken ? "0;1;0.8;0.88" : "0;1;1;1"}
                    keyTimes={broken ? "0;0.6;0.8;1" : "0;0.8;0.9;1"}
                  />
                  <animate
                    attributeName="opacity"
                    dur="1.5s"
                    repeatCount="indefinite"
                    values="0;1;1;0;0"
                    keyTimes={broken ? "0;0.08;0.78;0.98;1" : "0;0.08;0.76;0.82;1"}
                  />
                </circle>
              )}
            </g>
          ))}
        </svg>
        <div className="port-targets">
          <div data-selected={!broken}>
            <strong>{RIGHT_NAME}</strong>
            <span>
              <Check size={15} /> Running
            </span>
          </div>
          <div data-selected={broken}>
            <strong>{WRONG_NAME}</strong>
            <span>
              <X size={15} /> No such service
            </span>
          </div>
        </div>
        <p role="status" key={String(broken)}>
          {broken
            ? "No service has that name. The request never reaches payments."
            : "Connection established. Payments receives the request."}
        </p>
      </div>
    </section>
  );
}
