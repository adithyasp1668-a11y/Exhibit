/** User-selected Git context stays local. It cannot establish what was deployed. */
export const MAX_PATCH_BYTES = 256 * 1024;

export function commitLink(repository: string, revision: string) {
  const parts = repository.trim().split("/");
  const sha = revision.trim();
  if (parts.length !== 2 || parts.some((part) =>
    !/^[A-Za-z0-9_.-]+$/.test(part) || part === "." || part === ".."
  )) return null;
  if (!/^(?:[a-f0-9]{40}|[a-f0-9]{64})$/i.test(sha)) return null;
  return `https://github.com/${parts.join("/")}/commit/${sha.toLowerCase()}`;
}

/** A Git diff is displayed verbatim. File names and commands are never interpreted. */
export function inspectPatch(text: string) {
  if (!text.trim()) throw new Error("The patch is empty.");
  if (new TextEncoder().encode(text).byteLength > MAX_PATCH_BYTES)
    throw new Error("Select a patch of 256 KB or less.");
  if (/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f\u202a-\u202e\u2066-\u2069]/.test(text))
    throw new Error("The patch contains binary data or hidden control characters.");

  const lines = text.split(/\r?\n/);
  const files = lines.filter((line) => line.startsWith("diff --git "));
  if (!files.length || !lines.some((line) => line.startsWith("@@ ")))
    throw new Error("Select a text patch from git diff with at least one changed section.");
  if (lines.some((line) => line.startsWith("GIT binary patch") || line.startsWith("Binary files ")))
    throw new Error("Binary changes cannot be reviewed here.");
  return { lines, files: files.length };
}
