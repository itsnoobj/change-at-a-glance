# change-at-a-glance

[![CI](https://github.com/itsnoobj/change-at-a-glance/actions/workflows/test.yml/badge.svg)](https://github.com/itsnoobj/change-at-a-glance/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![No LLM to render](https://img.shields.io/badge/render-no%20LLM-brightgreen.svg)](#how-the-diagram-is-made)

**Is the change built the right way? A color-coded architecture and file-flow diagram of every change, from git, no LLM.**

This README uses progressive disclosure. Read only the layer you need:
**[10 seconds](#layer-1--10-seconds)** → **[1 minute](#layer-2--1-minute)** → **[5 minutes](#layer-3--5-minutes)** → **[details](#layer-4--details)**.

---

## Layer 1 · 10 seconds

`vchange` reads a branch, a range or a PR from git. It draws the components that changed and the imports between them. It puts the diagram in the PR description.

```bash
vchange pr 12      # the diagram of PR #12, in its description
```

![The architecture diagram of a change in this repo: E2 (S2.1 to S2.3)](docs/img/change-diagram.png)

- **See the shape, not the lines.** Green = added, red = removed, yellow = changed, grey = unchanged neighbor. You see a new dependency before you read code.
- **In the PR, with no image host.** `vchange pr 12` writes Mermaid into the PR body. GitHub and GitLab show it as a picture.
- **Built for coding agents.** A script draws the diagram. An agent reads one summary line (about 100 tokens).

The pair: [tickets-at-a-glance](https://github.com/itsnoobj/tickets-at-a-glance) asks "are we building the right thing?". change-at-a-glance asks "is it built the right way?".

---

## Layer 2 · 1 minute

### Install

<details>
<summary><b>Copy this prompt into your coding agent</b> (Claude Code, Codex, Kiro)</summary>

```text
Install change-at-a-glance for me:
1. Run: git clone https://github.com/itsnoobj/change-at-a-glance ~/.change-at-a-glance
2. Run: ~/.change-at-a-glance/install.sh
3. Run: vchange --help   (it must print the command list)
4. install.sh registers the skill for Claude Code, Codex and Kiro. If it did not
   register one for you, add this line to your own rules file:
   "For change diagrams, follow ~/.change-at-a-glance/skill/SKILL.md."
5. Run: vchange diff | head -1   in the current git repo.
Tell me the result of each step.
```

</details>

<details>
<summary><b>Or install by hand</b> (3 commands)</summary>

```bash
git clone https://github.com/itsnoobj/change-at-a-glance ~/.change-at-a-glance
~/.change-at-a-glance/install.sh
vchange --help
```

</details>

### Quickstart

```bash
vchange diff                # the diagrams of your branch against the default branch
vchange history --mo        # one section per story of the branch, opened in mo
vchange pr 12               # put the diagrams in GitHub PR #12
```

### Ask your agent

| You say | The agent does |
|---|---|
| `/vchange` (on a branch) | Runs `vchange diff` against the default base and `vchange report`. Replies with the summary line. |
| `/vchange 12` | Runs `vchange pr 12`. The PR description gets the diagrams. |
| "What did this branch change?" | Runs `vchange diff`. Replies with line 1. |
| "Show the history of changes." | Runs `vchange history --mo`. |
| "Update the PR description with a diagram." | Runs `vchange pr N`. |

Or skip the LLM: type `! vchange diff` in Claude Code, or run it in any terminal.

### You run this → you see this

![The file flow of the same change: the changed files and the files they import](docs/img/file-flow.png)

*The file flow of the same change: each changed file, the files that it imports or that import it (grey), one group per component. The label of an arrow is the imported names.*

- Each box in the component diagram is a component, with `name · N files +A −D`. The diagram goes from top to bottom.
- Arrows are imports between components. The label is the count of file imports in the arrow (`1→2`: the count changed). A dashed red arrow is a removed import.
- A component with no import arrow is not a box. One line under the diagram names it.

![One section of the history page of this repo: story S2.1](docs/img/history-section.png)

*One section of `.vchange/history.md` from `vchange history f2da993...HEAD` on this repo: story S2.1, compared to the story before it (S1.5). The order is: summary, components, file flow, files. There is no line-level diff.*

### All commands

| You want | Run |
|---|---|
| The diagram of your branch, as Markdown | `vchange diff` (default `origin/HEAD...HEAD`, else `origin/main`, `main`, `origin/master`, `master`) |
| The diagram of a range | `vchange diff main...feature` |
| The diagram and the file table, as a file | `vchange report` (writes `arch.md`) |
| `arch.md` in the [`mo`](https://github.com/k1LoW/mo) Markdown viewer | `vchange report --mo` (`mo` must be on `PATH`) |
| A new report, and no old report folders | `vchange report --clean` |
| The report in `mo` | `vchange open` (same as `vchange report --mo`; if `mo` is not on `PATH`, it prints the path) |
| The diagram and files for each story of a branch | `vchange history main...HEAD` (add `--mo` to open it, `--by commit` for one section per commit) |
| The diagram in a GitHub PR body | `vchange pr 12` |
| The diagram in a GitLab MR description | `vchange mr 7` |
| The new body, without a change | `vchange pr 12 --dry-run` |

`vchange pr` and `vchange mr` change only the block between `<!-- vchange:start -->` and `<!-- vchange:end -->`. The rest of the body stays the same. A second run makes no edit.

---

## Layer 3 · 5 minutes

### What the output is

~~~text
vchange main...HEAD: 9 files +416 −11 · components 4 changed, 1 added, 0 removed · edges +1 −0 · Tickets: S2.1, S2.2, S2.3

### Architecture

```mermaid
flowchart TD
  ...
```

Not in diagram (tests, docs): Tests +73 −76 · Docs +2 −2

<details><summary>File flow</summary>

```mermaid
flowchart TD
  ...
```

Tests changed: 4 files +73 −76

</details>
~~~

- Line 1 is the summary. Agents read only this line. Every command prints it as line 1 (`report` and `open` print the `arch.md` path on line 2, `history` prints the `history.md` path on line 2, `--dry-run` prints the new body after it). `vchange diff | head -1` exits 0 with no error.
- `vchange diff`, `vchange pr` and `vchange mr` write the same text: the summary line, `### Architecture`, and the file flow in a closed `<details>` block. They have no file table. If the two diagrams are too large, the file flow goes first.
- `arch.md` and each section of `history.md` have a table of the changed files under the diagrams. The biggest files (lines changed) come first, then the rows go by path. The table has max 50 rows, then `+K more files`.
- Ticket IDs (`E1`, `S1.2`, `T1.2.3`) come from the head branch name and the commit messages. If `tickets.md` exists at head, only IDs in it count. If not, an ID must have a dot (`S1.2`, not `S3`), because `S3`, `E2`, `T4` are common words. They connect the change to the stories in a [tickets-at-a-glance](https://github.com/itsnoobj/tickets-at-a-glance) `tickets.md`.
- GitHub and GitLab show the Mermaid block as a picture. No image host is necessary.

### The report folder

`vchange report RANGE` writes one file, `.vchange/<base7>...<head7>/arch.md`, in the repo root. It has the summary line, the legend, the component diagram and the file flow diagram in ```` ```mermaid ```` blocks, and the file table. Open it in a Markdown viewer. `--mo` opens it in `mo`. vchange starts `mo` only with this flag (or with `vchange open`). It starts `mo` in its own session, with no stdin.

vchange adds `.vchange/` to `.git/info/exclude` once, so `git status` stays clean. Two runs on the same range give byte-identical files.

Each new head makes a new folder, and old folders stay. `vchange report --clean` writes the report and then removes the other report folders (names `<base7>...<head7>`) in `.vchange/`. It prints the count on stderr. Without `--clean`, vchange removes nothing. To remove all reports, run `rm -rf .vchange`.

### The history page

`vchange history RANGE` writes `.vchange/history.md`: the architecture diagram and the changed files for each change, compared to the change before it.

- vchange reads the first-parent commits of the range (`git rev-list --first-parent`), from the merge base.
- Consecutive commits whose subjects start with the same ticket ID (`S1.2 …`) are one change. The ID rules are the same as for `Tickets:` (see above). A commit with no leading ID is its own change. `--by commit` makes one change per commit.
- The page has a table of contents (change, files, +/−, edges +/−) and one `## <title>` section per change. Each section has a `compared to:` line, the summary line, `### Components`, `### File flow`, and `### Files`.
- Each diagram compares the last commit of the change with the last commit of the change before it (the merge base for the first change).
- vchange parses each commit once and each file version (blob) once. This repo (about 20 changes) takes about 2 s.
- Line 1 of stdout is `vchange history RANGE: N changes · F files · +A −D`. Line 2 is the path.

### Components

A component is the first folder of a path. Files in the repo root go to `(root)`. To group files in a different way, write `arch.map` in the repo root:

```text
# component: glob, glob      (first match wins; ** crosses folders)
api:  src/api/**
core: src/core/**, lib/*.py
```

This repo has its own [`arch.map`](arch.map).

### The architecture model (C4 style)

`arch.map` can also hold a small [C4](https://c4model.com)-style model: a person, the software system, its components, the external systems, and a verb on each arrow. If it has `component` lines, the component diagram uses the model. Each box shows its name, `[type]`, one line of responsibility, and `+N −M` if it changed. A new arrow is thick green with `NEW:`. A removed one is red and dashed with `REMOVED:`. An import that has no `edge` line in the model says `not in model`: the change may not follow the architecture, or the model needs the edge.

```text
system vchange | vchange
person dev | Developer / coding agent | Person
external gh | GitHub / GitLab | External: gh, glab
component hosts | PR/MR publisher | Component | skill/scripts/hosts.py | Puts the diagram block in the PR body
edge cli -> hosts | publishes diagram
edge hosts -> gh | gh pr edit / glab mr update
```

![The C4-style diagram of story S2.1 in this repo: the new PR/MR publisher, in green](docs/img/c4.png)

*Story S2.1 from `vchange history f2da993...HEAD`: the CLI (yellow) gets a new PR/MR publisher (green), which writes to GitHub/GitLab.*

vchange uses the `arch.map` of the head commit of the range. If the head is the checked-out commit, it uses the file in the work tree, so an edit shows before you commit it. If the head has no model, it also uses the work tree: an old change shows in today's model.

The render uses no LLM. An agent writes the model one time per repo: `vchange model --context` prints a compact dump (about 3,500 chars on this repo, no file contents). In a big repo, it splits each big folder into its subfolders (max 40 folder groups), and with no model it shows the imports between these folder groups. After that, the summary line shows `model: N unmapped files · M edges without a label` when the model is out of date, and `vchange model --check` exits 1 (for CI). `--check` also prints `note:` lines for a component with no files and for a model edge between two components with no import; notes do not change the exit code, because a call that is not an import (HTTP, a subprocess) is a valid edge.

### How the diagram is made

1. `git diff --numstat -M` gives the changed files and `+N −M`.
2. vchange reads all files at the base and at the head (one `git cat-file --batch` process).
3. It finds imports: Python with `ast`, JS/TS with a regex (relative paths only).
4. It makes a component graph and a file graph (with the imported names) for the base and for the head, and compares them.
5. It writes Mermaid text: one node per component, then one node per file. The same input gives byte-identical output.

There is no LLM in this path.

---

## Layer 4 · details

<details>
<summary><b>Ranges</b></summary>

- `base...head` (three dots): the change from the merge base. This is what a PR shows.
- `base..head` (two dots) is the same: vchange always starts from the merge base, so new commits on `base` never show as removed.
- `vchange pr N` and `vchange mr N` use the base and head commits that GitHub or GitLab reports for the PR or MR (`headRefOid`, `diff_refs`), never a local branch of the same name. A missing commit is fetched from `origin` (also `pull/N/head` or `merge-requests/N/head`). Line 1 shows `<base branch>...<head branch>`. Use `--range` to set the range yourself.

</details>

<details>
<summary><b>Import rules</b></summary>

- Python: `import a.b` and `from a.b import c` resolve from the repo root, from `src/`, and from the folder of the file. Relative imports (`from ..x import y`) resolve from the package of the file. vchange does not guess by module name (a false edge is worse than a missing edge), so `sys.path` tricks give no edge.
- Files with no extension count as Python if the first line is a `python` shebang.
- JS/TS: `import … from '…'`, `export … from '…'`, `import '…'`, `import('…')`, `require('…')`. Only relative paths (`./`, `../`). Imports in `//` and `/* */` comments do not count. Tried extensions: `.ts .tsx .js .jsx .mjs`, then `/index.*`.
- Imports that do not resolve to a repo file are ignored.

</details>

<details>
<summary><b>Diagram rules</b></summary>

- All components with a changed file, and all added or removed components, are shown.
- An untouched component is shown (grey) only if it has an import edge to a shown component, or an edge that changed.
- One node per component: `name · N files +A −D` (binary files count 0 lines). A grey neighbor shows only its name. The files are in the table under the diagram.
- A component with no import edge in the diagram is not shown. The line `Not in diagram (no imports to or from other components): …` under the diagram names it with its +/−. If no edge is left, there is no diagram, only that line.
- An edge label is the count of file imports between the two components. Green = added, red dashed = removed, amber with `2→3` = the count changed.
- File flow: every changed file, plus each file that it imports or that imports it (grey), in one `subgraph` per component. A node shows the file name (with its folders if two files in the same component have the same name), and `+N −M` for a changed file (`← a/` for a file that moved from folder `a`). A second, small line says what the file is for: the first line of its docstring (Python) or of its top comment (JS/TS), max 45 chars. An edge label is the imported names (Python: the names of `from x import a, b`; for a module, `import x` or `from p import mod`, the attributes the file uses on it, such as `x.run`, or the module name if it uses none; JS/TS: the named imports, `default`, or for `import * as ns` the members the file uses, such as `ns.get`), max 3, then `+k`. Green = added, red dashed = removed, amber = the names changed, shown as `+new −gone`, grey = unchanged. If a file is deleted and a file that did not change still imports it, the red dashed edge says `unresolved:` (a broken import).
- Test files (under `tests/`, `test/`, `__tests__/`, or named `test_*.py`, `*_test.py`, `*.test.*`, `*.spec.*`) are not in the file flow. The line `Tests changed: N files +A −D` counts them. Changed files with no import edge are in a `Not in diagram (no imports): …` line.
- A one-line key above each diagram says what an arrow and its label mean (`A → B`: A imports B).
- The file flow shows max 3 grey neighbors per changed file (changed edges first). The other neighbors are one grey node per component, `app · 12 files`, with the edge label `+12`.
- The file flow has max 40 file nodes and 60 edges. If there are more, vchange keeps the changed files with the most lines changed, and a line under the diagram says so.
- Each Mermaid block starts with `%%{init: {"flowchart": {"useMaxWidth": true}}}%%`: the diagram scales to the width of the page, so GitHub and GitLab never cut it off (with `false` a wide diagram keeps its natural width and the host clips it). A very wide diagram gets smaller text, so if one rank of a diagram has more than 8 nodes, the diagram goes left to right (`flowchart LR`).
- Size budget: at most 50,000 chars of Mermaid (with the init line) and 499 edges (Mermaid's defaults). If the component diagram is larger, vchange hides grey neighbors, then keeps only the biggest components. If the two diagrams together are larger, vchange drops the file flow diagram first. Line 1 says what was reduced.
- Node IDs are stable and never clash: `c_` (component), `f_` (file), `g_` (group of files), `p_` (person) or `x_` (external) plus a sha1 prefix of the name.

</details>

<details>
<summary><b>Exit codes</b></summary>

| Code | Meaning |
|---|---|
| 0 | OK |
| 1 | git, gh, or glab error (one line on stderr) |
| 2 | Bad usage (one line on stderr) |

</details>

<details>
<summary><b>Install details and uninstall</b></summary>

`install.sh` does this:

- Links the CLI to `~/.local/bin/vchange`. It warns if that folder is not on `PATH`.
- Links `skill/` to `~/.claude/skills/vchange` (Claude Code) and `~/.codex/skills/vchange` (Codex), if those folders exist. In Claude Code, the skill is the `/vchange` command.
- Writes a pointer file `~/.kiro/steering/vchange.md` (Kiro), if `~/.kiro` exists.
- Never overwrites a file or a link that it did not make. It prints a warning instead.

To remove all of it, run `./install.sh --uninstall`. `git pull` in `~/.change-at-a-glance` updates the CLI and the skill.

</details>

<details>
<summary><b>Development</b></summary>

```bash
python3 -m unittest discover -s tests          # standard library only
coverage run -m unittest discover -s tests && coverage report   # fail_under = 90
```

- Python 3.10+ standard library only. CI runs Python 3.10 and 3.13.
- One test file per module in `tests/`. The tests make throwaway git repos and put a fake `gh` and `glab` on `PATH`.
- This repo plans itself with [tickets-at-a-glance](https://github.com/itsnoobj/tickets-at-a-glance): [`tickets.md`](tickets.md).

See [CONTRIBUTING.md](CONTRIBUTING.md) for the repo map and how to extend it.

</details>

## License

[MIT](LICENSE) © itsnoobj
