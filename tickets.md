# Tickets: visualize-change
Status: ⚪ todo · 🟡 in progress · 🟢 done · 🔴 blocked
Level:  🏔️ epic · 📘 story · ▫️ task

- [ ] 🏔️ ⚪ **E0 Decisions** — defaults chosen while the owner is away; change any of them on return
  > invariant: Python stdlib only · no LLM in the render path · deterministic output for the same base..head
  - [ ] 📘 ⚪ **S0.1 Output format: Mermaid** — text in PR/MR body, rendered natively by GitHub and GitLab, diffable, ~1 KB per diagram
    > not: PlantUML (needs Java/server), D2 (no native render in PRs), d3 (custom JS, heavy)
    > dod: owner agrees or picks another format
  - [ ] 📘 ⚪ **S0.2 Defaults for the 5 open questions** — GitHub first (gh) · Python + JS/TS imports · component = top folder, override in `arch.map` · local CLI first · MVP = stdout Mermaid
    > dod: owner agrees or changes a default
  - [ ] 📘 ⚪ **S0.3 Previous state = rebuild from base commit** — no snapshot storage; read files with `git show base:path`
    > dod: owner agrees

- [x] 🏔️ 🟢 **E1 Change diagram from base..head** — `vchange diff base..head` prints a color-coded Mermaid diagram
  > scope: files, components, import edges, graph diff, ticket IDs · not: PR upload (E2)
  > invariant: same input gives byte-identical output
  > dod: run on a real repo range; the Mermaid renders in `mo` with green/red/yellow nodes and `+N −M`
  - [x] 📘 🟢 **S1.1 Files grouped by component with +N −M** — numstat → subgraph per top folder, one node per file
    > dod: `vchange diff HEAD~3..HEAD` in a test repo prints valid Mermaid; each changed file shows `+N −M` under its folder
    - [x] ▫️ 🟢 T1.1.1 git numstat reader (handles renames, binary `-`)
    - [x] ▫️ 🟢 T1.1.2 path → component (top folder; root files → `(root)`)
    - [x] ▫️ 🟢 T1.1.3 Mermaid renderer with stable sort and safe IDs
  - [x] 📘 🟢 **S1.2 Architecture edges from imports at a revision** — component → component edges from Python `ast` and JS/TS import regex
    > dod: test repo with `a/` importing `b/` shows edge `a --> b`
    - [x] ▫️ 🟢 T1.2.1 list files and read content at a rev (`git ls-tree`, `git cat-file --batch`)
    - [x] ▫️ 🟢 T1.2.2 Python import resolver (ast, relative imports)
    - [x] ▫️ 🟢 T1.2.3 JS/TS import resolver (regex, relative paths, index files)
  - [x] 📘 🟢 **S1.3 Graph diff with colors** — added green, removed red, changed yellow, unchanged grey — blocked by: S1.2
    > dod: adding a component and a new import edge shows a green node and a green edge; deleting one shows red
    - [x] ▫️ 🟢 T1.3.1 diff two graphs (nodes + edges)
    - [x] ▫️ 🟢 T1.3.2 classDef + linkStyle colors, legend
  - [x] 📘 🟢 **S1.4 Component mapping in `arch.map`** — `component: glob, glob` lines override the top-folder default
    > dod: a test with `arch.map` groups `src/api/**` as `api` in the diagram
  - [x] 📘 🟢 **S1.5 Ticket IDs on the diagram** — read `S1.2` / `T1.2.3` from branch name and commit messages
    > dod: commit message "T1.1.1 add reader" shows `T1.1.1` in the summary line

- [ ] 🏔️ 🟡 **E2 Put it where it is seen** — diagram in the PR body and in a local HTML page
  > invariant: the tool replaces only its own block between markers; the rest of the PR body stays unchanged
  > dod: a real GitHub PR body shows the rendered diagram
  - [x] 📘 🟢 **S2.1 `vchange pr <N>` updates a GitHub PR body** — via `gh pr view/edit`, between `<!-- vchange:start/end -->` — blocked by: S1.3
    > dod: run twice on a PR; one block only, other text kept
  - [x] 📘 🟢 **S2.2 `vchange open` local HTML view** — one HTML file with mermaid.js, opens in the browser
    > dod: `vchange open main..HEAD` opens a page with the colored diagram
  - [x] 📘 🟢 **S2.3 GitLab MR support** — same as S2.1 with `glab mr update` — blocked by: S2.1
    > dod: unit test with a fake `glab` passes

