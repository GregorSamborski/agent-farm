from tests.legacy import test_automatic_qa as q
from tests.legacy.test_automatic_qa import tm,wb,auto
BAD=[dict(name=f"Wave {i}",steps=[dict(action="wait",value="600")]) for i in range(3)]

class Partial(tm.TestCase):
    setUp=q.QA.setUp
    job=q.QA.job
    start=q.QA.start
    history=q.QA.history

    def scenario(self,valid):
        self.brief.update(automatic_qa=True,lock_html=False,manager="boss",diagnostician="review")
        seen=[]
        answers=iter([tm.plan(tm.ticket("Shop")),tm.output(dict(cases=BAD+valid)),wb.EMPTY,
                      wb.edit(("index.html","",q.HTML)),tm.decision("accept"),
                      tm.output(dict(decision="pass",reason="Confirmed by code"))])
        def generate(b,msg,data,mode):
            if mode=="qa_scope":return q.SCOPE
            if mode=="qa_plan" and "ticket" in data:
                return tm.output(dict(cases=[dict(name="Shop",steps=[dict(action="manual")])]))
            if mode=="qa_final":seen.extend(data["unverified"])
            return next(answers)
        with tm.patch.object(tm.developer,"check",return_value=q.PASS if valid else tm.OK) as check:
            r=self.job(generate)["result"]
        self.assertTrue(r["passed"],r["log"])
        expected = 3 if valid else 4  # uncovered ticket also needs manual verification
        self.assertEqual(len(seen),expected)
        self.assertEqual(check.call_args.kwargs["cases"],valid or None)
        self.assertEqual(auto.previous(self.root),valid)
        self.assertEqual((self.root/auto.REPORT).read_text().count("- [ ] UNVERIFIED "),expected)
        self.assertEqual(len(r["qa_results"]),len(valid))

    def test_invalid(self):self.scenario([])
    def test_partial(self):self.scenario([q.CASE])
