"""Regression for explicit style predicates and joint evidence gating."""
import base64
import json
import os
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock,patch

import automatic_qa as auto
import qa_css
import renderer
import ticket_qa as tq
import visual_qa as v
import review_guard

SELECTOR=".hero"
GRADIENT="linear-gradient(135deg, rgb(30, 41, 59) 0%, rgb(15, 23, 42) 100%)"
URL="https://preview.invalid/index.html"


def case(operator=None):
    item=dict(action="css",selector=SELECTOR,value="background-image=linear-gradient")
    if operator:item["operator"]=operator
    return dict(name="[T1] Gradient",steps=[item])


def browser_with(values):
    browser=Mock()
    page=browser.new_context.return_value.new_page.return_value
    page.url=URL
    page.evaluate.return_value=None
    page.screenshot.return_value=b"frame"
    node=page.locator.return_value
    node.count.return_value=len(values)
    node.is_visible.return_value=True
    node.inner_text.return_value="Agent Farm"
    node.evaluate.return_value=values[0]
    children=[]
    for value in values:
        item=Mock()
        item.is_visible.return_value=True
        item.evaluate.return_value=value
        children.append(item)
    node.nth.side_effect=lambda i:children[i]
    return browser


class CssPredicates(unittest.TestCase):
    def row(self,c,values):
        return renderer.run_cases(browser_with(values),lambda _:None,URL,[c])[0]

    def test_existing_exact_assertion_unchanged(self):
        old=case()
        self.assertEqual(auto.Case.model_validate(old).model_dump(exclude_defaults=True),old)
        self.assertEqual(self.row(old,[GRADIENT])["status"],"FAIL")
        self.assertEqual(self.row(case("starts_with"),[GRADIENT])["status"],"PASS")

    def test_contains_and_ends_with_all_members(self):
        prefix=case("contains")
        self.assertEqual(self.row(prefix,[GRADIENT,GRADIENT])["status"],"PASS")
        row=self.row(prefix,[GRADIENT,"none"])
        self.assertEqual(row["status"],"FAIL")
        self.assertEqual(row["trace"][-1]["failed_match"],2)
        self.assertEqual(row["trace"][-1]["operator"],"contains")
        suffix=case("ends_with")
        suffix["steps"][0]["value"]="background-image=100%)"
        self.assertEqual(self.row(suffix,[GRADIENT])["status"],"PASS")
        self.assertEqual(self.row(suffix,["none"])["status"],"FAIL")

    def test_custom_property_and_long_exact_value(self):
        value="--accent-color=#aabbcc"
        item=auto.Item(action="css",selector="body",value=value)
        self.assertEqual(item.value,value)
        long=auto.Item(action="css",selector=SELECTOR,value="background-image="+GRADIENT)
        row=self.row(dict(name="Exact gradient",steps=[long.model_dump(exclude_defaults=True)]),[GRADIENT])
        self.assertEqual(row["status"],"PASS")

    def test_no_empty_or_non_css_operator(self):
        for invalid in [dict(action="css",selector="body",value="color=",operator="contains"),
                        dict(action="css",selector="body",value="color=red",operator="regex"),
                        dict(action="click",selector="body",operator="contains")]:
            with self.assertRaises(ValueError):auto.Item.model_validate(invalid)
        with self.assertRaises(ValueError):qa_css.style_assertion("color=red","arbitrary")

    @unittest.skipUnless(os.getenv("CHROMIUM_BIN"),"Set CHROMIUM_BIN for real offline Chromium")
    def test_live_chromium_css(self):
        from playwright.sync_api import sync_playwright
        html='<html><style>.hero{background-image:linear-gradient(135deg,#1e293b,#0f172a)}</style><div class="hero">Hero</div></html>'
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ["CHROMIUM_BIN"],args=["--no-sandbox"])
            try:
                rows=renderer.run_cases(browser,lambda r:r.fulfill(status=200,content_type="text/html",body=html),URL,
                                        [case(),case("starts_with"),case("contains")])
            finally:browser.close()
        self.assertEqual([r["status"] for r in rows],["FAIL","PASS","PASS"])


def setup():
    c=case("contains")
    t=dict(task="Modern CSS",check="Gradient tokens and improved appearance",qa_methods=["frames"],
           requires_frames=True,qa_gap="partial",visual_goal="Gradient tokens and improved appearance")
    state=dict(log=[],qa_cases=[c],qa_previous=0,qa_bindings={c["name"]:t["task"]},
               qa_coverage=[],tickets=[t],workspace_checkpoint={"candidate":{"body":{"diff":"same"}}})
    b=NS(autonomy=True,visual_qa=True,automatic_qa=True,evidence_review=True,
         qa_model="qa",manager="foreman",model="dev",prompt="modern design",model_copy=lambda **k:None)
    return c,t,state,b


