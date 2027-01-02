"""Module observation transport regressions without inference calls."""
import base64
import json
import os
import shutil
import subprocess
from pathlib import Path
import unittest
from urllib.parse import urlsplit
from unittest.mock import Mock, patch

import qa_lab
import renderer

OBS = [dict(name="speed", actual=2, expected=2)]


class ObservationSchema(unittest.TestCase):
    def test_array_and_envelope(self):
        for value in (OBS, {"observations": OBS}):
            self.assertEqual(qa_lab.parse_observations(json.dumps(value)), {"speed": OBS[0]})

    def test_invalid_outputs(self):
        for value in (
            None, [], {}, {"error": "missing export"}, {"observations": OBS, "extra": 1},
            [dict(name="speed", actual=2)], [dict(name="speed", actual=2, expected=None)],
            [dict(name="speed", actual={"value": 2}, expected=2)],
            [dict(name="speed", actual=float("nan"), expected=2)],
            OBS + OBS, OBS * 97,
        ):
            with self.subTest(value=str(value)[:100]), self.assertRaises(ValueError):
                qa_lab.parse_observations(json.dumps(value))
        with self.assertRaises(ValueError):
            qa_lab.parse_observations(" " * 12001)


@unittest.skipUnless(shutil.which("node"), "Node.js is required for transport test")
class NodeTransport(unittest.TestCase):
    def test_exact_renderer_handler(self):
        # Exercise the actual JavaScript message handler with structured clones.
        source = (Path(renderer.__file__).read_text()
                  .split('payload=page.evaluate("""', 1)[1]
                  .split('""",dict(path=target', 1)[0])
        script = """
const assert=require('node:assert/strict');
const run=SOURCE;
let message;
global.Worker=class {
    constructor(){queueMicrotask(()=>this.onmessage({data:structuredClone(message)}))}
    terminate(){}
};
async function check(input,expected){
    message=input;
    assert.deepEqual(await run({path:'test',timeout:1000}),expected);
}
(async()=>{
    const rows=[{name:'speed',actual:2,expected:2}];
    await check(rows,{sample:JSON.stringify(rows)});
    await check({observations:rows},{sample:JSON.stringify({observations:rows})});
    await check(JSON.stringify(rows),{sample:JSON.stringify(rows)});
    await check(true,{error:'Invalid worker output: Error: Expected observations or JSON text'});
    await check([{name:'speed',actual:NaN,expected:2}],{error:'Invalid worker output: Error: Non-finite observation'});
    await check('x'.repeat(12001),{error:'Worker returned oversized output'});
})().catch(err=>{console.error(err);process.exit(1)});
"""
        subprocess.run(["node", "-e", script.replace("SOURCE", source)], check=True, timeout=10)


@unittest.skipUnless(os.getenv("CHROMIUM_BIN"), "Set CHROMIUM_BIN for real offline Chromium")
class WorkerTransport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        cls.pw = sync_playwright().start()
        cls.addClassCleanup(cls.pw.stop)
        cls.browser = cls.pw.chromium.launch(
            executable_path=os.environ["CHROMIUM_BIN"], args=["--no-sandbox"]
        )
        cls.addClassCleanup(cls.browser.close)

    def render(self, files, game, entry, cases, progress):
        def route(r):
            u = urlsplit(r.request.url)
            if (u.scheme, u.netloc) != ("https", "preview.invalid") or u.path[1:] not in files:
                return r.abort()
            item = files[u.path[1:]]
            return r.fulfill(content_type=item["mime"], body=base64.b64decode(item["data"]))
        rows = renderer.run_cases(self.browser, route, "https://preview.invalid/" + entry, cases)
        return dict(issues=[], qa_results=rows)

    def sample(self, body, speed=2):
        module = f"export class Enemy {{ constructor() {{ this.speed={speed}; }} }}"
        files = {"src/enemy.js": dict(mime="text/javascript", data=base64.b64encode(module.encode()).decode())}
        with patch("automatic_qa.run_browser", side_effect=self.render):
            return qa_lab.sample(files, body, Mock())

    def test_measurement_formats_and_baseline(self):
        source = "const {Enemy}=await import('./src/enemy.js'); const rows=[{name:'speed',actual:new Enemy().speed,expected:2}];"
        for end in ("return rows;", "return JSON.stringify(rows);", "return {observations:rows};",
                    "self.postMessage(rows); return;", "self.postMessage({observations:rows}); return;"):
            with self.subTest(end=end):
                self.assertEqual(self.sample(source + end), {"speed": OBS[0]})
        before = self.sample(source + "return rows;", speed=1)
        self.assertEqual(qa_lab.failures(before), ["speed"])

    def test_reject_malformed_worker_messages(self):
        cases = (
            ("return;", "measure\\(\\) must return observations"),
            ("return [{name:'speed',actual:NaN,expected:2}];", "Non-finite observation"),
            ("return [{name:'speed',actual:2}];", "expected"),
            ("return 'x'.repeat(12001);", "oversized output"),
            ("self.postMessage(true);", "Expected observations"),
        )
        for body, error in cases:
            with self.subTest(body=body), self.assertRaisesRegex(ValueError, error):
                self.sample(body)


class ModuleFailureDetails(unittest.TestCase):
    def test_worker_error_not_hidden_by_default_browser_timeout(self):
        from unittest.mock import patch,Mock
        import qa_lab
        report=dict(issues=["Missing or blocked resource: https://preview.invalid/game.js"],
                    qa_results=[dict(status="OBSERVED",detail="Browser time budget exceeded",sample='{"error":"Failed to fetch dynamically imported module"}')])
        with patch("automatic_qa.run_browser",return_value=report):
            with self.assertRaisesRegex(ValueError,"Module error: Failed to fetch"):
                qa_lab.sample({},"return [];",Mock())
