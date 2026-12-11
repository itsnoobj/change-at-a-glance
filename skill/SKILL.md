---
name: vchange
description: Make a color-coded Mermaid diagram of a git change (one node per component with +N −M, import edges, ticket IDs) and a side-by-side file diff page with the `vchange` CLI (no LLM), and put the diagram in a GitHub PR or GitLab MR description. Use when the user asks to visualize, diagram, or summarize a diff, branch, commit range, PR, or MR, or asks to add a change diagram to a PR/MR.
---

# vchange

The diagram is made by a script from git. Do not read the diagram text. Line 1 of stdout is always a 1-line summary; read only that line (`| head -1`).

## Commands

| User says | Run | Reply with |
|---|---|---|
| "diagram this branch" / "visualize the change" | `vchange diff \| head -1` | that line |
| "diagram main...feature" | `vchange diff main...feature \| head -1` | that line |
| "make a report" / "write the diagram and diff to files" | `vchange report` | line 1, and the paths on lines 2 and 3 (`arch.md`, `files.html`) |
| "show it" / "open the diff" | `vchange open` (same as `vchange report --open`) | line 1, and the paths on lines 2 and 3 |
| "open the diagram in mo" | `vchange report --mo` (opens `arch.md` in `mo`; only with this flag) | line 1, and the paths on lines 2 and 3 |
| "remove the old reports" | `vchange report --clean` (removes the other `.vchange/<base7>...<head7>/` folders) | line 1, and the stderr line `removed N old report folders` |
| "add the diagram to PR 12" | `vchange pr 12` | the 1 line it prints (`PR #12 updated · vchange …`) |
| "add the diagram to MR 7" (GitLab) | `vchange mr 7` | the 1 line it prints |
| "what would it put in the PR?" | `vchange pr 12 --dry-run \| head -1` | that line (`PR #12 dry run · vchange …`); the new body follows it |

- Range: `base...head` (`base..head` is the same: both start from the merge base). Default: `origin/HEAD...HEAD`, else `origin/main`, `main`, `origin/master`, `master` as base.
- `vchange pr` / `vchange mr` replace only the block between `<!-- vchange:start -->` and `<!-- vchange:end -->`. The rest of the body stays. A second run changes nothing.
- `vchange report` writes `.vchange/<base7>...<head7>/arch.md` (summary, legend, component diagram) and `files.html` (side-by-side diff, self-contained) in the repo root. `.vchange/` goes in `.git/info/exclude`. Old report folders stay until `vchange report --clean`.
- `vchange diff`, `pr` and `mr` put a file table under the diagram: biggest files first, max 50 rows.
- Summary line: `vchange RANGE: N files +A −D · components … · edges +x −y · Tickets: S1.2, T1.2.3`.
- Exit 1 = git, gh, or glab error. Exit 2 = bad usage. The error is one line on stderr.

## Components

A component is the first folder of a path (root files: `(root)`). To group in another way, write `arch.map` in the repo root:

```
# component: glob, glob   (first match wins; ** crosses folders)
api: src/api/**
core: src/core/**, lib/*.py
```

Each diagram node is `name · N files +A −D`. There are no file nodes. Import edges come from Python (`ast`) and JS/TS relative imports. Colors: green added, red removed, yellow changed, grey unchanged.
