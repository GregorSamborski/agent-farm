from tests.legacy import test_manager as tm
import implementation_rules as rules
from copy import deepcopy

RULE=dict(priority="P0",problem="Wrong counter",required_changes=["Set x to one"],
          acceptance_criteria=["Initially one"],forbidden_literals=["x=0;"],forbidden_approaches=[])


def accept(quote):
    return tm.output(dict(action="accept",reason="Verified",criteria_met=True,
                          evidence=[dict(file="app.js",quote=quote)]))


class Directives(tm.TestCase):
    setUp=tm.Team.setUp
    run_job=tm.Team.run_job

    def test_veto_and_handoff(self):
        self.brief.update(reviewer="review")
        decision=tm.output(dict(action="handoff",reason="Wrong value",directive=RULE))
        answers=[tm.plan(tm.ticket("Base")),tm.FILES,tm.review(),decision,
                 tm.edit(0,2),tm.review(),accept("let x=1;"),accept("let x=1;"),
                 tm.edit(2,1),tm.review(),accept("let x=1;")]
        _,r,status=self.run_job(answers,[tm.OK]*3)
        self.assertEqual(status,"done")
        t=r["tickets"][0]
        self.assertEqual(t["owner"],"backup")
        self.assertEqual(t["tries"],3)
        self.assertEqual(t["proof"][0]["quote"],"let x=1;")
        self.assertTrue(any("Missing code evidence" in x for x in r["log"]))

    def test_forbidden(self):
        ticket=dict(tm.ticket("Base"),directive=RULE)
        _,r,status=self.run_job([tm.plan(ticket),tm.FILES,accept("let x=0;"),
                                 tm.edit(0,1),accept("let x=1;")],[tm.OK]*2)
        self.assertEqual(status,"done")
        self.assertTrue(any("Forbidden code remains" in x for x in r["log"]))

    def test_advisory(self):
        for priority in ["P1","P2"]:
            ticket=dict(tm.ticket("Base"),directive=dict(RULE,priority=priority))
            _,_,status=self.run_job([tm.plan(ticket),tm.FILES,tm.decision("accept")],[tm.OK])
            self.assertEqual(status,"done")

    def test_rotate(self):
        for change in (True,False):
            ticket={"directive":deepcopy(RULE)}
            d=tm.developer.Decision.model_validate_json(accept("let x=1;"))
            d.action="retry"
            d.criteria_met=False
            for i in range(2):
                if i and change:
                    d.directive=rules.Directive(**dict(RULE,required_changes=["Use constant ONE"]))
                rules.assess(ticket,d,{"app.js":"let x=1;"},["failed"])
            if change:
                self.assertEqual(ticket["retired"],[RULE])
                self.assertEqual(ticket["directive"]["required_changes"],["Use constant ONE"])
            else:
                self.assertEqual(d.action,"pause")

    def test_manager_corrects_quote_without_new_edit(self):
        ticket=dict(tm.ticket("Base"),directive=dict(RULE,required_changes=["Set x to zero"],
                    acceptance_criteria=["Initially zero"],forbidden_literals=[]))
        _,r,status=self.run_job([tm.plan(ticket),tm.FILES,accept("fake"),accept("let x=0;")],[tm.OK])
        self.assertEqual(status,"done")
        self.assertEqual(r["tickets"][0]["tries"],1)
        self.assertTrue(any(x["event"]=="evidence_recheck" for x in r["events"]))