- [x] 🏔️ 🟢 **E3 Package like the sister project** — skill, install, tests, CI, README
  > invariant: copy tickets-at-a-glance layout (`skill/SKILL.md`, `skill/scripts/`, `install.sh`, `tests/`)
  > dod: `install.sh` puts `vchange` on PATH; tests ≥ 90% line coverage; CI on Python 3.10 and 3.13
  - [x] 📘 🟢 **S3.1 Skill + install.sh** — agent reads only a 1-line summary
    > dod: `./install.sh` then `vchange --help` works; `--uninstall` removes it
  - [x] 📘 🟢 **S3.2 Tests and CI** — one test file per script, coverage ≥ 90%
    > dod: `python3 -m unittest` green; coverage report ≥ 90%
  - [x] 📘 🟢 **S3.3 Layered README with a real screenshot** — 10 s → 1 min → 5 min
    > dod: README shows a PNG of a rendered change diagram

- [x] 🏔️ 🟢 **E4 Devil's advocate review** — an independent agent attacks the design and the code; fix what is real
  > dod: findings listed in local notes; each one fixed or answered
  - [x] 📘 🟢 **S4.1 Review and fix** — correctness, token cost, determinism, big-repo speed — blocked by: S1.3
    > dod: local notes exists with a status per finding

- [x] 🏔️ 🟢 **E5 Split outputs: arch diagram and side-by-side file diff** — two files per range in their own folder
  > scope: `vchange report <range>` writes `.vchange/<base7>...<head7>/arch.md` + `files.html` · not: changes to `vchange pr` body format beyond using the new arch diagram
  > invariant: stdlib only · deterministic · line 1 of stdout is the summary
  > dod: on this repo, `vchange report 35a8427...21825ef` writes both files; arch.md renders in `mo` with component nodes only; files.html shows a GitHub-style split diff
  - [x] 📘 🟢 **S5.1 Component-only arch diagram** — one node per component, label `name · N files +A −D`, no file nodes
    > dod: arch.md for the E2 range has no file nodes; `hosts` is green, edge cli→hosts is green; renders with mmdc
  - [x] 📘 🟢 **S5.2 Side-by-side file diff page** — parse `git diff -M` hunks; old left, new right; red/green lines; per-file `+N −M` headers grouped by component
    > dod: files.html for the E2 range shows `hosts.py` all green on the right and `to_mermaid.py` with one red and one green line side by side
  - [x] 📘 🟢 **S5.3 `vchange report` writes the folder** — `.vchange/` is git-excluded via `.git/info/exclude`; prints summary + 2 paths
    > dod: running twice gives byte-identical files; `git status` stays clean
  - [x] 📘 🟢 **S5.4 Devil's advocate pass on E5** — independent review; findings appended to local notes
    > dod: each new finding fixed or answered — blocked by: S5.3

- [x] 🏔️ 🟢 **E6 History: architecture + files for each change** — one Markdown page, one section per change, each compared to the change before it
  > scope: `vchange history <range> [--by ticket|commit]` writes `.vchange/history.md` · not: line-level code diff (owner: "files is enough")
  > invariant: stdlib only · Markdown + Mermaid only (no custom HTML) · deterministic
  > dod: `vchange history f2da993...HEAD` on this repo writes history.md; `mo` shows one section per story with a colored arch diagram and a file table
  - [x] 📘 🟢 **S6.1 Group commits into changes** — by first ticket ID in the subject (consecutive commits merge); no ID → own section; `--by commit` → one per commit
    > dod: this repo gives sections S1.1 … S5.4 in order, plus "Plan" commits as their own sections
  - [x] 📘 🟢 **S6.2 history.md renderer** — per section: heading, compared-to line, summary, Mermaid arch diff, file table
    > dod: each section's diagram compares its last commit with the previous section's last commit; renders with mmdc
  - [x] 📘 🟢 **S6.3 Remove the line-level diff page** — `files.html` and `udiff.py` go; `report` writes `arch.md` with the file table
    > dod: no `files.html` written; tests ≥ 90% coverage; README and SKILL.md updated

