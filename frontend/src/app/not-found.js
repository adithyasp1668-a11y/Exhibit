import Link from "next/link";

export const metadata = { title: "Not found" };

export default function NotFound() {
  return (
    <div className="ex-panel rounded-xl p-8 max-w-lg mx-auto text-center space-y-3">
      <h1 className="text-lg font-semibold text-foreground">This page doesn&apos;t exist</h1>
      <p className="text-xs text-muted">The link may be wrong, or the case file was removed.</p>
      <Link href="/incidents" className="ex-btn ex-btn-primary px-4 py-2 rounded-md text-xs font-semibold">
        Go to the inbox
      </Link>
    </div>
  );
}
