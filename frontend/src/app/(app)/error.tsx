"use client";
import { useEffect } from "react";
import Link from "next/link";
import { Heading } from "@/components/workspace/common";

/** Shown inside the workspace, so the menu still works when one page breaks. */
export default function WorkspaceError({
  error,
  retry,
}: {
  error: unknown;
  retry: () => void;
}) {
  useEffect(() => console.error(error), [error]);
  return (
    <div className="stack" role="alert">
      <Heading
        title="This page stopped working"
        description="Something on it couldn’t be shown. Nothing was changed or sent. Try again, or go to another page."
      />
      <div className="button-row">
        <button className="solid-link" onClick={retry}>
          Try again
        </button>
        <Link className="control" href="/overview">
          Go to the overview
        </Link>
      </div>
    </div>
  );
}
