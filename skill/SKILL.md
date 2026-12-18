---
name: change-at-a-glance
description: Draw color-coded Mermaid diagrams of a git change with the `vchange` CLI (no LLM) — a component architecture diagram with import counts, a file flow diagram of the changed files linked by their imports, and a file table, with ticket IDs. Puts them in a GitHub PR or GitLab MR description, and writes a history page with one diagram per story. Use when the user asks for a change diagram, the architecture of this change/PR/MR/branch, "what did this branch change", to visualize or diagram the diff, the history of changes story by story, to update the PR description with a diagram, or types /vchange.
---

# vchange

A script draws the diagrams from git. Line 1 of stdout is always a 1-line summary. Read only that line.

## When invoked: pick the first case that applies

| Case | Do |
|---|---|
| Arguments are a PR number (`12`, `#12`, a PR URL) | `vchange pr 12` (digits only). For a GitLab MR: `vchange mr 12`. Reply with the 1 line it prints |
| Arguments say "history" (or "each story", "story by story") | `vchange history --mo`. Reply with line 1 and the `history.md` path |
| Arguments are a range (`main...feature`, `HEAD~3..HEAD`) | `vchange diff RANGE \| head -1`, then `vchange report RANGE`. Reply with the summary line and the `arch.md` path |
| Arguments ask for something else (see Examples) | Do it |
| No arguments, on a branch | `vchange diff \| head -1` (default base), then `vchange report`. Reply with the summary line and the `arch.md` path |
| No arguments, on the default branch | `vchange diff HEAD~1..HEAD \| head -1`. Reply with that line. Offer `vchange history` in one line |

## Examples: request → action

| User says | Run | Reply with |
|---|---|---|
| "what did this branch change?" / "visualize the diff" | `vchange diff \| head -1` | that line |
| "change diagram of main...feature" | `vchange diff main...feature \| head -1` | that line |
| "architecture of this change" / "write the diagram to a file" | `vchange report` | line 1, and the `arch.md` path on line 2 |
| "show it" / "open the diagram" | `vchange open` (same as `vchange report --mo`; without `mo` on `PATH` it only writes the file) | line 1, and the path on line 2 |
| "history of changes" / "the architecture for each story" | `vchange history --mo` (`--by commit`: one section per commit) | line 1 (`vchange history …: N changes · …`), and the `history.md` path |
| "update the PR description with a diagram" / "add the diagram to PR 12" | `vchange pr 12` | the 1 line it prints (`PR #12 updated · vchange …`) |
| "add the diagram to MR 7" (GitLab) | `vchange mr 7` | the 1 line it prints |
| "what would it put in the PR?" | `vchange pr 12 --dry-run \| head -1` | that line; the new body follows it |
| "remove the old reports" | `vchange report --clean` | line 1, and the stderr line `removed N old report folders` |

## Run the CLI, never read the generated files

- Read only line 1 of stdout (`| head -1`), plus the path on line 2 for `report`, `open` and `history`.
- Do not read `arch.md`, `history.md` or the Mermaid text. The user opens them in a viewer.
- Do not draw or edit a diagram yourself. If the diagram is wrong, change `arch.map` or the code, then run the CLI again.
- Tell the user they can skip the LLM fully: type `! vchange diff` in Claude Code, or run it in any terminal.

## Architecture model

`arch.map` can hold a C4-style model (`system`, `person`, `external`, `component`, `edge` lines). With it, the component diagram shows boxes with a type and a responsibility, and verbs on the arrows.

1. If `arch.map` has no `component` line, or line 1 shows `model:` drift, run `vchange model --context`.
2. Write or update the model lines in `arch.map` from that output. Change only the lines that need it.
3. Run `vchange model --check`. Exit 0 = no drift.

- Do not read source files for this. Read them only if `--context` is not enough.
- Token cost: this is the only LLM step. It occurs one time per repo, plus small updates.

## No LLM in the render path

`git diff` → imports (Python `ast`, JS/TS relative imports) → component graph and file graph at base and head → Mermaid text. The same input gives byte-identical output.

## Reference

- Range: `base...head` (`base..head` is the same: both start from the merge base). Default: `origin/HEAD...HEAD`, else `origin/main`, `main`, `origin/master`, `master` as base.
- `vchange pr` / `vchange mr` replace only the block between `<!-- vchange:start -->` and `<!-- vchange:end -->`. The rest of the body stays. A second run changes nothing. The block (and `vchange diff`) is: line 1, `### Architecture`, the file flow in `<details>`. No file table.
- `vchange report` writes `.vchange/<base7>...<head7>/arch.md` (summary, legend, `### Components`, `### File flow`, `### Files`) in the repo root. `.vchange/` goes in `.git/info/exclude`. Old report folders stay until `vchange report --clean`.
- `vchange history` writes `.vchange/history.md`: one section per change (consecutive first-parent commits with the same leading ticket ID; a commit with no ID is its own change). Each section compares the change with the change before it.
- Summary line: `vchange RANGE: N files +A −D · components … · edges +x −y · model: N unmapped files · M edges without a label · Tickets: S1.2, T1.2.3` (the `model:` part only if there is drift).
- Exit 1 = git, gh, or glab error. Exit 2 = bad usage. The error is one line on stderr.

A component is the first folder of a path (root files: `(root)`). To group in another way, write `arch.map` in the repo root:

```
# component: glob, glob   (first match wins; ** crosses folders)
api: src/api/**
core: src/core/**, lib/*.py
# C4 model lines ('|' between fields); globs of both kinds share one first-match list
system shop | Shop
person dev | Developer | Person
external db | Database | External | db
component web | Web API | Component: Python | src/web/** | Serves HTTP
component docs | Docs | Docs | docs/**, README.md |
edge dev -> web | calls
edge web -> db | stores orders
```

Type `Tests` or `Docs`: not a box, one line under the diagram.

Every Mermaid block starts with `useMaxWidth: true`: the diagram scales to the page width, so GitHub and GitLab do not cut it off (a very wide one gets smaller text; more than 8 nodes in one rank goes left to right).

Colors: green added, red removed (dashed), yellow/amber changed, grey unchanged neighbor. Component edge label = count of file imports (`2→3` if it changed). File flow edge label = imported names; on an amber edge, the change: `+new −gone`. Test files are left out of the file flow and counted in `Tests changed: …`. Max 3 grey neighbors per changed file; the rest are one node per component (`app · 12 files`, edge `+12`). A diagram with more than 8 nodes in one rank goes left to right.
