"""Run the actual resume branch up to the first read of the staged project."""
import importlib.util
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch,MagicMock
import tempfile


class Resume(TestCase):
    def resume(self,cases):
        task=dict(status="active",kind="IMPLEMENT",task="colors",check="distinct",owner="model",tries=2)
        state=dict(_worker_resume=True,workspace_head="abc",log=[],tickets=[task],completed=["logic"],
                   commits=[dict(id="abc")],worker_suite_ready=True,qa_cases=cases,qa_coverage=[],
                   visual_original=[{"name":"manual"}],visual_results=["stale"],qa_results=["stale"])
        cfg=MagicMock(model="model",alternate="",third="",specialize=False,smart_route=False,
                      automatic_qa=True,autonomy=False,adaptive=False,minutes=60,repairs=1,workspace="w")
        dev=MagicMock()
        dev.slot.return_value="model"
        spec=importlib.util.spec_from_file_location("resume_test",(Path(__file__).resolve().parents[2] / "workspace_build.py"))
        worker=importlib.util.module_from_spec(spec)
        with tempfile.TemporaryDirectory() as tmp,patch.dict("sys.modules",jobs=MagicMock(),developer=dev,farm_stats=MagicMock()):
            spec.loader.exec_module(worker)
            root=Path(tmp)/"source"
            root.mkdir()
            worker.running=MagicMock()
            worker.baseline=MagicMock(return_value=(root,dict(entries=[]),"abc"))
            worker.source_view=MagicMock(side_effect=worker.qa_scope.tq.Blocked("candidate read reached"))
            with patch.object(worker.ws,"ROOT",Path(tmp)):
                result,retry=worker._pass("key",cfg,2,state)
            self.assertFalse(retry)
            self.assertEqual(result["status"],"paused")
        return state

    def test_interrupted_qa(self):
        for cases in ([],[dict(name="check",steps=[dict(action="visible",selector="#game")])]):
            s=self.resume(cases)
            self.assertEqual(s["pause_reason"],"candidate read reached")
            self.assertEqual(s["commits"],[dict(id="abc")])
            self.assertEqual(s["completed"],["logic"])
            self.assertEqual(s["tickets"][0]["tries"],3)
            self.assertEqual(s["qa_skipped"],[dict(name="manual")])
            self.assertNotIn("qa_results",s)
            self.assertNotIn("visual_results",s)

    def test_corrupt(self):
        for bad in (None,[{"name":"broken"}]):
            s=self.resume(bad)
            self.assertIn("saved browser suite",s["pause_reason"])
            self.assertEqual(s["tickets"][0]["tries"],2)
