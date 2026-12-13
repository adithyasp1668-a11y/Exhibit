export const commands = [
  ["?", "Keyboard shortcuts", "help"],
  ["I", "Open incident inbox", "inbox"],
  ["E", "Open evaluation", "evaluation"],
  ["N", "Open new alert form", "new"],
  ["/", "Focus search", "search", true],
  ["H", "Switch between inbox and history", "history", true],
  ["J", "Focus next case", "next", true],
  ["K", "Focus previous case", "previous", true],
];

export function shortcut(event, { enabled, modal, inbox }) {
  if (!enabled || modal || event.defaultPrevented || event.isComposing || event.repeat ||
      event.ctrlKey || event.altKey || event.metaKey || (event.shiftKey && event.key !== "?")) return;
  if (event.target?.isContentEditable ||
      event.target?.closest?.('input, textarea, select, [role="textbox"], [role="combobox"], [role="dialog"]')) return;
  return commands.find(([key, , , local]) => (!local || inbox) && key === event.key.toUpperCase())?.[2];
}
