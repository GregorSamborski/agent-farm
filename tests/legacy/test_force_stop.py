import os
os.environ.setdefault("TEST_DB", "sqlite://")
from unittest import TestCase
from unittest.mock import patch
from tempfile import TemporaryDirectory
from threading import Thread, Event
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import time
import json
from fastapi.testclient import TestClient
import api, jobs, build_control


class StopTests(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.url="sqlite:///"+tmp.name+"/farm.db"
        engine=jobs.s.create_engine(self.url)
        jobs.meta.create_all(engine)
        self.addCleanup(engine.dispose)
        for mod in (api,jobs):
            p=patch.object(mod,"engine",engine)
            p.start()
            self.addCleanup(p.stop)
        self.client=TestClient(api.app)
        self.path="/projects/test/force-stop"
        self.text=json.dumps(dict(name="Stop test",prompt="Build counter",model="example"))
        with engine.begin() as db:
            db.execute(jobs.tasks.insert().values(id="test",agent="developer",text=self.text,
                status="queued",created=1,due=0,attempts=0))

    def status(self):
        return self.client.get("/tasks/test").json()

    def test_queued(self):
        self.assertEqual(self.client.post(self.path).status_code,200)
        jobs.execute.run("test")
        self.assertEqual(self.status()["status"],"paused")
        self.assertEqual(self.status()["attempts"],0)
        self.assertEqual(self.client.post(self.path).status_code,409)

    def test_during_http(self):
        started=Event()
        closed=Event()
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                if self.path.endswith("/api/show"):
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b'{}')
                else:
                    started.set()
                    self.connection.settimeout(10)
                    if not self.connection.recv(1):
                        closed.set()
        with ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
            Thread(target=server.serve_forever,daemon=True).start()
            proxy="http://127.0.0.1:"+str(server.server_port)
            with patch.dict(os.environ,TEST_DB=self.url,HTTP_PROXY=proxy,http_proxy=proxy,
                            NO_PROXY="",no_proxy="",ALL_PROXY="",all_proxy=""):
                worker=Thread(target=jobs.execute.run,args=("test",),daemon=True)
                worker.start()
                try:
                    self.assertTrue(started.wait(10),self.status())
                    self.assertEqual(self.client.post(self.path).json()["status"],"stopping")
                    worker.join(5)
                    self.assertFalse(worker.is_alive())
                    self.assertTrue(closed.wait(2))
                    result=self.status()
                    self.assertEqual(result["status"],"paused")
                    self.assertEqual(result["result"]["pause_origin"],"force_stop")
                    self.assertNotIn("restart_id",result["result"])
                finally:
                    server.shutdown()

    def test_expired_stop(self):
        with jobs.engine.begin() as db:
            db.execute(jobs.tasks.update().values(status="running",error=build_control.STOP,
                result={"files":{"saved":"ok"},"draft":{"unsaved":"bad"}}))
        self.assertEqual(self.client.post("/projects/test/pause").status_code,409)
        with patch.object(jobs.execute,"delay") as send:
            jobs.dispatch()
            send.assert_not_called()
        record=self.status()
        self.assertEqual(record["status"],"paused")
        self.assertEqual(record["result"]["files"],{"saved":"ok"})
        self.assertNotIn("draft",record["result"])

    def test_child_result(self):
        text=json.dumps(dict(name="Example",prompt="Build counter",model="example",parent="missing"))
        with jobs.engine.begin() as db:
            db.execute(jobs.tasks.update().values(text=text))
        with patch.dict(os.environ,TEST_DB=self.url):
            jobs.execute.run("test")
        record=self.status()
        self.assertEqual(record["status"],"failed")
        self.assertIn("Project unavailable",record["error"])
