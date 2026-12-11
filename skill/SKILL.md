---
name: vchange
description: Make color-coded Mermaid diagrams of a git change (a component diagram with import counts, and a file flow diagram of the changed files linked by their imports, with ticket IDs) with a file table, using the `vchange` CLI (no LLM). It also writes a history page with one diagram and file table per story, and puts the diagram in a GitHub PR or GitLab MR description. Use when the user asks to visualize, diagram, or summarize a diff, branch, commit range, PR, or MR, asks how the architecture changed story by story, or asks to add a change diagram to a PR/MR.
---

# vchange

The diagram is made by a script from git. Do not read the diagram text. Line 1 of stdout is always a 1-line summary; read only that line (`| head -1`).

## Commands

| User says | Run | Reply with |
|---|---|---|
| "diagram this branch" / "visualize the change" | `vchange diff \| head -1` | that line |
| "diagram main...feature" | `vchange diff main...feature \| head -1` | that line |
| "make a report" / "write the diagram to a file" | `vchange report` | line 1, and the `arch.md` path on line 2 |
| "show it" / "open the diagram" | `vchange open` (same as `vchange report --mo`; without `mo` on `PATH` it only writes the file) | line 1, and the path on line 2 |
| "open the diagram in mo" | `vchange report --mo` (opens `arch.md` in `mo`; only with this flag) | line 1, and the path on line 2 |
| "show the history" / "the architecture for each story" | `vchange history main...HEAD` (`--mo` opens it; `--by commit`: one section per commit) | line 1 (`vchange history …: N changes · …`), and the `history.md` path on line 2 |
| "remove the old reports" | `vchange report --clean` (removes the other `.vchange/<base7>...<head7>/` folders) | line 1, and the stderr line `removed N old report folders` |
| "add the diagram to PR 12" | `vchange pr 12` | the 1 line it prints (`PR #12 updated · vchange …`) |
| "add the diagram to MR 7" (GitLab) | `vchange mr 7` | the 1 line it prints |
| "what would it put in the PR?" | `vchange pr 12 --dry-run \| head -1` | that line (`PR #12 dry run · vchange …`); the new body follows it |

- Range: `base...head` (`base..head` is the same: both start from the merge base). Default: `origin/HEAD...HEAD`, else `origin/main`, `main`, `origin/master`, `master` as base.
- `vchange pr` / `vchange mr` replace only the block between `<!-- vchange:start -->` and `<!-- vchange:end -->`. The rest of the body stays. A second run changes nothing.
- `vchange report` writes `.vchange/<base7>...<head7>/arch.md` (summary, legend, `### Components`, `### File flow`, `### Files`) in the repo root. There is no line-level diff. `.vchange/` goes in `.git/info/exclude`. Old report folders stay until `vchange report --clean`.
- `vchange history` writes `.vchange/history.md`: one section per change (consecutive first-parent commits with the same leading ticket ID; a commit with no ID is its own change). Each section compares the change with the change before it: component diagram, file flow and file table.
- The file table under each diagram: biggest files first, max 50 rows.
- Summary line: `vchange RANGE: N files +A −D · components … · edges +x −y · Tickets: S1.2, T1.2.3`.
- Exit 1 = git, gh, or glab error. Exit 2 = bad usage. The error is one line on stderr.

## Components

A component is the first folder of a path (root files: `(root)`). To group in another way, write `arch.map` in the repo root:

```
# component: glob, glob   (first match wins; ** crosses folders)
api: src/api/**
core: src/core/**, lib/*.py
```

Component diagram (`flowchart TD`): each node is `name · N files +A −D`; an edge label is the count of file imports (`2→3` if it changed). A component with no edge is named in the line `Not in diagram (no imports to or from other components): …` under it.

File flow diagram (`flowchart TD`): the changed files and their direct import neighbours (grey), one subgraph per component; a node has a small second line with the first line of the file's docstring or top comment; an edge label is the imported names (max 3, each max 30 chars, then `+k`). Test files are left out and counted in `Tests changed: …`. Max 40 file nodes and 60 edges (the biggest changed files stay). If the two diagrams are too big, the file flow is dropped first.

Import edges come from Python (`ast`) and JS/TS relative imports. Colors: green added, red removed (dashed), yellow/amber changed, grey unchanged.
