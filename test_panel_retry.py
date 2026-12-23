import test_manager as tm
class PanelRetry(tm.TestCase):
    setUp=tm.Team.setUp
    base101=tm.Team.base101
    inspect101=tm.Team.inspect101
    run_job=tm.Team.run_job
    def trial(self,choices):
        self.base101()
        self.brief.update(panel=["dev","backup"])
        vote=self.inspect101("implemented")
        return self.run_job([vote]*3+[tm.output(dict(choices=v,reason="test")) for v in choices],[tm.OK])
    def test_correct(self):
        _,r,status=self.trial([[1,2,3],[2]])
        self.assertEqual(status,"done")
        self.assertEqual(r["selection"]["models"],["dev"])
    def test_reject(self):
        _,r,status=self.trial([[0],[4]])
        self.assertEqual(status,"paused")
        self.assertEqual(r["pause_origin"],"agent")
