import os
os.environ.setdefault("TEST_DB","sqlite://")
from unittest import TestCase
from unittest.mock import patch
from pathlib import Path
from copy import deepcopy
import tempfile,json
import context_pack as cp
import experiments


class Context(TestCase):
    def test_old_relevant_lesson(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            content=cp.LESSONS+"\n## Ice tower damage\nslow ice correctly\n"+("\n## Other\n"+"x"*850)*6
            path=root/"LESSONS.md"
            path.write_text(content)
            result=cp.memory(root,"","fix ice tower",{},8192,True)
            self.assertTrue(result["lessons"].startswith("## Ice tower"))
            self.assertEqual(path.read_text(),content)
            self.assertNotIn("lessons",cp.memory(root,"","ice",{},8192,False))

    def test_duplicate_map(self):
        memo="# Agent Farm project memory v1\nEntry: game.html\n## Accepted changes\n- repair tower\n- repair tower\n"+cp.SEPARATOR+"\n- a.js -> b.js\n- c.css"
        result=cp.memory(Path("."),memo,"tower",dict(repo_map=[dict(file="a.js")]),8192,False)
        self.assertNotIn("a.js ->",result["project_memory"])
        self.assertIn("c.css",result["project_memory"])
        self.assertEqual(result["project_memory"].count("repair tower"),1)

    def test_locked_fields(self):
        core=dict(task="tower",check="ice slows enemies",snippets=[dict(path="a.js",text="x"*14000)],
                  visible_ranges=[dict(path="a.js",first=1,last=42)],locked=["index.html"],
                  acceptance_tests=[dict(name="game")],implementation_directive={"priority":"P0"},
                  correction=["keep full interval"],original_brief="protect the existing HUD")
        data=dict(core,error_trace="z"*5000,lessons="z"*3000,advisory_architecture={"old":"x"*1500})
        original=deepcopy(data)
        state={}
        result=cp.pack(data,"ws_lines",8192,4096,"instructions",state)
        self.assertEqual(data,original)
        for k,v in core.items():self.assertEqual(result[k],v)
        stats=state["context_stats"]["ws_lines"]
        self.assertLess(stats["sent_bytes"],stats["before_bytes"])
        self.assertEqual(stats["over_target"],1)

    def test_dedup(self):
        entry=dict(tool="search",result=dict(matches=[dict(path="a",line=1,text="x")]))
        data=dict(observations=[entry,deepcopy(entry)],feedback=["repeat","repeat"])
        result=cp.pack(data,"ws_tool",65536,0,"",{})
        self.assertEqual(result["observations"][0]["result"]["matches"],[])
        self.assertEqual(result["observations"][1],entry)
        self.assertEqual(result["feedback"],["repeat"])
        self.assertIs(cp.pack(data,"qa_plan",8192,0,"",{}),data)

    def test_variants(self):
        state=dict(log=[])
        local=dict(log=[],context_stats=dict(ws_edit=dict(calls=1,sent_bytes=23)))
        for _ in range(2):experiments.merge(state,local)
        self.assertEqual(state["context_stats"]["ws_edit"]["sent_bytes"],46)

    def test_wire_payload(self):
        import developer as d
        cfg=d.Brief(name="test",prompt="tower",model="model",workspace="a",adaptive=False)
        state=dict(log=[])
        token=d.call_state.set(state)
        class Stop(Exception):pass
        try:
            with patch("recovery.request",side_effect=Stop) as request:
                with self.assertRaises(Stop):
                    d._generate(cfg,"write",dict(task="tower",check="test",feedback=["error","error"]),"ws_edit")
            text=request.call_args.args[1]["messages"][1]["content"]
            self.assertEqual(json.loads(text)["feedback"],["error"])
            self.assertEqual(state["context_stats"]["ws_edit"]["sent_bytes"],len(text.encode()))
        finally:d.call_state.reset(token)
