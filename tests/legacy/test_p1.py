import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
from automatic_qa import Item
import edit_context as ec
import qa_scope as scope
import qa_css
from ticket_qa import Blocked, select


class Selectors(unittest.TestCase):
    def test_roundtrip(self):
        for raw,expected in [("css= #bar>button[data-tower='ice']", '#bar > button[data-tower="ice"]'),
                             ('  button   .child ', 'button .child'),
                             ('[data-tower=rapid]', '[data-tower="rapid"]'),
                             ('[aria-label="Ice Tower"]','[aria-label="Ice Tower"]')]:
            c=Item(action="click",selector=raw)
            self.assertEqual(c.selector,expected)
            self.assertEqual(qa_css.normalize(c.selector),expected)

    def test_reject(self):
        for s in ("div,button","button:has(*)","a >> text=abc","[href*=x]",">div","button >","div[bad]",''):
            with self.assertRaises(ValueError):Item(action="click",selector=s)

    def test_wait(self):
        self.assertEqual(Item(action="wait",value="1.5s").value,"1500")


class Scope(unittest.TestCase):
    def setUp(self):
        self.tasks=[dict(task="Tower logic",check="ice slows enemies"),dict(task="Tower colors",check="distinct")]
        self.b=NS(qa_model="qa",model_copy=lambda **k:None)
        self.s=dict(log=[],qa_previous=1)
        self.cases=[dict(name="Saved",steps=[]),dict(name="[T2] Ice",steps=[dict(action="text",selector="#speed")]),
                    dict(name="Game Over overlay visibility",steps=[dict(action="visible",selector="#restart")])]
    def run_plan(self,ids):
        answer=dict(matches=[dict(case=i,ticket=1,reason="example",evidence="partial") for i in ids])
        with patch.dict("sys.modules",developer=NS(generate=lambda *a:json.dumps(answer))):
            scope.preflight(self.b,self.s,self.tasks,self.cases,lambda *a:None)
    def test_scope(self):
        self.run_plan([2,1])
        self.assertEqual([x["name"] for x in self.cases],["Saved","[T2] Ice"])
        self.assertEqual(select(self.s,self.cases,self.tasks[0]),self.cases[1:])
        self.assertEqual([t["qa_gap"] for t in self.tasks],["partial","missing"])
        self.assertEqual(len(self.s["qa_unrelated"]),1)
    def test_malformed(self):
        with self.assertRaises(Blocked):self.run_plan([1,1])
        self.assertEqual(len(self.cases),3)
    def test_empty(self):
        self.cases.clear()
        self.s["qa_previous"]=0
        self.run_plan([])
        self.assertTrue(all(t["qa_gap"]=="missing" for t in self.tasks))


class Editing(unittest.TestCase):
    def test_calls(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"render.js").write_text("class R {\n draw(game) {\n  paint();\n }\n}")
            (root/"main.js").write_text("function frame(){\n renderer.draw(game);\n}\nfunction drawTowers() {}")
            result=ec.impact(root,["render.js","main.js"],lambda r,p:r/p,diff="+++ new/render.js\n@@ -3 +3 @@\n-paint();\n+paintNew();")
            self.assertEqual(result["total"],2)
            self.assertIn(("draw","main.js",2,"frame","renderer.draw(game);"),result["references"])
    def test_python(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"app.py").write_text("def f():\n    pass\nf()")
            r=ec.impact(root,["app.py"],lambda r,p:r/p,[dict(path="app.py",text="def f():")])
            self.assertEqual(r["total"],1)
    def test_range(self):
        t={}
        reason=ec.range_reason(NS(path="x.js",first=3,last=20),[dict(first=1,last=4),dict(first=10,last=14)])
        self.assertIn("1-4, 10-14",reason)
        self.assertEqual(ec.range_failure(t,"A/B: "+reason),1)
        self.assertEqual(ec.range_failure(t,"syntax"),0)
        self.assertEqual(ec.range_failure(t,"Invalid line edit: "+reason),2)
