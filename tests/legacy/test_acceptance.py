import unittest
from tests.legacy import test_manager as tm
from tests.legacy import test_workspace_build as wb
from developer import Verdict,RepairLoop
from implementation_rules import Directive


class Acceptance(tm.TestCase):
    setUp=wb.Builds.setUp
    job=wb.Builds.job
    start=wb.Builds.start
    history=wb.Builds.history

    def scaffold(self, count=5, review="P0: None. All required files are present in the diff.",check="All required files exist"):
        self.brief.update(manager="boss",reviewer="review")
        self.paths=["src/"+x+"/index.js" for x in ("logic","render","enemies","towers","config")]
        changes=["Create "+p for p in self.paths]
        rule=dict(priority="P0",problem="Missing files",required_changes=changes[:2]+['","'.join(changes[2:])],
                  acceptance_criteria=["All five directories exist","Each has an index.js file"])
        ticket=dict(tm.ticket("Create project scaffold"),check=check,directive=rule)
        edits=wb.edit(*[(p,"","export {};") for p in self.paths[:count]])
        return self.job([tm.plan(ticket),wb.EMPTY,edits,tm.review(review,"P1: None.")])

    def test_scaffold(self):
        r=self.scaffold()
        self.assertEqual(r["status"],"done",r)
        self.assertEqual(len(r["result"]["tickets"][0]["directive"]["required_changes"]),5)
        self.assertEqual(len(self.history()["history"]),2)
        self.assertTrue(all((self.root/p).exists() for p in self.paths))

    def test_missing(self):
        r=self.scaffold(4)
        self.assertEqual(r["status"],"paused")
        self.assertIn("src/config/index.js",r["result"]["pause_reason"])
        self.assertFalse(any(self.root.iterdir()))

    def test_concrete_blocker(self):
        r=self.scaffold(review="P0: None. However the file contains broken code.")
        self.assertEqual(r["status"],"paused")
        self.assertIn("broken code",r["result"]["pause_reason"])
        self.assertEqual(len(self.history()["history"]),1)

    def test_change_with_behavior(self):
        import workspace_build
        rule=Directive(priority="P0",problem="Missing logic",required_changes=["Create lib.py"],
                       acceptance_criteria=["All required files exist"]).model_dump()
        (self.root/"lib.py").write_text("pass")
        ticket=dict(task="Create project scaffold",check="Must render gameplay",directive=rule)
        self.assertIsNone(workspace_build.structure_check(ticket,self.root,["lib.py"]))

    def test_feedback(self):
        loop=RepairLoop()
        for i in range(3):
            defects=Verdict(summary="test",defects=["P0: None.",f"Round {i} missing movement"]).defects
            self.assertEqual(len(defects),1)
            cycle=loop.observe(1,"workspace",defects)
        self.assertEqual(cycle,"AAA")

    def test_proof_retry(self):
        self.brief.update(manager="boss")
        rule=dict(priority="P0",problem="Missing value",required_changes=["Set x to one"],acceptance_criteria=["Value is one"])
        ticket=dict(tm.ticket("Set value"),directive=rule)
        decision=tm.output(dict(action="accept",reason="OK",criteria_met=True,evidence=[dict(file="x.py",quote="x=1")]))
        r=self.job([tm.plan(ticket),wb.EMPTY,wb.edit(("x.py","","x=1")),tm.decision("accept"),decision])
        self.assertEqual(r["status"],"done",r)
        self.assertEqual(r["result"]["tickets"][0]["tries"],1)
