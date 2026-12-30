from tests.legacy import test_workspace_build as wb
from tests.legacy.test_workspace_build import tm
import automatic_qa as qa,implementation_rules as rules

class Changes(tm.TestCase):
    setUp=wb.Builds.setUp
    job=wb.Builds.job
    start=wb.Builds.start

    def test_p0_without_quotes(self):
        self.brief.update(manager="boss",reviewer="review",prompt="Set starting gold and rewards")
        task=tm.ticket(self.brief["prompt"])
        task.update(directive=dict(priority="P0",problem="Low funds",required_changes=["Raise start gold","Raise reward"],acceptance_criteria=["Enough funds"]))
        result=self.job([tm.plan(task),wb.EMPTY,wb.edit(("config.js","","const gold=150,reward=8;")),tm.review(),tm.decision("accept")])
        self.assertEqual(result["status"],"done",result["result"]["log"])
        self.assertTrue((self.root/"config.js").exists())
        self.assertFalse(result["result"].get("handoffs"))

    def test_still_blocks(self):
        for criteria,errors,text in [(False,[],"ok"),(True,["defect"],"ok"),(True,[],"obsolete")]:
            ticket=dict(directive=dict(priority="P0",forbidden_literals=["obsolete"]))
            decision=tm.developer.Decision(action="accept",criteria_met=criteria,reason="approved")
            self.assertTrue(rules.assess(ticket,decision,{"file":text},errors,workspace_diff="+change"))

    def test_manual_supplement(self):
        b=tm.developer.Brief(name="test",model="test",workspace="local",prompt="Check gold")
        state={"log":[]}
        manual=dict(name="afford tower",steps=[dict(action="manual")])
        check=dict(name="initial gold",steps=[dict(action="text",selector="#hud",value="150")])
        with tm.patch.object(tm.developer,"generate",side_effect=[tm.output(dict(cases=[x])) for x in (manual,check)]):
            self.assertEqual(qa.create(b,state,lambda *a:None),[check])
        self.assertEqual(state["qa_skipped"][0]["name"],manual["name"])

    def test_nested_lock(self):
        p=wb.wb.Patch.model_validate_json(wb.edit(("src/index.html","","<p>test</p>")))
        with self.assertRaisesRegex(ValueError,"Protected file"):
            wb.wb.edit_files(self.root,[],p,True)
