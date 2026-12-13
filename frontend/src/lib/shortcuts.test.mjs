import { test } from "node:test";
import assert from "node:assert/strict";
import { shortcut, commands } from "./shortcuts.mjs";

const active = { enabled: true, inbox: true, modal: false };

test("workspace commands and inbox-only shortcuts respect route scope", () => {
  for (const [key, , action, local] of commands) {
    const event = { key: key.toLowerCase(), shiftKey: key === "?" };
    assert.equal(shortcut(event, active), action);
    assert.equal(shortcut(event, { ...active, inbox: false }), local ? undefined : action);
  }
});

test("typing, modal dialogs, modifier chords and disabled settings suppress commands", () => {
  for (const flag of ["metaKey", "shiftKey", "ctrlKey", "altKey", "defaultPrevented", "repeat", "isComposing"]) {
    assert.equal(shortcut({ key: "n", [flag]: true }, active), undefined);
  }
  for (const target of [{ isContentEditable: true }, { closest: () => true }]) {
    assert.equal(shortcut({ key: "i", target }, active), undefined);
  }
  assert.equal(shortcut({ key: "n" }, { ...active, modal: true }), undefined);
  assert.equal(shortcut({ key: "n" }, { ...active, enabled: false }), undefined);
  assert.equal(shortcut({ key: "Enter" }, active), undefined);
});
