"""Render the change model as one HTML page (mermaid.js from a CDN)."""
import html

import change
import to_mermaid

MERMAID_JS = "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs"

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
  body {{ font: 14px/1.5 system-ui, sans-serif; margin: 0; padding: 16px 24px; color: #111827; }}
  .summary {{ font-weight: 600; margin: 0; }}
  .legend {{ color: #6b7280; margin: 4px 0 16px; }}
  .diagram {{ max-width: 100%; overflow: auto; }}
  pre.mermaid {{ margin: 0; }}
</style>
</head>
<body>
<p class="summary">{summary}</p>
<p class="legend">{legend}</p>
<div class="diagram"><pre class="mermaid">
{diagram}</pre></div>
<script type="module">
import mermaid from "{js}";
mermaid.initialize({{ startOnLoad: true, securityLevel: "strict" }});
</script>
</body>
</html>
"""


def render(ch):
    """The full HTML page for a change model."""
    diagram = to_mermaid.fit(ch)
    lines = change.summary(ch)
    return PAGE.format(title=html.escape(f"vchange {ch['range']}"),
                       summary=html.escape(lines[0]), legend=html.escape(lines[1]),
                       diagram=html.escape(diagram, quote=False), js=MERMAID_JS)
