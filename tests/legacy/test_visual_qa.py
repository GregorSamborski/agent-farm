import os,unittest,base64,json
from unittest.mock import patch
from tests.legacy import test_workspace_web
import developer as d,visual_qa as v

class Visual(unittest.TestCase):
    def setUp(self):
        self.b=d.Brief(name="test",prompt="Verify movement",model="vision",visual_qa=True,automatic_qa=True)
        self.state=dict(log=[],qa_skipped=[dict(name="motion",detail="Manual verification required",evidence_route="visual")])
        self.bundle={"index.html":dict(mime="text/html",data=base64.b64encode(b'<canvas id="game" onclick="this.style.backgroundColor = &quot;red&quot;"></canvas>').decode())}
    def inspect(self):
        return v.inspect(self.b,self.state,dict(task="motion"),self.bundle,"index.html",dict(image="first"),lambda *a:None)
    def test_missing(self):
        with patch.object(v,"choose",side_effect=ValueError("No vision")):
            self.inspect()
            self.assertTrue(self.state["qa_skipped"])
    def test_evidence(self):
        for second,ids,ok in [("a",[1,2],False),("b",[1,3],False),("b",[1,2],True)]:
            v.reset(self.state)
            frames=[dict(image="a"),dict(image=second)]
            report=dict(qa_results=[dict(status="CAPTURED",frames=frames)])
            answer=json.dumps(dict(findings=[dict(target=0,status="PASS",frames=ids,observation="appearance",covers_target=True,evidence="moved right")]))
            with patch.object(v,"choose",return_value=("model","vision")),patch.object(d,"check",return_value=report),patch.object(d,"generate",side_effect=['{"steps":[{"action":"wait","value":"500"}]}',answer]):
                self.inspect()
                self.assertEqual(not self.state["qa_skipped"],ok,self.state)
    def test_payload(self):
        with patch.object(d,"resolve_think",return_value=(None,None)),patch("recovery.request") as request:
            request.return_value.json.return_value={"message":{"content":"{}"}}
            d._generate(self.b,"check",dict(_images=["abc"]),"visual_review")
            msg=request.call_args.args[1]["messages"][1]
            self.assertEqual(msg["images"],["abc"])
            self.assertNotIn("abc",msg["content"])
    @unittest.skipUnless(os.getenv("CHROMIUM_BIN"),"Requires Chromium")
    def test_capture(self):
        import renderer
        from playwright.sync_api import sync_playwright
        case=dict(visual=True,steps=[dict(action="click",selector="#game",x=5,y=5),dict(action="wait",value="100")])
        with sync_playwright() as pw:
            result=renderer.test_project(pw,self.bundle,entry="index.html",cases=[case])
        self.assertFalse(result["issues"])
        row=result["qa_results"][0]
        self.assertEqual(row["status"],"CAPTURED",row["detail"])
        self.assertEqual(len(row["frames"]),3)
        self.assertTrue(row["frames"][1]["changed"])
