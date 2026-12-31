import unittest
import ticket_qa
from qa_scope import state_transition


class Transition(unittest.TestCase):
    def test_removal(self):
        before=dict(action="visible",selector="#a.selected")
        click=dict(action="click",selector="#b")
        after=dict(action="visible",selector="#a:not(.selected)")
        self.assertTrue(state_transition([before,click,after]))
        self.assertFalse(state_transition([click,before,after]))
        self.assertFalse(state_transition([before,click,dict(after,selector="#b:not(.selected)")]))
        self.assertFalse(state_transition([before,click,before]))

    def test_saved(self):
        case=dict(name="switch cards",steps=[dict(action=a,selector=s) for a,s in
            [("visible","#a.on"),("click","#b"),("visible","#a:not(.on)")]])
        state=dict(log=[],workspace_checkpoint=dict(candidate=dict(body=dict(diff="abc"))))
        t=dict(qa_strategy=dict(candidate="xyz"),qa_rejected_draft=dict(cases=[case],
            reasons=["Visibility alone proves presence only. Assert a concrete outcome or value."]))
        def retry():
            return ticket_qa.retry_transition(state,t,[(case,"invalid")])
        self.assertIsNone(retry())
        t["qa_strategy"]["candidate"]="abc"
        self.assertIsNotNone(retry())
        self.assertIsNone(retry())
