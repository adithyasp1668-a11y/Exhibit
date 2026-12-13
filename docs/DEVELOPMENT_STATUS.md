# Development status

2026-12-13 · Phase 0.1 complete. Next is 0.2, isolated Windows setup. No runtime checks performed yet in this phase.

Node 24.14 and npm found. Python, py, Docker, kubectl and kind were absent from the sandbox PATH. Verify host availability. The tracked backend/.venv references macOS. Preserve it and use a separate Windows environment.

## Local checkpoints

| Tag | Contents |
|---|---|
| exhibit-v0.0.0-baseline | Original main at 816733a |
| exhibit-v0.0.1-planning | Phase 0.1 tracking documents |

Develop on codex/exhibit-development. Before each step verify the previous tag and working tree. Stage only intended files, review diffs, run relevant checks, update this log, commit and create a unique local tag. Never move an existing tag. Review the full diff and verify recovery before any authorized push. Do not publish automatically.

## Recover without overwriting current work

From the repository root, choose an unused folder and branch name. For example:

~~~powershell
git worktree add -b recovery/baseline ../Exhibit-recovery exhibit-v0.0.0-baseline
git -C ../Exhibit-recovery status -sb
~~~

Use the desired tag in place of the baseline. Keep the original checkout until recovery is verified. For shared history, use a reviewed revert commit. Tags protect committed files only. Local databases, credentials and untracked data need separate backups before migrations. Local tags do not protect against disk loss.
