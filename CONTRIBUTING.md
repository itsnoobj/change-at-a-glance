# Contributing

Thank you for your help. Keep changes small and easy to read.

## Principles

- **Simple over clever.** A new reader must understand a change in one pass.
- **Standard library only.** Python 3.10+. No `pip install` to run the tool (`coverage` is for tests only).
- **git is the source of truth.** vchange reads the repo. Reports are generated and can be deleted.
- **No LLM in the render path.** A script draws every diagram.
- **Same input, same output.** Two runs on the same range give byte-identical files.
- **A false edge is worse than a missing edge.** vchange does not guess imports.

## Repo map

```
install.sh                    symlinks the CLI and the skill (--uninstall to remove)
skill/SKILL.md                agent skill: how agents call vchange
skill/scripts/vchange         the CLI (diff, report, open, history, pr, mr)
skill/scripts/gitio.py        all git calls (one cat-file --batch process)
skill/scripts/graph.py        components, imports with names, graph diffs
skill/scripts/change.py       the change model (base vs head)
skill/scripts/history.py      first-parent commits grouped into changes
skill/scripts/to_mermaid.py   the two diagrams and the file table
skill/scripts/to_history.py   the history page
skill/scripts/hosts.py        PR / MR bodies (gh, glab)
arch.map                      this repo's own component map
tests/                        one test file per module
docs/img/                     screenshots for the README
```

## Dev setup

1. Clone the repo.
   `git clone https://github.com/itsnoobj/change-at-a-glance && cd change-at-a-glance`
2. Install the links. `./install.sh`
3. Run the tests. See [Tests](#tests).
4. Draw this repo's last change. `vchange diff HEAD~1..HEAD`

`install.sh` makes symlinks, so your edits take effect at once.

## How to extend

**Add an import language** (for example Go)
1. Add the parser in `skill/scripts/graph.py`. Resolve only to repo files.
2. Add a test in `tests/test_graph.py`, with a case that must give no edge.

**Add a host** (for example Bitbucket)
1. Add the read and write calls in `skill/scripts/hosts.py`. Change only the block between the markers.
2. Add a command in `skill/scripts/vchange`.
3. Add the command to the README and to `skill/SKILL.md`.

**Change a diagram**
1. Edit `skill/scripts/to_mermaid.py`.
2. Run `vchange report HEAD~3..HEAD --mo` and check the result in a Mermaid viewer.

## Tests

```
python3 -m unittest discover -s tests -v        # Python 3.10+, standard library only
pip install coverage                            # dev only
coverage run -m unittest discover -s tests && coverage report
```

- Each module has its own test file (`tests/test_<module>.py`).
- Each change needs a test. Coverage must stay at the `fail_under` level in `.coveragerc`.
- Tests make throwaway git repos. They put a fake `gh` and `glab` on `PATH`. They never use your real HOME or `mo`.
- For diagram changes, render the Mermaid block once. Add a screenshot to the PR.

## PR checklist

- [ ] Tests pass on your machine.
- [ ] No new dependencies.
- [ ] README and `skill/SKILL.md` match the new behavior.
- [ ] `vchange diff HEAD~1..HEAD` still renders on this repo.
- [ ] One topic per PR.

## Commit style

Use [Conventional Commits](https://www.conventionalcommits.org/):
`feat: add Go imports`, `fix: keep PR text outside the markers`, `docs: …`, `test: …`, `refactor: …`.

## Code of conduct

Be kind and respectful. Assume good intent.
