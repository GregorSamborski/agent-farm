import os
os.environ["TEST_DB"] = "sqlite://"
import json
import unittest
from developer import line_spans, apply_spans

class LineTests(unittest.TestCase):
    def edit(self, *ranges):
        src = {"app.js": "start();\nwrong();\nend();"}
        raw = json.dumps({"edits": [dict(file="app.js",first=a,last=b,replacement="ok();") for a,b in ranges]})
        return apply_spans(src,line_spans(src,raw))["app.js"]

    def test_middle(self):
        self.assertEqual(self.edit((2,2)), "start();\nok();\nend();")

    def test_overlap(self):
        with self.assertRaises(ValueError):
            self.edit((1,2),(2,3))

    def test_bounds(self):
        with self.assertRaises(ValueError):
            self.edit((3,4))
