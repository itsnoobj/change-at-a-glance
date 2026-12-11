"""Components, import edges, and the diff of two component graphs."""

ROOT = "(root)"


def component(path):
    """Default component of a path: its first folder, or (root) for root files."""
    return path.split("/", 1)[0] if "/" in path else ROOT
