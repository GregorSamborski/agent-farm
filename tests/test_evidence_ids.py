import json,unittest
from unittest.mock import patch,Mock
from types import SimpleNamespace
import qa_lab as q,module_suite as m,foreman_control as fc
from test_module_queue import bundle
from test_foreman_control import Config

class Evidence(unittest.TestCase):
    def test_select(self):
        src="export const first=0;\nexport const second=1;"
        files=bundle(src)
        packet,raw=m.plan_sources(files,files,"",{})
        self.assertIn("B1",packet["baseline_ids"])
        self.assertEqual(m.baseline_evidence(m.BaselineReference(),"preserve",raw,files,files,"B1")["quote"],src)
        with self.assertRaises(ValueError):m.baseline_evidence(m.BaselineReference(),"change",raw,files,files,"B9")
        data=dict(modules=raw)
        d=q.DraftReview(decision="source_gap",reason="Contradicts the contract",evidence_id="S1")
        self.assertTrue(q.resolve_source_claim(d,data,files))
        self.assertEqual(d.quote,src)
        d.evidence_id="S99"
        self.assertFalse(q.resolve_source_claim(d,data,files))

    def test_handoff(self):
        b=Config(autonomy=True,delegation=True,manager="chief",manager_backup="",model="dev",reviewer="other",zero_budget=False)
        t=dict(task="Test",check="Actual behavior",foreman_rotations=[{},{}])
        state=dict(log=[],tickets=[t],workspace_checkpoint=dict(candidate=dict(body=dict(diff="fp",actor="dev"))))
        def generate(cfg,*args):
            return json.dumps(dict(target="review" if cfg.model=="other" else "invalid",reason="Check existing proof"))
        with patch.dict("sys.modules",developer=SimpleNamespace(generate=generate)),patch("delegation.available",side_effect=lambda b,s,models:list(filter(None,models))):
            row=fc.choose(b,state,t,"module:test",dict(failure="bad probe"),dict(review="Inspect"),Mock(),4,"dev")
        self.assertEqual(row["manager"],"other")
        self.assertEqual(len(t["foreman_decisions"]),1)
