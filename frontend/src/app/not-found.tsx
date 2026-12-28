import Link from "next/link";

export default function NotFound() {
  return (
    <main className="mx-auto grid min-h-svh max-w-xl content-center justify-items-start gap-4 p-6">
      <h1 className="text-4xl font-semibold tracking-tight">
        There is no page here
      </h1>
      <p className="text-muted-foreground">
        The address may be mistyped, or the page has moved.
      </p>
      <Link className="font-semibold underline underline-offset-4" href="/overview">
        Go to the overview
      </Link>
    </main>
  );
}
