import os
os.environ.setdefault("TEST_DB","sqlite://")
import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import repo_map as rm
import workspace_build as wb


class Graph(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root=Path(td.name)
        self.index=rm.Index()

    def write(self,path,src):
        f=self.root/path
        f.parent.mkdir(parents=True,exist_ok=True)
        f.write_text(src)

    def scan(self,head="a",goal="draw tower"):
        return wb.inventory(self.root,wb.ws.tree(self.root),goal,self.index,head)

    def test_js(self):
        self.write("src/main.js","import { drawTower } from './render.js'; drawTower();")
        self.write("src/render.js","export const drawTower=()=>42;")
        self.write("unrelated.js","export function other() {}")
        data=self.scan()
        self.assertEqual(self.index.imports["src/main.js"],{"src/render.js"})
        self.assertIn("src/main.js",self.index.callers["src/render.js"])
        self.assertEqual(data["paths"][:2],["src/render.js","src/main.js"])
        self.assertIn("drawTower:1",str(data))

    def test_python(self):
        self.write("pkg/view.py","from . import stuff\nfrom .game import shoot\nshoot()")
        self.write("pkg/stuff.py","class Bar: pass")
        self.write("pkg/game.py","def shoot():pass")
        self.scan()
        self.assertEqual(self.index.imports["pkg/view.py"],{"pkg/stuff.py","pkg/game.py"})

    def test_typescript(self):
        self.write("App.tsx","import { Button } from './Button.js'; export function App(){return <Button/>}")
        self.write("Button.ts","export function Button():number{return 1}")
        self.write("test.jsx","const Demo=()=> <App/>")
        self.scan()
        self.assertIn("Button.ts",self.index.imports["App.tsx"])
        self.assertIn(("Demo",1),self.index.symbols["test.jsx"])
        self.assertIn("App.tsx",self.index.callers["Button.ts"])

    def test_cache(self):
        self.write("a.py","a=1")
        self.write("b.py","b=1")
        self.scan()
        with patch.object(rm,"extract",wraps=rm.extract) as parse:
            self.scan(goal="other")
            parse.assert_not_called()
            self.write("b.py","b=2")
            self.scan("b")
            self.assertEqual(parse.call_count,1)
            self.assertEqual(self.index.stats["reused"],1)
            (self.root/"a.py").unlink()
            self.scan("c")
            self.assertNotIn("a.py",self.index.symbols)

    def test_exclusion(self):
        self.write("secrets/private.js","function neverShow(){}")
        self.write("a.py","x=1")
        self.write("big.ts","a"*300001)
        data=self.scan()
        self.assertNotIn("secrets",str(data))
        self.assertEqual(self.index.stats["indexed"],1)
        self.assertEqual(self.index.stats["skipped"],1)

    def test_fallback(self):
        self.write("a.py","x=1")
        with patch.object(rm,"parsers",side_effect=ImportError):
            data=self.scan()
        self.assertEqual(data,dict(paths=["a.py"],omitted=0))
        self.assertIn("fallback",self.index.stats)

    def test_budget_and_partial(self):
        self.write("broken.py","def ???")
        for i in range(40):
            self.write(f"m{i}.js","\n".join(f"function handler{x}(){{}}" for x in range(10)))
        data=self.scan()
        self.assertLessEqual(len(json.dumps(data["repo_map"])),3200)
        self.assertEqual(self.index.stats["partial"],1)
