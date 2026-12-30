from tests.legacy import test_manager as tm
from tests.legacy import test_workspace_build as w
import review_guard as guard

cite=dict(path="game.py",quote="x=1")
class Evidence(tm.TestCase):
    setUp=w.Builds.setUp
    job=w.Builds.job
    start=w.Builds.start
    history=w.Builds.history

    def dispute(self,decision):
        self.brief.update(manager="boss",reviewer="review",diagnostician="backup",evidence_review=True)
        def reply(x):return tm.output(dict(decision=x,reason="verified assignment",evidence=[cite]))
        return self.job([tm.plan(tm.ticket("Build")),w.EMPTY,w.edit(("game.py","","x=1")),
            tm.output(dict(summary="check",suggestions=[],findings=[dict(cite,defect="missing value")])),
            tm.decision("accept"),reply("challenge"),reply(decision),
            tm.output(dict(decision="pass",reason="confirmed"))])

    def test_dismiss(self):
        r=self.dispute("dismiss")
        self.assertEqual(r["status"],"done",str(r)[-1300:])
        self.assertEqual((self.root/"game.py").read_text(),"x=1")

    def test_uphold(self):
        r=self.dispute("uphold")
        self.assertIn("Arbiter backup · uphold",str(r))
        self.assertFalse((self.root/"game.py").exists())

    def test_bad_quote(self):
        self.assertFalse(guard.valid([guard.Citation(**cite)],{"game.py":"x=2"}))

    def test_weak(self):
        b=tm.developer.Brief(**self.brief)
        state=dict(log=[],qa_cases=[dict(name="Game stops",steps=[dict(action="visible",selector="#status")])],qa_results=[dict(name="Game stops",status="PASS")])
        with tm.patch.object(tm.developer,"generate",return_value=tm.output(dict(checks=[dict(proven=False,reason="No state transition")]))):
            self.assertTrue(guard.audit(b,state,lambda *a:None))
        self.assertEqual(state["qa_results"][0]["status"],"UNVERIFIED")

    def test_partial(self):
        (self.root/"main.js").write_text("a"*25000)
        view=w.wb.source_view(self.root,["main.js"])
        src=guard.enrich(self.root,view,["main.js"],16384)
        self.assertIn("main.js",view["omitted"])
        self.assertTrue(view["excerpts"]["main.js"])
        self.assertEqual(len(src["main.js"]),25000)

    def test_conflict(self):
        b=tm.developer.Brief(**self.brief).model_copy(update=dict(diagnostician="dev"))
        with tm.patch.object(tm.developer,"generate",return_value=tm.output(dict(decision="challenge",reason="assignment exists",evidence=[cite]))):
            with self.assertRaisesRegex(InterruptedError,"distinct"):
                guard.resolve(b,b,{},{"game.py":"x=1"},dict(log=[]),lambda *a:None)
