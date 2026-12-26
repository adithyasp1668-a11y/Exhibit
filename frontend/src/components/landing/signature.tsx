"use client";

import Image from "next/image";
import { useState } from "react";
import { RotateCcw } from "lucide-react";
import { PixarPreloader } from "./pixar-preloader";

export function Signature() {
  const [playKey, setPlayKey] = useState(0);
  const [showReplay, setShowReplay] = useState(false);

  return (
    <>
      <PixarPreloader
        key={playKey}
        playKey={playKey}
        onDone={() => setShowReplay(true)}
      />

      <div className="signature" role="group" aria-label="Exibit brand signature">
        <Image
          src="/brand/lockup.png"
          alt="Exibit"
          width={1465}
          height={320}
          className="rest-logo"
          priority
        />
        {showReplay && (
          <button
            type="button"
            className="replay-signature"
            onClick={() => {
              setShowReplay(false);
              setPlayKey((k) => k + 1);
            }}
          >
            <RotateCcw size={13} /> Replay intro
          </button>
        )}
      </div>
    </>
  );
}