- [x] 🏔️ 🟢 **E7 Clear flow diagrams** — owner: component diagram is unclear; files must show how they import each other
  > scope: cleaner component diagram + new file-level flow diagram per change · not: line-level code diff
  > invariant: stdlib only · Markdown + Mermaid · deterministic · each diagram renders with mmdc
  > dod: for S2.1 on this repo, the page shows `cli/vchange → hosts.py` as a green edge labelled with the imported names, and the component diagram has no isolated boxes
  - [x] 📘 🟢 **S7.1 Cleaner component diagram** — top-down layout, hide components with no edge (list them in one line under the diagram), edge label = number of file imports
    > dod: S2.1 diagram has no `(root)` or `tests` box; the line under it names them with their +/−
  - [x] 📘 🟢 **S7.2 File flow diagram** — changed files + their direct import neighbours (grey), grouped by component; edges = file imports labelled with imported names; added edges green, removed red dashed
    > dod: S2.1 shows `vchange → hosts.py` green with its imported names; unchanged neighbours grey; renders with mmdc
  - [x] 📘 🟢 **S7.3 Use both diagrams in history, report, diff and pr** — section order: component diagram, file flow, file table
    > dod: history.md for this repo renders all blocks with mmdc; PR body stays under the size budget
  - [x] 📘 🟢 **S7.4 Devil's advocate pass on E7** — independent review; fix what is real — blocked by: S7.3
    > dod: findings appended to local notes, each fixed or answered

- [x] 🏔️ 🟢 **E8 Publish as change-at-a-glance** — public GitHub repo, skill easy to call, same shape as tickets-at-a-glance
  > scope: repo prep, install, push, CI green · not: new features
  > invariant: no private paths or secrets in the repo · CLI stays `vchange`
  > dod: https://github.com/itsnoobj/change-at-a-glance is public, CI green, `/vchange` works in Claude Code after `install.sh`
  - [x] 📘 🟢 **S8.1 Repo prep** — MIT LICENSE, README with copy-prompt install, CONTRIBUTING, no private paths, stray files removed
    > dod: `grep -r "/[U]sers/" .` finds nothing outside .git; README top shows one command + picture
  - [x] 📘 🟢 **S8.2 Skill is easy to call** — skill `vchange` with clear triggers; `install.sh` for Claude Code, Codex, Kiro
    > dod: after `./install.sh`, `vchange --help` works and the skill shows in Claude Code
  - [x] 📘 🟢 **S8.3 Push and CI** — create the public repo, push main over HTTPS, CI green, topics + description set — blocked by: S8.1
    > dod: GitHub Actions run on main is green

- [x] 🏔️ 🟢 **E9 C4-style architecture diagram** — boxes with role + type + responsibility, verbs on arrows, externals; change colors on top
  > scope: model in `arch.map` (written once by an agent), deterministic render, PR body without file table · not: LLM calls inside vchange
  > invariant: render = 0 LLM tokens · no model → today's import diagram · stdlib only · deterministic · readable in dark mode
  > dod: on this repo, the S2.1 section looks like the approved mockup (dev → CLI → … → GitHub/GitLab, green "NEW: publishes diagram"); PR #1 body has no file table
  - [x] 📘 🟢 **S9.1 Model format in arch.map** — `person`/`external`/`component`/`edge`/`system` lines; old `name: globs` lines still work
    > dod: parser test for every line type; this repo's arch.map has the model
  - [x] 📘 🟢 **S9.2 C4-style render with change overlay** — component box = name, [type], description, +N −M; edge labels from the model; NEW/removed marks
    > dod: S2.1 diagram renders with mmdc in light and dark; matches the mockup
  - [x] 📘 🟢 **S9.3 Drift warnings + `vchange model --context`** — summary says `model: N unmapped files · M edges without a label`; `--context` prints a compact dump (≤ 2k tokens) for an agent to write or update the model
    > dod: a new folder in a test repo gives the warning; `--context` output on this repo is under 8,000 chars
  - [x] 📘 🟢 **S9.4 PR body: summary + C4 diagram + file flow in details, no file table** — skill tells the agent when to update the model
    > dod: `vchange pr 1` updates PR #1; the body has no `| component | file |` table
  - [x] 📘 🟢 **S9.5 Devil's advocate pass on E9** — independent review; fix what is real (16 findings: 5 med, 9 low, 2 ok; 8 fixed) — blocked by: S9.4
    > dod: findings in local notes; each fixed or answered
  - [x] 📘 🟢 **S9.6 Diagrams stay readable on big changes** — max 3 grey neighbours per changed file, the rest grouped per component (`<component> · K files`, edge `+K`); a rank with more than 8 nodes switches the diagram to `flowchart LR`; every block starts with `useMaxWidth: false`; same guard for the component/C4 diagram
    > dod: a test repo with 1 hub file that 40 files import and 5 changed files renders with mmdc, and the PNG text is readable at 100% zoom
