import Image from "next/image";
import Link from "next/link";
import { ArrowRight, ArrowUpRight } from "lucide-react";
import { Signature } from "@/components/landing/signature";
import "./landing.css";
export default function HomePage() {
  return (
    <main className="landing">
      <header>
        <Image
          src="/brand/eye.png"
          alt="Exibit"
          width={42}
          height={26}
          priority
        />
        <Link href="/overview" prefetch={false}>
          Dashboard <ArrowUpRight size={16} />
        </Link>
      </header>
      <div className="landing-body">
        <Signature />
        <section>
          <h1>
            Complex infrastructure.
            <br />
            Clear intelligence.
          </h1>
          <div>
            <p>
              Investigate failures, trace the evidence, and review recovery
              actions in one workspace.
            </p>
            <Link className="landing-cta" href="/overview" prefetch={false}>
              Open dashboard <ArrowRight size={17} />
            </Link>
          </div>
        </section>
      </div>
    </main>
  );
}
