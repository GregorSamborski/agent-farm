import unittest
from unittest.mock import Mock
import automatic_qa as auto
import qa_clock,qa_decision,qa_semantics,loss_evidence


class Loss(unittest.TestCase):
    def observe(self,values,visible=False):
        page,sim=Mock(),Mock()
        hud,overlay=Mock(),Mock()
        page.locator.side_effect=[hud,overlay]
        hud.count.return_value=overlay.count.return_value=1
        hud.is_visible.return_value=True
        hud.inner_text.side_effect=values
        overlay.is_visible.return_value=visible
        event={}
        qa_clock.observe_loss(page,sim,2000,event,Mock())
        return event

    def test_loss(self):
        e=self.observe(["Gold: 120 | Lives: 20 | Tower cost: 45","Lives: 2","Lives: 0"])
        self.assertEqual((e["initial_lives"],e["lives"],e["loss_elapsed_ms"]),(20,0,2000))

    def test_gap(self):
        for values in (["Lives: 0"],["No data"],["Lives: 20"]*3):
            with self.assertRaises(qa_decision.EvidenceGap):self.observe(values)

    def test_early(self):
        with self.assertRaises(AssertionError):self.observe(["Lives: 4"],True)

    def test_schema(self):
        c=auto.Case.model_validate(dict(name="Loss",steps=loss_evidence.steps()))
        self.assertTrue(c.steps[5].until_loss)
        with self.assertRaises(ValueError):auto.Item(action="wait",value="100",until_loss=True)
        self.assertNotIn("until_loss",auto.Item(action="advance",value="500").model_dump(exclude_defaults=True))

    def test_scope(self):
        t=dict(task="Loss",check="Game Over when lives reach 0",qa_candidate_controls=dict(
            controls=[dict(selector=s) for s in ("#status","#overlay","#overlay-text","#start-game-button")]))
        c=dict(steps=loss_evidence.steps())
        self.assertFalse(qa_semantics.case_problem(c,t))
        c["steps"].pop(5)
        self.assertTrue(qa_semantics.case_problem(c,t))
        self.assertFalse(qa_semantics.case_problem(c,dict(t,operator_qa=True)))
        self.assertFalse(qa_semantics.case_problem(c,dict(t,check="Restart after loss")))

    def test_browser_gap_and_early_failure(self):
        import renderer
        from unittest.mock import MagicMock
        for visible,expected in [(False,"UNVERIFIED"),(True,"FAIL")]:
            browser=MagicMock()
            page=browser.new_context.return_value.new_page.return_value
            page.url="http://local/"
            hud,overlay=MagicMock(),MagicMock()
            page.locator.side_effect=lambda sel:overlay if sel=="#overlay" else hud
            hud.count.return_value=overlay.count.return_value=1
            hud.is_visible.return_value=True
            hud.inner_text.return_value="Lives: 15"
            overlay.is_visible.return_value=visible
            case=dict(name="Loss",steps=[dict(action="advance",value="2000",until_loss=True),
                                        dict(action="visible",selector="#overlay")])
            row=renderer.run_cases(browser,None,page.url,[case])[0]
            self.assertEqual(row["status"],expected,row)
            self.assertEqual(row["trace"][0]["lives"],15)
