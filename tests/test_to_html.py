"""Tests for to_html.py."""
import unittest

import to_html


class Page(unittest.TestCase):
    def test_render(self):
        f = {"path": "a/<x>.py", "old": "a/<x>.py", "added": 1, "deleted": 0,
             "component": "<x>", "status": "added"}
        ch = {"range": "m..h", "files": [f], "components": {"<x>": [f]}, "tickets": ["S1.2"],
              "diff": {"nodes": {"<x>": "added"}, "edges": {}}}
        page = to_html.render(ch)
        self.assertTrue(page.startswith("<!DOCTYPE html>"))
        self.assertIn('<script type="module">', page)
        self.assertIn(to_html.MERMAID_JS, page)
        self.assertIn("<title>vchange m..h</title>", page)
        self.assertIn("Tickets: S1.2", page)
        self.assertIn('<pre class="mermaid">\nflowchart LR\n', page)
        self.assertIn("#lt;x#gt;", page)  # the label escape, not raw HTML
        self.assertNotIn("<x>", page)
        self.assertEqual(page, to_html.render(ch))


if __name__ == "__main__":
    unittest.main()
