import unittest
from ticket_qa import canonical_generated_case


class Click(unittest.TestCase):
    def scenario(self,selector="div.card"):
        return dict(name="choose",steps=[dict(action=a,selector=selector+s,x=0,y=0)
            for a,s in [("visible",":not(.on)"),("click",""),("visible",".on")]])

    def test_dom(self):
        case=self.scenario()
        fixed=canonical_generated_case(case)
        self.assertEqual(fixed["steps"][1],dict(action="click",selector="div.card"))
        self.assertEqual(case["steps"][1]["x"],0)
        self.assertEqual(fixed["steps"][::2],case["steps"][::2])
        self.assertEqual(canonical_generated_case(fixed),fixed)

    def test_keep_points(self):
        for selector in ("canvas","#stage","svg","div canvas"):
            case=self.scenario(selector)
            self.assertEqual(canonical_generated_case(case),case)
        case=self.scenario()
        case["steps"][1]["x"]=20
        self.assertEqual(canonical_generated_case(case),case)
        case=self.scenario()
        del case["steps"][0]["x"]
        self.assertEqual(canonical_generated_case(case),case)
