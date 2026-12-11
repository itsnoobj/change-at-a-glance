---
name: vchange
description: Make a color-coded Mermaid diagram of a git change (components, import edges, changed files with +N −M, ticket IDs) with the `vchange` CLI (no LLM), and put it in a GitHub PR or GitLab MR description. Use when the user asks to visualize, diagram, or summarize a diff, branch, commit range, PR, or MR, or asks to add a change diagram to a PR/MR.
---

# vchange

The diagram is made by a script from git. Do not read the diagram text. Line 1 of stdout is always a 1-line summary; read only that line (`| head -1`).

## Commands

| User says | Run | Reply with |
|---|---|---|
| "diagram this branch" / "visualize the change" | `vchange diff \| head -1` | that line |
| "diagram main...feature" | `vchange diff main...feature \| head -1` | that line |
| "show it" / "open the diagram" | `vchange open` | line 1, and the path on line 2 |
| "add the diagram to PR 12" | `vchange pr 12` | the 1 line it prints (`PR #12 updated · vchange …`) |
| "add the diagram to MR 7" (GitLab) | `vchange mr 7` | the 1 line it prints |
| "what would it put in the PR?" | `vchange pr 12 --dry-run \| head -1` | that line (`PR #12 dry run · vchange …`); the new body follows it |

- Range: `base...head` (`base..head` is the same: both start from the merge base). Default: `origin/HEAD...HEAD`, else `origin/main`, `main`, `origin/master`, `master` as base.
- `vchange pr` / `vchange mr` replace only the block between `<!-- vchange:start -->` and `<!-- vchange:end -->`. The rest of the body stays. A second run changes nothing.
- Summary line: `vchange RANGE: N files +A −D · components … · edges +x −y · Tickets: S1.2, T1.2.3`.
- Exit 1 = git, gh, or glab error. Exit 2 = bad usage. The error is one line on stderr.

## Components

A component is the first folder of a path (root files: `(root)`). To group in another way, write `arch.map` in the repo root:

```
# component: glob, glob   (first match wins; ** crosses folders)
api: src/api/**
core: src/core/**, lib/*.py
```

Import edges come from Python (`ast`) and JS/TS relative imports. Colors: green added, red removed, yellow changed, grey unchanged.
