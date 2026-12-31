"""Simulate Docker CLI startup; no container, network or model is launched."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Installation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        for name in ("setup.sh", "verify-install.sh", "compose.amd.yaml", "compose.nvidia.yaml"):
            shutil.copy(ROOT / name, self.directory / name)
        self.log = self.directory / "docker.log"
        docker = self.directory / "docker"
        docker.write_text(
            '#!/bin/sh\n'
            'printf "%s\\n" "$*" >> "$DOCKER_LOG"\n'
            'case "$*" in *"up -d --build --wait"*) exit "${FAIL_BUILD:-0}";; esac\n'
            'exit 0\n'
        )
        docker.chmod(0o755)
        self.env = dict(os.environ, PATH=f"{self.directory}:{os.environ['PATH']}", DOCKER_LOG=str(self.log))
        for name in ("FARM_PORT", "FARM_OLLAMA_PORT", "AGENT_FARM_MEMORY_DIR", "FAIL_BUILD"):
            self.env.pop(name, None)

    def setup(self, choices="\n\n", **settings):
        return subprocess.run(
            ["bash", "setup.sh"], cwd=self.directory, env=dict(self.env, **settings),
            input=choices, text=True, capture_output=True, timeout=15,
        )

    def test_isolated_installation(self):
        result = self.setup("2\n1\n", FARM_PORT="8082", FARM_OLLAMA_PORT="11435",
                            AGENT_FARM_MEMORY_DIR=str(self.directory / "memory"))
        self.assertEqual(result.returncode, 0, result.stderr)
        config = (self.directory / ".env").read_text()
        self.assertIn("FARM_PORT=8082\n", config)
        self.assertIn("FARM_OLLAMA_PORT=11435\n", config)
        self.assertIn("AGENT_FARM_MEMORY_DIR=", config)
        self.assertEqual((self.directory / ".env").stat().st_mode & 0o777, 0o600)
        self.assertEqual((self.directory / "compose.override.yaml").read_bytes(),
                         (ROOT / "compose.amd.yaml").read_bytes())
        calls = self.log.read_text()
        self.assertIn("ollama pull qwen3:8b", calls)
        self.assertIn("inspect ping", calls)
        self.assertIn("smoke_developer.py", calls)
        self.assertIn("smoke_python.py", calls)
        self.assertNotIn("unittest", calls)

    def test_invalid_port_does_not_create_config(self):
        result = self.setup(FARM_PORT="11434")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.directory / ".env").exists())

    def test_existing_config_is_not_overwritten(self):
        config = self.directory / ".env"
        config.write_text("KEEP=1\n")
        result = self.setup()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(config.read_text(), "KEEP=1\n")

    def test_interrupted_build_preserves_configuration(self):
        result = self.setup(FAIL_BUILD="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue((self.directory / ".env").exists())
        self.assertIn("Configuration and data were preserved", result.stderr)
        self.assertNotIn("smoke_developer.py", self.log.read_text())


if __name__ == "__main__":
    unittest.main()
