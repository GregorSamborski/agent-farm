import os

os.environ["TEST_DB"] = "sqlite://"
import io, zipfile
from unittest import TestCase
from unittest.mock import patch
from fastapi.testclient import TestClient
import api, jobs, developer


def edit(before, after):
    import json

    return json.dumps(dict(edits=[dict(file="app.js", search=before, replace=after)]))


class DevTest(TestCase):
    def test_build(self):
        db = jobs.s.create_engine(
            "sqlite://",
            poolclass=jobs.s.pool.StaticPool,
            connect_args={"check_same_thread": False},
        )
        files = '{"body":"<main>Demo</main>","css":"main{margin:0}","js":"void 0"}'
        with patch.object(jobs, "engine", db), patch.object(
            api, "engine", db
        ), TestClient(api.app) as c, patch(
            "cockpit.installed_models", return_value=["local"]
        ), patch.object(
            developer,
            "generate",
            side_effect=["plan", files, edit("0", "1"), "plan", edit("1", "2")],
        ), patch.object(
            developer,
            "check",
            side_effect=[
                dict(issues=["broken"]),
                dict(issues=[]),
                dict(issues=[]),
                dict(issues=["broken"]),
            ],
        ) as check:
            brief = dict(name="Demo", model="local", prompt="Build me a demo")
            key = c.post("/projects", json=brief).json()["id"]
            jobs.execute.run(key)
            self.assertEqual(check.call_count, 2)
            self.assertTrue(c.get("/tasks/" + key).json()["result"]["passed"])
            archive = zipfile.ZipFile(
                io.BytesIO(c.get("/projects/" + key + "/zip").content)
            )
            self.assertEqual(archive.namelist(), ["index.html", "style.css", "app.js"])
            key2 = c.post(
                "/projects", json=dict(**brief, parent=key, repairs=0)
            ).json()["id"]
            jobs.execute.run(key2)
            self.assertEqual(c.get("/tasks/" + key2).json()["status"], "failed")
            self.assertEqual(c.get("/projects/" + key2 + "/zip").status_code, 200)
            self.assertEqual(c.get("/tasks/" + key).json()["status"], "done")
            self.assertEqual(
                c.post("/projects", json=dict(brief, model="missing")).status_code, 422
            )

    def test_markup(self):
        for body in ["<script>bad()</script>", '<img onerror="bad()">', "<iframe>"]:
            with self.assertRaises(ValueError):
                developer.bundle(developer.Project(body=body, css="a", js="b"))

    def test_full_html(self):
        src = "<!doctype html><html><head><title>demo</title><style>body{margin:0}</style></head><body><canvas></canvas><script>void 0</script></body></html>"
        f = developer.bundle(developer.Project(body=src, css="", js="void 0"))
        self.assertEqual(f["app.js"], "void 0")
        self.assertEqual(f["style.css"], "body{margin:0}")
        self.assertEqual(f["index.html"].count("<html>"), 1)

    def test_local_files(self):
        f = developer.bundle(
            developer.Project(
                body='<link rel="stylesheet" href="styles.css"><button onclick="go()">Go</button><script src="./game.js"></script>',
                css="a{}",
                js="function go(){}",
            )
        )
        self.assertIn(".onclick", f["app.js"])
        self.assertNotIn("onclick", f["index.html"])
        self.assertNotIn("game.js", f["index.html"])

    def test_dependencies(self):
        for body in [
            '<main>Test</main><script src="https://example.org/a.js"></script>',
            '<a href="javascript:run()">go</a>',
        ]:
            with self.assertRaises(ValueError):
                developer.bundle(developer.Project(body=body, css="", js="void 0"))

    def test_checkpoints(self):
        db = jobs.s.create_engine(
            "sqlite://",
            poolclass=jobs.s.pool.StaticPool,
            connect_args={"check_same_thread": False},
        )
        files = '{"body":"<main>Demo</main>","css":"main{margin:0}","js":"void 0"}'
        with patch.object(jobs, "engine", db), patch.object(
            api, "engine", db
        ), TestClient(api.app) as c, patch(
            "cockpit.installed_models", return_value=["local"]
        ), patch.object(
            developer, "check", return_value={"issues": [], "image": "x"}
        ):
            brief = dict(
                name="Demo", model="local", prompt="Build me a demo", reviewer="local"
            )
            key = c.post("/projects", json=brief).json()["id"]

            def pause(b, instruction, data, plan=False):
                if plan:
                    return "plan"
                self.assertEqual(c.post("/projects/" + key + "/pause").status_code, 200)
                return files

            with patch.object(developer, "generate", side_effect=pause):
                jobs.execute.run(key)
            self.assertEqual(c.get("/tasks/" + key).json()["status"], "paused")
            k = c.post("/projects", json=dict(**brief, parent=key)).json()["id"]
            with patch.object(
                developer,
                "generate",
                side_effect=[
                    "plan",
                    edit("0", "1"),
                    '{"summary":"Check","defects":["bug"]}',
                    edit("1", "2"),
                    '{"summary":"OK","defects":[]}',
                ],
            ) as gen:
                jobs.execute.run(k)
                self.assertEqual(gen.call_count, 5)
            self.assertEqual(c.get("/projects").json()[0]["root"], key)
            self.assertTrue(c.get("/tasks/" + k).json()["result"]["passed"])

    def test_bad_patches_do_not_replace_parent(self):
        db = jobs.s.create_engine(
            "sqlite://",
            poolclass=jobs.s.pool.StaticPool,
            connect_args={"check_same_thread": False},
        )
        with patch.object(jobs, "engine", db), patch.object(
            api, "engine", db
        ), TestClient(api.app) as c, patch(
            "cockpit.installed_models", return_value=["local"]
        ):
            b = dict(
                name="QA",
                model="local",
                prompt="Add lives",
                reviewer="local",
                repairs=10,
            )
            parent = c.post(
                "/projects/import",
                json=dict(
                    b=b,
                    source=dict(body="<main>Hi</main>", js="let x=0;", css="body{}"),
                ),
            ).json()["id"]
            original = developer.get(parent)
            for repeated in (True, False):
                key = c.post("/projects", json=dict(**b, parent=parent)).json()["id"]

                def broken(files, *args):
                    if files == original:
                        return dict(issues=[])
                    return dict(
                        issues=["app.js:23:136 Unexpected token"],
                        syntax="unexpected brace",
                    )

                answers = ["plan"] + [
                    edit("0", str(1 if repeated else n) + "}") for n in range(1, 12)
                ]
                with patch.object(
                    developer, "generate", side_effect=answers
                ), patch.object(developer, "review") as reviewer, patch.object(
                    developer, "check", side_effect=broken
                ) as runner:
                    jobs.execute.run(key)
                    reviewer.assert_not_called()
                    r = c.get("/tasks/" + key).json()
                    self.assertIn("No progress", r["error"])
                    self.assertEqual(runner.call_count, 2 if repeated else 4)
                    self.assertEqual(developer.get(key), original)
                    self.assertTrue(r["result"]["retained"])

    def test_patch_scope(self):
        f = {"app.js": "let x=1;let y=1;"}
        with self.assertRaises(ValueError):
            developer.apply_patch(f, edit("1", "2"))
        self.assertEqual(f["app.js"], "let x=1;let y=1;")
        with self.assertRaises(ValueError):
            developer.apply_patch({"app.js": "a" * 400}, edit("a" * 400, "b"))
