import unittest
from html.parser import HTMLParser
from cockpit_ui import PAGE


class Shell(unittest.TestCase):
    def test_navigation(self):
        class Elements(HTMLParser):
            def handle_starttag(self, tag, attrs):
                values = dict(attrs)
                if "id" in values:
                    ids.append(values["id"])
                if tag == "a" and values.get("href", "").startswith("#"):
                    links.add(values["href"][1:])
        ids, links = [], set()
        Elements().feed(PAGE)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(links, set("dashboard developer workspaces agents models chat tasks findings statistics".split()))
        self.assertTrue(links.issubset(ids))

    def test_assets(self):
        for marker in ("/*THEME*/", "/*SHELL*/", "/*APP*/"):
            self.assertNotIn(marker, PAGE)
        for token in ("function route()", "function dashboard()", 'href="/docs"', 'id="sharedTheme"'):
            self.assertIn(token, PAGE)

    def test_scoped_panels_and_direct_urls(self):
        from cockpit_ui import standalone
        self.assertNotIn("<iframe", PAGE)
        for panel in ("developer", "workspaces", "models", "statistics",
                      "agents", "findings", "tasks"):
            self.assertIn(f'panelDefinitions["{panel}"]', PAGE)
            self.assertIn("<script>", standalone(panel))
            self.assertIn(f'id="{panel}"', PAGE)
