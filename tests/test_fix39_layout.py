import json,sys,unittest
from unittest.mock import Mock,patch
import visual_qa


class Layout(unittest.TestCase):
    def observe(self,widths,frames):
        d=Mock()
        d.check.return_value=dict(qa_results=[dict(status="CAPTURED",layout=dict(width=w),
            frames=[dict(image="private-frame")]) for w in widths])
        d.generate.return_value=json.dumps(dict(findings=[dict(target=1,status="PASS",
            evidence="Readable cards",frames=frames,observation="appearance",covers_target=True)]))
        with patch.dict(sys.modules,developer=d),patch.object(visual_qa,"choose",return_value=("model","local")):
            result=visual_qa.responsive_review(Mock(),{},"index.html",Mock())
        self.assertEqual([x["layout"] for x in d.check.call_args.kwargs["cases"]],["desktop","phone"])
        self.assertNotIn("private-frame",json.dumps(result))
        return result["status"]

    def test_both(self):
        self.assertEqual(self.observe([1280,390],[1,2]),"PASS")

    def test_missing_citation(self):
        self.assertEqual(self.observe([1280,390],[1]),"UNVERIFIED")

    def test_desktop_repeated(self):
        with self.assertRaises(ValueError):
            self.observe([1280,1280],[1,2])
