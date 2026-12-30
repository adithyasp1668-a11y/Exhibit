import assert from "node:assert/strict";
import test from "node:test";
import { commitLink, gitDraftKey, inspectPatch, mappedRepository, MAX_PATCH_BYTES } from "../src/lib/live/git-review.ts";

const sha = "a".repeat(40);
test("open only immutable commits on GitHub, never a branch or an arbitrary URL", () => {
  assert.equal(commitLink("team/catalogue", sha), "https://github.com/team/catalogue/commit/" + sha);
  for (const repo of ["https://evil.invalid", "team/../repo", "team/repo?x=1", "team/%2e%2e", "team\\repo"])
    assert.equal(commitLink(repo, sha), null);
  for (const ref of ["main", "HEAD", "abc123", sha + "#fragment"])
    assert.equal(commitLink("team/catalogue", ref), null);
});

const patch = "diff --git a/config b/config\n--- a/config\n+++ b/config\n@@ -1 +1 @@\n-old\n+new\n";
test("local review preserves the patch including whitespace and markup as text", () => {
  const input = patch.replace("+new", "+<b>new</b>  ");
  const preview = inspectPatch(input);
  assert.equal(preview.files, 1);
  assert.equal(preview.lines.join("\n"), input);
  assert.equal(inspectPatch(patch + patch).files, 2);
});

test("empty, malformed, binary, oversized and hidden-control patches are rejected", () => {
  for (const input of ["", "hello", patch + "GIT binary patch", patch + "\u0000",
    patch + "\u202e", patch + "a".repeat(MAX_PATCH_BYTES)])
    assert.throws(() => inspectPatch(input));
});

test("System Maps supplies a repository only for an unambiguous exact service association", () => {
  const configured = { "customworks-checkout": "arnavpaniya/CustomWorks" };
  const entry = { id: "customworks-checkout", repository: configured["customworks-checkout"] };
  assert.equal(mappedRepository(entry.id, configured), entry.repository);
  assert.equal(mappedRepository(entry.id, {}, [entry]), entry.repository);
  assert.equal(mappedRepository(entry.id, configured, [entry]), entry.repository);
  assert.equal(mappedRepository("checkout", configured, [entry]), "");
  assert.equal(mappedRepository(entry.id, configured, [{ ...entry, repository: "other/shop" }]), "");
});

test("incident draft keys isolate reviewers and incidents even with delimiters in IDs", () => {
  assert.notEqual(gitDraftKey("person", "a"), gitDraftKey("person", "b"));
  assert.notEqual(gitDraftKey("person", "a"), gitDraftKey("peer", "a"));
  assert.notEqual(gitDraftKey("person:a", "b"), gitDraftKey("person", "a:b"));
});
