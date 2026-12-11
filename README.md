# visualize-change (`vchange`)

**One command. Two color-coded diagrams of your change in the PR description: the components, and the changed files connected by their imports. A table of the changed files comes after them. One more command shows the same for each story of a branch.**

Read only the layer you need:
**[10 seconds](#layer-1--10-seconds)** → **[1 minute](#layer-2--1-minute)** → **[5 minutes](#layer-3--5-minutes)** → **[details](#layer-4--details)**.

---

## Layer 1 · 10 seconds

```bash
vchange pr 12                        # put the diagram in GitHub PR #12
vchange report main...HEAD --mo      # write arch.md, open it in mo
vchange history main...HEAD --mo     # one section per story: diagram + files
```

![The architecture diagram of a change in this repo: E2 (S2.1 to S2.3)](docs/change-diagram.png)

*This repo's own change for stories S2.1 to S2.3: `.vchange/35a8427...21825ef/arch.md` from `vchange report 35a8427...21825ef`.*

- Green = added. Red = removed (dashed arrow = removed import). Yellow = changed. Grey = unchanged neighbor.
- Each box is a component, with `name · N files +A −D`. The diagram goes from top to bottom.
- Arrows are imports between components. The label is the count of file imports in the arrow (`1→2`: the count changed).
- A component with no import arrow is not a box. One line under the diagram names it.

![The file flow of the same change: the changed files and the files they import](docs/file-flow.png)

*The file flow of the same change: each changed file, the files that it imports or that import it (grey), one group per component. The label of an arrow is the imported names.*

![One section of the history page of this repo: story S2.1](docs/history-section.png)

*One section of `.vchange/history.md` from `vchange history f2da993...HEAD` on this repo: story S2.1, compared to the story before it (S1.5). The order is: summary, components, file flow, files. There is no line-level diff.*

---

## Layer 2 · 1 minute

### Install

```bash
git clone <this repo> ~/.visualize-change
~/.visualize-change/install.sh      # links vchange into ~/.local/bin and the skill into ~/.claude/skills
vchange --help
```

`~/.visualize-change/install.sh --uninstall` removes only the links that it made.

### Use

| You want | Run |
|---|---|
| The diagram of your branch, as Markdown | `vchange diff` (default `origin/HEAD...HEAD`, else `origin/main`, `main`, `origin/master`, `master`) |
| The diagram of a range | `vchange diff main...feature` |
| The diagram and the file table, as a file | `vchange report` (writes `arch.md`) |
| `arch.md` in the `mo` Markdown viewer | `vchange report --mo` (`mo` must be on `PATH`) |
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
Legend: green = added · red = removed · yellow = changed · grey = unchanged · dashed arrow = removed import

### Components

```mermaid
flowchart TD
  ...
```

Not in diagram (no imports to or from other components): (root) +2 −2 · tests +73 −76

### File flow

```mermaid
flowchart TD
  ...
```

Tests changed: 4 files +73 −76

### Files

| component | file | +/− |
|---|---|---|
| hosts | `skill/scripts/hosts.py` | +77 −0 |
~~~

- Line 1 is the summary. Agents read only this line. Every command prints it as line 1 (`report` and `open` print the `arch.md` path on line 2, `history` prints the `history.md` path on line 2, `--dry-run` prints the new body after it). `vchange diff | head -1` exits 0 with no error.
- `vchange diff`, `vchange pr` and `vchange mr` put a table of the changed files under the diagram. The biggest files (lines changed) come first, then the rows go by path. The table has max 50 rows, then `+K more files`. `arch.md` and each section of `history.md` have the same table.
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
- File flow: every changed file, plus each file that it imports or that imports it (grey), in one `subgraph` per component. A node shows the file name (with its folders if two files in the same component have the same name), and `+N −M` for a changed file (`← a/` for a file that moved from folder `a`). A second, small line says what the file is for: the first line of its docstring (Python) or of its top comment (JS/TS), max 45 chars. An edge label is the imported names (Python: the names of `from x import a, b`; for a module, `import x` or `from p import mod`, the attributes the file uses on it, such as `x.run`, or the module name if it uses none; JS/TS: the named imports, `default`, or for `import * as ns` the members the file uses, such as `ns.get`), max 3, then `+k`. Green = added, red dashed = removed, amber = other names, grey = unchanged. If a file is deleted and a file that did not change still imports it, the red dashed edge says `unresolved:` (a broken import).
- Test files (under `tests/`, `test/`, `__tests__/`, or named `test_*.py`, `*_test.py`, `*.test.*`, `*.spec.*`) are not in the file flow. The line `Tests changed: N files +A −D` counts them. Changed files with no import edge are in a `Not in diagram (no imports): …` line.
- A one-line key above each diagram says what an arrow and its label mean (`A → B`: A imports B).
- The file flow has max 40 file nodes and 60 edges. If there are more, vchange keeps the changed files with the most lines changed, and a line under the diagram says so.
- Size budget: at most 50,000 chars of Mermaid and 499 edges (Mermaid's defaults). If the component diagram is larger, vchange hides grey neighbors, then keeps only the biggest components. If the two diagrams together are larger, vchange drops the file flow diagram first. Line 1 says what was reduced.
- Node IDs are stable and never clash: `c_` (component) or `f_` (file) plus a sha1 prefix of the name.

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
<summary><b>Development</b></summary>

```bash
python3 -m unittest discover -s tests          # standard library only
coverage run -m unittest discover -s tests && coverage report   # fail_under = 90
```

- Python 3.10+ standard library only. CI runs Python 3.10 and 3.13.
- Layout: `skill/SKILL.md` (agent skill), `skill/scripts/vchange` (CLI), `gitio.py` (all git calls), `graph.py` (components, imports with names, graph diffs), `change.py` (the change model), `history.py` (commits grouped into changes), `to_mermaid.py` (the two diagrams and the file table), `to_history.py` (history page), `hosts.py` (PR/MR bodies).
- One test file per module in `tests/`. The tests make throwaway git repos and put a fake `gh` and `glab` on `PATH`.
- The plan is in [`tickets.md`](tickets.md).

</details>
