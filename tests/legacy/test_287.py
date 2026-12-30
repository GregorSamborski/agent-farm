import importlib.util
import json
import os
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch,MagicMock
import loop_guard as g


class Guard(TestCase):
    def setUp(self):
        env=patch.dict(os.environ,{k:"" for k in os.environ if k.startswith("FARM_LOOP_")})
        env.start()
        self.addCleanup(env.stop)
        self.t={}

    def observe(self,error,diff="",head="abc",passes=None,suite="suite"):
        evidence=None
        if passes is not None:
            evidence=dict(head=head,suite=suite,checks=[dict(after="PASS" if x else "FAIL") for x in passes])
        return g.observe(self.t,head,"one",error,diff,evidence,g.limits())

    def test_normalization_and_checkpoint(self):
        actions=[]
        for i in range(5):
            self.t=json.loads(json.dumps(self.t))
            actions.append(self.observe(f"Error on line {i} after {i}ms",str(i)))
        self.assertEqual(actions,["","STRATEGY","SWITCH","","REPLAN"])

    def test_abab(self):
        for i in range(4):action=self.observe(str(i%2),str(i))
        self.assertEqual(action,"ABAB")

    def test_patch_cycle(self):
        for i in range(4):action=self.observe(str(i),str(i%2))
        self.assertEqual(action,"ABAB")

    def test_identical_patch(self):
        for i in range(3):action=self.observe(str(i),"same change")
        self.assertEqual(action,"SWITCH")
        self.assertEqual(self.observe("new","same change","next"),"")

    def test_improvement(self):
        self.observe("bad",passes=[0,0])
        self.observe("bad",passes=[0,0])
        self.assertEqual(self.observe("bad",passes=[1,0]),"")
        self.assertTrue(self.t["loop_guard"]["improved"])
        self.assertEqual(self.observe("bad",passes=[0,1]),"STRATEGY")
        self.assertEqual(self.observe("bad",passes=[1,1],suite="revised"),"SWITCH")

    def test_eligible_only(self):
        self.assertEqual(g.switch("a",["a","b","c"],[dict(actor="b")]),"c")
        self.assertIsNone(g.switch("a",["a"],[]))

    def test_config(self):
        with patch.dict(os.environ,FARM_LOOP_STALL="1",FARM_LOOP_STRATEGY="4",FARM_LOOP_SWITCH="bad"):
            self.assertEqual(g.limits(),dict(strategy=4,switch=5,stall=6,unchanged=3))

    def test_worker(self):
        dev=MagicMock()
        dev.slot.return_value="model"
        calls=[]
        def generate(writer,msg,data,plan):
            if plan=="ws_read":return '{"reads":[{"path":"file.py"}]}'
            calls.append((writer.model,plan))
            raise ValueError("Rejected implementation")
        dev.generate.side_effect=generate
        cfg=MagicMock(model="one",alternate="two",third="",specialize=False,smart_route=False,
                      automatic_qa=False,autonomy=False,adaptive=False,minutes=60,repairs=10,
                      experiment="off",workspace="w",tool_rounds=0,lock_html=False)
        cfg.model_copy.side_effect=lambda update:MagicMock(model=update["model"])
        task=dict(status="active",kind="IMPLEMENT",task="colors",check="distinct",owner="one",tries=0)
        state=dict(_worker_resume=True,workspace_head="abc",log=[],tickets=[task],completed=[],commits=[])
        spec=importlib.util.spec_from_file_location("loop_test",(Path(__file__).resolve().parents[2] / "workspace_build.py"))
        worker=importlib.util.module_from_spec(spec)
        with tempfile.TemporaryDirectory() as tmp,patch.dict("sys.modules",jobs=MagicMock(),developer=dev,farm_stats=MagicMock()):
            spec.loader.exec_module(worker)
            root=Path(tmp)/"source"
            root.mkdir()
            (root/"file.py").write_text("print(1)")
            worker.running=MagicMock()
            worker.baseline=MagicMock(return_value=(root,worker.ws.tree(root),"abc"))
            worker.source_view=MagicMock(return_value=dict(entry=None))
            with patch.object(worker.ws,"ROOT",Path(tmp)),patch("adaptive.record"):
                result,retry=worker._pass("key",cfg,2,state)
            self.assertIn("REPLAN",state["pause_reason"],state.get("pause_reason"))
            self.assertTrue(retry)
            self.assertEqual(len(calls),5)
            self.assertEqual(calls[2][1],"ws_lines")
            self.assertNotEqual(calls[2][0],calls[3][0])
            self.assertEqual(len([s for s in state["log"] if "reused 1" in s]),4)
            self.assertEqual(state["commits"],[])
            self.assertEqual((root/"file.py").read_text(),"print(1)")
