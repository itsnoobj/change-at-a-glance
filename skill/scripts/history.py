"""The history of a range: its first-parent commits grouped into changes."""
import change
import gitio

BY = ("ticket", "commit")


def group(commits, by="ticket", known=None, start=None):
    """Group [(sha, subject)] (oldest first) into changes.

    by="ticket": consecutive commits with the same leading ticket ID are one
    change; a commit with no leading ID is its own change. by="commit": one
    change per commit. known: the IDs of tickets.md (see change.lead_id).
    start: the commit before the first one ("from" of the first change).
    Each change: {"id", "title", "commits", "from", "to"}.
    """
    if by not in BY:
        raise ValueError(f"--by must be one of: {', '.join(BY)}")
    out = []
    for sha, subject in commits:
        tid = change.lead_id(subject, known)
        if by == "ticket" and tid and out and out[-1]["id"] == tid:
            out[-1]["commits"].append((sha, subject))
            out[-1]["to"] = sha
            continue
        out.append({"id": tid, "title": change.lead_title(subject, tid), "commits": [(sha, subject)],
                    "from": out[-1]["to"] if out else start, "to": sha})
    return out


def changes(spec, by="ticket", cwd=None):
    """(base commit, changes) of a range spec. The base is the merge base, as for diff."""
    base, head, three = gitio.parse_range(spec)
    base_rev = gitio.base_commit(base, head, three, cwd)
    commits = gitio.first_parents(base_rev, head, cwd)
    return base_rev, group(commits, by, change.known_ids(head, cwd), base_rev)