class CombinedGate(unittest.TestCase):
    def test_partial_replan_proceeds_only_when_frames_available(self):
        for enabled in (True,False):
            c,t,state,b=setup()
            old=case()
            state["qa_cases"]=[old]
            t["invalid_browser"]={old["name"]:"literal gradient token impossible"}
            t["qa_strategy"]={"action":"replan","case":old["name"]}
            b.visual_qa=enabled
            match=NS(evidence="partial",strategy="frames",observation="appearance",reason="Browser proves gradient, needs layout frames")
            scope=NS(evaluate=lambda *a:[match],remember_strategy=lambda *a:None)
            bundle={"index.html":dict(data=base64.b64encode(b'<div class="hero">Hero</div>').decode())}
            d=NS(generate=lambda *a:json.dumps(dict(cases=[c])))
            with patch.dict("sys.modules",developer=d,qa_scope=scope):
                if enabled:
                    result=tq.prepare_cases(b,state,t,1,state["qa_cases"],bundle,"index.html",lambda *a:None)
                    self.assertEqual(result,[c])
                    self.assertTrue(t["qa_joint_evidence"])
                    self.assertEqual(t["qa_gap"],"partial")
                else:
                    with self.assertRaises(tq.Blocked):
                        tq.prepare_cases(b,state,t,1,state["qa_cases"],bundle,"index.html",lambda *a:None)

    def test_browser_only_partial_replacement_still_rejected(self):
        c,t,state,b=setup()
        old=case()
        state["qa_cases"]=[old]
        t.update(qa_methods=["browser"],requires_frames=False)
        t.pop("visual_goal")
        t["invalid_browser"]={old["name"]:"wrong value"}
        t["qa_strategy"]={"action":"replan","case":old["name"]}
        match=NS(evidence="partial",strategy="browser",observation="value",reason="Not the full goal")
        scope=NS(evaluate=lambda *a:[match],remember_strategy=lambda *a:None)
        bundle={"index.html":dict(data=base64.b64encode(b'<div class="hero">Hero</div>').decode())}
        with patch.dict("sys.modules",developer=NS(generate=lambda *a:json.dumps(dict(cases=[c]))),qa_scope=scope):
            with self.assertRaises(tq.InvalidDraft):
                tq.prepare_cases(b,state,t,1,state["qa_cases"],bundle,"index.html",lambda *a:None)
        self.assertEqual(state["qa_cases"],[old])

    def findings(self):
        c,t,state,b=setup()
        t["qa_joint_evidence"]=True
        state["qa_results"]=[dict(name=c["name"],status="PASS",detail="Browser assertions passed",
                                  trace=[dict(observed=GRADIENT,action="css",operator="contains")])]
        state["visual_results"]=[dict(name=t["visual_goal"],status="PASS",frames=[1,2],observation="appearance",
                                      covers_target=True,evidence="Hero gradient and typography visible; layout intact.")]
        return c,t,state,b

    def test_single_joint_verdict_not_per_method(self):
        c,t,state,b=self.findings()
        with patch.object(review_guard,"coverage",return_value=NS(checks=[NS(proven=True,reason="Combined evidence covers goal")])) as coverage:
            with patch.object(review_guard,"audit",side_effect=AssertionError("Do not independently require full browser proof")):
                self.assertEqual(v.audit_after_frames(b,state,lambda *a:None),[])
        packet=coverage.call_args.args[2]
        self.assertEqual(len(packet["cases"]),1)
        self.assertEqual(packet["cases"][0]["browser_checks"][0]["trace"][0]["observed"],GRADIENT)
        self.assertEqual(packet["cases"][0]["visual_findings"][0]["frames"],[1,2])
        self.assertEqual(state["qa_results"][0]["status"],"PASS")

    def test_reject_incomplete_combined_evidence(self):
        c,t,state,b=self.findings()
        with patch.object(review_guard,"coverage",return_value=NS(checks=[NS(proven=False,reason="No evidence for design tokens")])):
            weak=v.audit_after_frames(b,state,lambda *a:None)
        self.assertTrue(weak)
        self.assertEqual(state["qa_results"][0]["status"],"UNVERIFIED")
        self.assertEqual(state["qa_results"][0]["browser_status"],"PASS")
        with self.assertRaises(tq.BrowserTestError):
            tq.coverage_gap(state,t,[c],state["qa_results"],weak)

    def test_missing_or_unproven_frames_do_not_pass(self):
        for kind in ("missing","unverified","partial","failed_browser"):
            c,t,state,b=self.findings()
            if kind=="missing":state["visual_results"]=[]
            elif kind=="unverified":state["visual_results"][0]["status"]="UNVERIFIED"
            elif kind=="partial":state["visual_results"][0]["covers_target"]=False
            else:state["qa_results"][0]["status"]="FAIL"
            with patch.object(review_guard,"coverage",side_effect=AssertionError("Do not audit incomplete evidence")):
                with self.assertRaises(tq.Blocked):v.audit_after_frames(b,state,lambda *a:None)

    def test_frame_context_only_for_bound_current_tests(self):
        c,t,state,b=self.findings()
        targets=[dict(target=0,name=t["visual_goal"]),dict(target=1,name="Different goal")]
        support=v.joint_targets(state,targets)
        self.assertEqual([x["target"] for x in support],[0])
        state["qa_previous"]=1
        self.assertEqual(v.joint_targets(state,targets),[])


if __name__=="__main__":
    unittest.main()
