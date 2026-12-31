import json
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
import recovery
import review_guard
import visual_qa as v
from tests.test_review_retry import answer
from tests.test_visual_recovery import good, captured


class Shared(unittest.TestCase):
    def run_ticket(self, replies, available=True, autonomy=True):
        self.state = dict(log=[])
        self.ticket = dict(task="Color",visual_goal="Compare colors")
        cfg = NS(visual_qa=True,automatic_qa=True,prompt="Compare colors",workspace="local",
                 autonomy=autonomy,delegation=True,model_copy=lambda update:NS(**update))
        self.d = NS(generate=Mock(side_effect=[good]+replies),check=Mock(return_value=captured))
        choices = [("model","primary"),("alternate","backup") if available else ValueError()]
        with patch.dict("sys.modules",developer=self.d),patch.object(v,"choose",side_effect=choices):
            return v.inspect_ticket(cfg,self.state,self.ticket,{"page":dict(data="")}, "page",
                                    dict(image="initial"),lambda *a:None)

    def test_backup(self):
        self.assertEqual(self.run_ticket([answer(1),answer(1),answer(0)]),[])
        self.assertEqual([x.args[0].model for x in self.d.generate.call_args_list],
                         ["primary","primary","primary","backup"])
        self.assertEqual(self.d.check.call_count,1)
        self.assertEqual(len(self.ticket["visual_review_errors"]),2)

    def test_backup_negative(self):
        self.assertTrue(self.run_ticket([answer(),answer(),answer(0,status="FAIL")]))

    def test_stop(self):
        with self.assertRaisesRegex(InterruptedError,"Backup review rejected"):
            self.run_ticket([answer()]*3)
        self.assertEqual(self.d.generate.call_count,4)

    def test_no_model(self):
        with self.assertRaisesRegex(InterruptedError,"Review rejected twice"):
            self.run_ticket([answer()]*2,available=False)

    def test_manual(self):
        with self.assertRaisesRegex(InterruptedError,"Review rejected twice"):
            self.run_ticket([answer()]*2,autonomy=False)

    def test_timeout(self):
        with self.assertRaises(TimeoutError):
            self.run_ticket([TimeoutError()])
        self.assertEqual(self.d.generate.call_count,2)

    def test_roles(self):
        for role in ("assign","assess","review","qa_final"):
            state={"log":[]}
            call=Mock(side_effect=["bad","ok"])
            with patch.dict("sys.modules",developer=NS(call_state=NS(get=lambda:state))), \
                 patch.object(recovery,"validate",side_effect=[ValueError("invalid"),"ok"]):
                self.assertEqual(recovery.role_call(NS(workspace=True,autonomy=True),"msg",{},role,call),"ok")
                self.assertEqual(call.call_args.args[2]["correction_context"]["rejected"],"bad")

    def test_no_stacking(self):
        with patch.dict("sys.modules",developer=NS(call_state=NS(get=lambda:{"log":[]}))):
            for role in ("visual_review","guard_review","ws_edit"):
                call=Mock(return_value="bad")
                recovery.role_call(NS(workspace=True,autonomy=True),"msg",{},role,call)
                call.assert_called_once()

    def test_guard(self):
        result=json.dumps(dict(summary="OK",findings=[],suggestions=[]))
        d=NS(generate=Mock(side_effect=["{}",result]),Verdict=NS)
        with patch.dict("sys.modules",developer=d):
            self.assertEqual(review_guard.review(None,{},{}).defects,[])
        self.assertEqual(d.generate.call_count,2)

    def test_citations(self):
        row=dict(path="a",quote="missing",defect="wrong file")
        d=NS(generate=Mock(return_value=json.dumps(dict(summary="bug",findings=[row],suggestions=[]))))
        with patch.dict("sys.modules",developer=d),self.assertRaises(InterruptedError):
            review_guard.review(None,{},{"a":"foo"})
        self.assertEqual(d.generate.call_count,2)
