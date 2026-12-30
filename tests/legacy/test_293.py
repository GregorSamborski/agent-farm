import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import farm_memory as m


class Memory(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, AGENT_FARM_MEMORY_DIR=tmp.name)
        env.start()
        self.addCleanup(env.stop)

    def test_scope_and_budget(self):
        path, empty = m.start("a", {}, {}.get)
        self.assertFalse(empty)
        (path / "PROJECT.md").write_text("private" * 100)
        (m.root() / "global/RULES.md").write_text("shared")
        other, notes = m.start("b", {}, {}.get)
        self.assertNotEqual(path, other)
        self.assertIn("shared", notes)
        self.assertNotIn("private", notes)
        same, notes = m.start("c", {"retry_of":"b"}, {"b":{"parent":"a"}, "a":{"name":"A"}}.get)
        self.assertEqual(path, same)
        self.assertIn("private", notes)
        self.assertLess(len(notes), 240)
        self.assertEqual(len((path / "PROJECT.md").read_text()), 700)

    def test_parallel_workspace(self):
        def run(i):
            path, _ = m.start(str(i), {"workspace":"abc"}, {}.get)
            m.finish(path, str(i), 1, {"prompt":"goal"}, dict(status="paused",
                result={"tickets":[{"status":"queued","task":"next"}]}))
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(run, range(16)))
        path, notes = m.start("new", {"workspace":"abc"}, {}.get)
        self.assertEqual(len(list((path / "logs").glob("*.md"))), 16)
        self.assertIn("next", notes)
        self.assertIn("paused", notes)

    def test_invalid_key(self):
        with self.assertRaises(ValueError):
            m.project_key("x", {"workspace":"../escape"}, {}.get)

    def test_context_reset(self):
        data = {"ticket":"job"}
        token = m.current.set("test note")
        try:
            self.assertIn("farm_history", m.with_notes(data))
        finally:
            m.current.reset(token)
        self.assertEqual(m.with_notes(data), {"ticket":"job"})
