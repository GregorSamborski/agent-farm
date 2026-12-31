import os
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import automatic_qa as auto
import renderer
import ticket_qa as tq


def check(locator,value):
    return renderer.collection_assertion(locator,"css",value,locator.count(),{},time.monotonic()+3)[0]


def node(*tokens):
    item=Mock()
    item.is_visible.return_value=True
    item.count.return_value=1
    item.evaluate.side_effect=lambda script,token: "classList.contains" in script and token in tokens
    return item


class ClassChecks(unittest.TestCase):
    def test_exact_membership(self):
        item=node("card","inactive","active-card")
        self.assertFalse(check(item,"class=active"))
        self.assertTrue(check(item,"class=:not(.active)"))
        self.assertTrue(check(item,"class=active-card"))
        self.assertFalse(check(item,"class=:not(.card)"))
        item.is_visible.return_value=False
        self.assertFalse(check(item,"class=:not(.active)"))
        item.count.return_value=0
        self.assertFalse(check(item,"class=:not(.active)"))

    def test_all_matches(self):
        group=Mock()
        group.count.return_value=2
        group.nth.side_effect=[node("selected"),node("other")]
        self.assertFalse(check(group,"class=selected"))

    def test_transport(self):
        for bad in ["class=:not(.foo,.bar)","class=two words","class=foo()"]:
            with self.assertRaises(ValueError):
                auto.Item(action="css",selector="div",value=bad)
        item=node()
        item.evaluate.side_effect=None
        item.evaluate.return_value="block"
        self.assertTrue(check(item,"display=block"))
        self.assertIn("getComputedStyle",item.evaluate.call_args.args[0])

    def test_resume_once(self):
        name="Switch cards"
        case=dict(name=name,steps=[dict(action="css",selector="#b",value="class=selected")])
        error="Unknown or empty computed property"
        state=dict(qa_bindings={name:"cards"},log=[],workspace_checkpoint={"candidate":{"body":{"diff":"123"}}})
        t=dict(task="cards",invalid_browser={name:error,"other":"keep"})
        b=SimpleNamespace(autonomy=True)
        def repair():
            return tq.repair_transport(b,state,t,[case])
        t["operator_qa"]="manual"
        self.assertFalse(repair())
        del t["operator_qa"]
        state["qa_previous"]=1
        self.assertFalse(repair())
        state["qa_previous"]=0
        self.assertTrue(repair())
        self.assertEqual(t["invalid_browser"],{"other":"keep"})
        t["invalid_browser"][name]=error
        self.assertFalse(repair())
        self.assertEqual(case["steps"][0]["value"],"class=selected")

    @unittest.skipUnless(os.getenv("CHROMIUM_BIN"),"Set CHROMIUM_BIN for offline Chromium")
    def test_click_changes_class(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ["CHROMIUM_BIN"],args=["--no-sandbox"])
            page=browser.new_page()
            page.set_content("""<button class="card selected">A</button><button class="card">B</button>
                <script>const cards=document.querySelectorAll('button')
                cards.forEach(c=>c.onclick=()=>cards.forEach(x=>x.classList.toggle('selected',x===c)))</script>""")
            first,second=page.locator("button").all()
            self.assertFalse(check(second,"class=selected"))
            second.click()
            self.assertTrue(check(second,"class=selected"))
            self.assertTrue(check(first,"class=:not(.selected)"))
            first.click()
            self.assertFalse(check(second,"class=selected"))
            browser.close()
