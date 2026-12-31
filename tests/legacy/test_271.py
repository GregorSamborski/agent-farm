from tests.legacy import test_workspace_build as w
from tests.legacy.test_workspace_build import tm
from tests.legacy import test_automatic_qa as q
import qa_guard as g
from copy import deepcopy

class Timing(tm.TestCase):
    setUp=w.Builds.setUp
    job=w.Builds.job
    start=w.Builds.start
    history=w.Builds.history

    def test_unproven_browser_failure_cannot_commit(self):
        self.brief.update(automatic_qa=True,qa_model="backup",autonomy=True,delegation=True,repairs=2,lock_html=False,smart_route=True)
        fail=dict(issues=[],qa_results=[dict(status="FAIL",detail="wrong gold")])
        with tm.patch.object(tm.developer,"check",side_effect=[fail,deepcopy(fail)]) as check:
            r=self.job([q.PLAN,q.SCOPE,w.EMPTY,w.edit(("index.html","",q.HTML)),
                        tm.output(dict(checks=[dict(proven=False,reason="Invalid expectation")]))])
        self.assertEqual(r["status"],"paused")
        self.assertIn("Invalid expectation",r["result"]["pause_reason"])
        self.assertEqual(check.call_count,2)
        self.assertFalse(r["result"]["commits"])
        self.assertIn("candidate",r["result"]["workspace_checkpoint"])
        self.assertFalse((self.root/"index.html").exists())

    def test_poll(self):
        b=tm.developer.Brief(**self.brief,qa_model="backup")
        suite=[dict(name="Defeat",steps=[dict(action="wait",value="15000"),dict(action="text",selector="#overlay",value="Game Over")])]
        report=dict(issues=[],qa_results=[dict(status="FAIL",trace=[dict(step=2,observed="hidden")])])
        def run(state):return g.recheck_timing(b,state,suite,report,{},None,lambda *a:None)
        with tm.patch.object(g.qa,"run_browser",return_value=q.PASS) as browser:
            self.assertIs(run(dict(qa_previous=1)),report)
            self.assertIs(run({}),q.PASS)
            self.assertEqual(suite[0]["steps"][1],dict(action="text",selector="#overlay",value="Game Over",timeout_ms=15000))
            self.assertIs(run({}),report)
            self.assertEqual(browser.call_count,1)
