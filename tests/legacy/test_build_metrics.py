import os
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import httpx
import sqlalchemy as sa

import build_metrics as metrics


class Measurements(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, FARM_MEASUREMENTS="1")
        env.start()
        self.addCleanup(env.stop)
        self.engine = sa.create_engine("sqlite://")
        self.addCleanup(self.engine.dispose)
        meta = sa.MetaData()
        self.table = metrics.schema(meta)
        meta.create_all(self.engine)

    def simulate(self, *args):
        reply = httpx.Response(200, json=dict(prompt_eval_count=120, eval_count=9,
                                            load_duration=30, eval_duration=90, message="private"))
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda _: metrics.record(reply, time.monotonic()), range(4)))
        metrics.record(None, time.monotonic())
        return dict(status="done", result=dict(passed=True, prompt="private"))

    def test_worker_version_and_history(self):
        m = metrics.run(self.simulate, "task", '{"workspace":"private"}', 1)["_measurement"]
        with self.engine.begin() as db:
            for i, status in enumerate(("done", "paused", "failed")):
                metrics.save(db, self.table, str(i), 1, status, dict(m, wall_ms=100+i), {"passed":True})
            metrics.save(db, self.table, "old", 2, "done",
                         dict(m, version="previous", started=1), {"passed":True})
        data = metrics.report(self.engine, self.table, 7)
        self.assertNotIn("private", str(data))
        row, = data["versions"]
        self.assertEqual((row["runs"], row["passed"], row["paused"], row["wall_ms"]), (3,1,1,100))
        self.assertEqual((row["version"], row["kind"]), (metrics.VERSION,"Workspace"))
        run = data["recent"][0]
        self.assertEqual((run["calls"], run["errors"], run["input"], run["output"]), (5,1,480,36))
        self.assertEqual((run["load_ns"], run["eval_ns"], run["token_samples"]), (120,360,4))
        self.assertEqual(len(metrics.report(self.engine, self.table, 0)["versions"]), 2)

    def test_reset_after_failure_and_opt_out(self):
        with self.assertRaises(RuntimeError):
            metrics.run(lambda *a: self.fail_build(), "x", "{}", 1)
        self.assertIsNone(metrics._active)
        with patch.dict(os.environ, FARM_MEASUREMENTS="0"):
            self.assertNotIn("_measurement", metrics.run(self.simulate, "x", "{}", 1))
        m = metrics.run(lambda *a: dict(status="paused"), "x", "{}", 2)["_measurement"]
        self.assertEqual((m["kind"], m["calls"]), ("Developer",0))

    def fail_build(self):
        raise RuntimeError()
