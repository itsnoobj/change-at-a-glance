# visualize-change (`vchange`)

**One command. A color-coded architecture diagram of your change, in the PR description, plus a side-by-side file diff.**

Read only the layer you need:
**[10 seconds](#layer-1--10-seconds)** → **[1 minute](#layer-2--1-minute)** → **[5 minutes](#layer-3--5-minutes)** → **[details](#layer-4--details)**.

---

## Layer 1 · 10 seconds

```bash
vchange pr 12                        # put the diagram in GitHub PR #12
vchange report main...HEAD --open    # write arch.md + files.html, open files.html
```

![The architecture diagram of a change in this repo: E2 (S2.1 to S2.3)](docs/change-diagram.png)

*This repo's own change for stories S2.1 to S2.3: `.vchange/35a8427...21825ef/arch.md` from `vchange report 35a8427...21825ef`.*

- Green = added. Red = removed (dashed arrow = removed import). Yellow = changed. Grey = unchanged neighbor.
- Each box is a component, with `name · N files +A −D`. There are no file boxes, so the arrows stay clear.
- Arrows are imports between components, at the head of the change.

![The side-by-side file diff of the same change](docs/files-diff.png)

*`files.html` of the same change: old on the left, new on the right, files grouped by component.*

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
| The diagram and a side-by-side file diff, as files | `vchange report` (add `--open` to open `files.html` in the browser) |
| `arch.md` in the `mo` Markdown viewer | `vchange report --mo` (`mo` must be on `PATH`) |
| A new report, and no old report folders | `vchange report --clean` |
| The side-by-side file diff in the browser | `vchange open` (same as `vchange report --open`) |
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

```mermaid
flowchart LR
  ...
```

| component | file | +/− |
|---|---|---|
| hosts | `skill/scripts/hosts.py` | +77 −0 |
~~~

- Line 1 is the summary. Agents read only this line. Every command prints it as line 1 (`report` and `open` print the `arch.md` path on line 2 and the `files.html` path on line 3, `--dry-run` prints the new body after it). `vchange diff | head -1` exits 0 with no error.
- `vchange diff`, `vchange pr` and `vchange mr` put a table of the changed files under the diagram. The biggest files (lines changed) come first, then the rows go by path. The table has max 50 rows, then `+K more files`. A PR body cannot hold the side-by-side diff.
- Ticket IDs (`E1`, `S1.2`, `T1.2.3`) come from the head branch name and the commit messages. If `tickets.md` exists at head, only IDs in it count. If not, an ID must have a dot (`S1.2`, not `S3`), because `S3`, `E2`, `T4` are common words. They connect the change to the stories in a [tickets-at-a-glance](https://github.com/itsnoobj/tickets-at-a-glance) `tickets.md`.
- GitHub and GitLab show the Mermaid block as a picture. No image host is necessary.

### The report folder

`vchange report RANGE` writes two files in `.vchange/<base7>...<head7>/` in the repo root:

- `arch.md`: the summary line, the legend, and the component diagram in a ```` ```mermaid ```` block. Open it in a Markdown viewer. `--mo` opens it in `mo`. vchange starts `mo` only with this flag. It starts `mo` in its own session, with no stdin.
- `files.html`: one self-contained page (no CDN, no JavaScript) with a GitHub-style split diff from `git diff -M -U3`. Old is on the left and new is on the right, with line numbers on both sides. A sticky table of contents links each component and file. A file with more than 2,000 diff lines starts collapsed: click its header to show it. If the file diffs are more than 1.5 MB, the page leaves out the biggest ones until the rest fits. A note at the top tells how many. Each file that is left out shows the `git diff` command for it.

vchange adds `.vchange/` to `.git/info/exclude` once, so `git status` stays clean. Two runs on the same range give byte-identical files.

Each new head makes a new folder, and old folders stay. `vchange report --clean` writes the report and then removes the other report folders (names `<base7>...<head7>`) in `.vchange/`. It prints the count on stderr. Without `--clean`, vchange removes nothing. To remove all reports, run `rm -rf .vchange`.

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
4. It makes a component graph for the base and one for the head, and compares them.
5. It writes Mermaid text, one node per component. The same input gives byte-identical output.
6. For `files.html`, it parses `git diff -M -U3` into hunks and writes the split view.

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
- One node per component: `name · N files +A −D` (binary files count 0 lines). A grey neighbor shows only its name. The files are in the table under the diagram and in `files.html`.
- Size budget: at most 50,000 chars of Mermaid and 499 edges (Mermaid's defaults). If the diagram is larger, vchange hides grey neighbors, then keeps only the biggest components. Line 1 says what was reduced.
- Node IDs are stable and never clash: `c_` plus a sha1 prefix of the component name.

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
- Layout: `skill/SKILL.md` (agent skill), `skill/scripts/vchange` (CLI), `gitio.py` (all git calls), `graph.py` (components, imports, graph diff), `change.py` (the change model), `to_mermaid.py` (diagram and file table), `udiff.py` (parse `git diff`), `to_html.py` (side-by-side diff page), `hosts.py` (PR/MR bodies).
- One test file per module in `tests/`. The tests make throwaway git repos and put a fake `gh` and `glab` on `PATH`.
- The plan is in [`tickets.md`](tickets.md).

</details>
