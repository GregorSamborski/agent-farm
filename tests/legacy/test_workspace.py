import os
os.environ.setdefault("TEST_DB", "sqlite://")
import io
import tempfile
import unittest
import zipfile
from unittest.mock import patch
from pathlib import Path
from fastapi import FastAPI
from fastapi.testclient import TestClient
import farm_workspace as w


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        engine = w.s.create_engine("sqlite:///" + tmp.name + "/test.db")
        self.addCleanup(engine.dispose)
        for obj, name, value in [(w, "ROOT", self.root), (w.j, "engine", engine)]:
            p = patch.object(obj, name, value)
            p.start()
            self.addCleanup(p.stop)
        w.j.meta.create_all(engine)
        app = FastAPI()
        w.mount(app)
        self.client = TestClient(app)
        self.key = self.client.post("/workspaces", json={"name":"Test"}).json()["id"]
        self.url = "/workspaces/" + self.key
        self.file = self.url + "/file"

    def test_roundtrip(self):
        body = dict(path="src/main.py", content="żółw")
        rev = self.client.put(self.file, json=body).json()["revision"]
        self.assertEqual(self.client.put(self.file, json=body).status_code, 409)
        self.assertEqual(self.client.get(self.file, params={"path":body["path"]}).json()["content"], "żółw")
        archive = zipfile.ZipFile(io.BytesIO(self.client.get(self.url+"/zip").content))
        self.assertEqual(archive.read("src/main.py").decode(), "żółw")
        body.update(content="new", revision=rev)
        self.assertTrue(self.client.put(self.file, json=body).is_success)
        self.assertEqual(self.client.put(self.file, json=body).status_code, 409)
        self.assertEqual(self.client.delete(self.file, params=dict(path=body["path"],revision_id=rev)).status_code,409)

    def test_paths(self):
        for path in ["../bad","/tmp/bad","a//b",".git/config","src/.env","a\\b","bad.key"]:
            self.assertEqual(self.client.put(self.file,json=dict(path=path)).status_code,422)
        (self.root/self.key/"link").symlink_to(self.root)
        self.assertEqual(self.client.put(self.file,json=dict(path="link/file")).status_code,403)
        self.assertEqual(self.client.get(self.url+"/zip").status_code,403)

    def test_copy(self):
        with w.j.engine.begin() as db:
            db.execute(w.j.tasks.insert().values(id="old", agent="developer", text="{}", status="done",
                created=1,due=1,attempts=1,result={"files":{"index.html":"original"}}))
        key = self.client.post("/workspaces",json=dict(name="Copy",source="old")).json()["id"]
        self.assertEqual((self.root/key/"index.html").read_text(),"original")
        self.assertEqual(self.client.get(self.url).json()["entries"],[])
        (self.root/key/"index.html").write_text("edited")
        import developer
        self.assertEqual(developer.get("old")["index.html"],"original")

    def test_limits_and_delete(self):
        with patch.object(w,"COUNT",1):
            self.assertEqual(self.client.put(self.file,json=dict(path="a/b")).status_code,413)
        self.client.put(self.file,json=dict(path="a",directory=True))
        self.assertTrue(self.client.delete(self.file,params=dict(path="a",revision_id="directory")).is_success)
        self.assertFalse((self.root/self.key/"a").exists())

    def git(self, action="status", **kw):
        return self.client.post(self.url+"/git", json=dict(action=action, **kw))

    def test_local_history(self):
        initial = self.git().json()
        self.client.put(self.file,json=dict(path="a/b",content="hello"))
        change = self.git().json()
        self.assertIn("+hello", change["pending"])
        self.assertEqual(self.git("commit",version=initial["version"],message="stale").status_code,409)
        self.assertTrue(self.git("commit",version=change["version"],message="hello").is_success)
        work = self.git().json()
        self.assertEqual(initial["main"],work["main"])
        self.assertIn("+hello", work["review"])
        self.assertTrue(self.git("approve",version=work["version"]).is_success)
        approved=self.git().json()
        self.assertEqual(approved["main"],work["head"])
        self.assertTrue(self.git("restore",version=approved["version"],target=initial["head"]).is_success)
        restored=self.git().json()
        self.assertEqual(restored["main"],approved["main"])
        self.assertFalse((self.root/self.key/"a/b").exists())
        self.assertTrue(self.git("restore",version=restored["version"],target=work["head"]).is_success)
        self.assertEqual((self.root/self.key/"a/b").read_text(),"hello")

    def test_existing_workspace(self):
        import shutil
        root=self.root/self.key
        shutil.rmtree(w.Repo(root).path)
        (root/"old").write_text("abc")
        self.client.put(self.file,json=dict(path="new",content="123"))
        change=self.git().json()
        self.assertNotIn("abc",change["pending"])
        self.assertIn("+123",change["pending"])
        self.assertEqual(self.git("restore",version=change["version"],target=change["head"]).status_code,409)
        self.assertEqual(self.git("approve",version=change["version"]).status_code,409)
