import unittest
from unittest.mock import Mock,patch
import candidate_validation as v


class Validation(unittest.TestCase):
    def test_parser(self):
        v.check_scripts({"a.js":"export const a=1","b.mjs":"import x from './missing.js'",
                         "c.cjs":"module.exports=1","d.js":"throw Error('must never run')"})
        for source in ("ing rebuilds the initial state", "const a = ;", "let last;let last;", "if ("):
            with self.assertRaises(v.InvalidJavaScript):
                v.check_scripts({"src/main.js":source})

    def test_missing_node(self):
        with patch("subprocess.run",side_effect=FileNotFoundError),self.assertRaises(v.ParserUnavailable):
            v.check_scripts({"a.js":"1"})

    def test_rollback(self):
        s=dict(log=[],workspace_checkpoint=dict(head="a",candidate={}),commits=["a"])
        t=dict(repair_pending={"action":"edit"},qa_candidate_plan="kept")
        for i in range(1,4):
            self.assertEqual(v.rollback(s,t,"a","bad syntax"),i)
        self.assertNotIn("candidate",s["workspace_checkpoint"])
        self.assertNotIn("repair_pending",t)
        self.assertEqual(t["qa_candidate_plan"],"kept")
        self.assertEqual(s["commits"],["a"])
        self.assertEqual(v.rollback(s,t,"b","bad syntax"),1)

    def test_probe_once(self):
        t=dict(qa_candidate_plan="a",task="check",check="click")
        cases=[dict(name="A",steps=[dict(action="visible",selector="#a")])]
        baseline=Mock()
        baseline.before.return_value=[dict(status="PASS")]
        self.assertTrue(v.probe(dict(log=[]),t,"head",cases,baseline))
        self.assertFalse(v.probe(dict(log=[]),t,"head",cases,baseline))
        baseline.before.assert_called_once()
        for status in ("FAIL","UNVERIFIED"):
            baseline.before.return_value=[dict(status=status)]
            self.assertFalse(v.probe(dict(log=[]),t,status,cases,baseline))
        t["operator_qa"]=True
        self.assertFalse(v.probe(dict(log=[]),t,"other",cases,baseline))
