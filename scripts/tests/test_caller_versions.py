"""The versions read from the caller's script (scripts/caller_versions.py): `python3 -m unittest discover -s scripts/tests`."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import caller_versions  # noqa: E402


class Parse(unittest.TestCase):
    def test_reads_each_known_version(self) -> None:
        self.assertEqual(
            caller_versions.parse("rust=1.100.0\nwasm-bindgen=0.2.130\n\nplaywright=1.65.2\n"),
            {"RUST_VERSION": "1.100.0", "WASM_BINDGEN_VERSION": "0.2.130", "PLAYWRIGHT_VERSION": "1.65.2"},
        )

    def test_one_version_is_enough(self) -> None:
        self.assertEqual(caller_versions.parse("rust=1.100.0\n"), {"RUST_VERSION": "1.100.0"})

    def test_rejects_what_is_not_a_known_version(self) -> None:
        for text in ("ruby=3.0.0", "rust", "rust=", "rust=1 2", "rust=$(id)", "rust=1.0.0\nrust=1.0.1", "PATH=/tmp", ""):
            with self.subTest(text=text), self.assertRaises(ValueError):
                caller_versions.parse(text)


class Cli(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "caller"
        (self.root / "ci").mkdir(parents=True)
        self.env_file = Path(tmp.name) / "env"
        self.env_file.touch()

    def script(self, body: str) -> None:
        path = self.root / "ci" / "versions.sh"
        path.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
        path.chmod(0o755)

    def run_cli(self, script: str = "ci/versions.sh", **env: str) -> subprocess.CompletedProcess[str]:
        full = {"PATH": os.environ["PATH"], "GITHUB_ENV": str(self.env_file), "VERSIONS_SCRIPT": script, **env}
        return subprocess.run(
            [sys.executable, str(SCRIPTS / "caller_versions.py"), str(self.root)], env=full, capture_output=True, text=True
        )

    def test_the_versions_reach_the_later_steps(self) -> None:
        self.script("echo rust=1.100.0; echo playwright=1.65.2")
        proc = self.run_cli()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(self.env_file.read_text(), "RUST_VERSION=1.100.0\nPLAYWRIGHT_VERSION=1.65.2\n")

    def test_an_input_that_is_given_wins(self) -> None:
        self.script("echo rust=1.100.0; echo playwright=1.65.2")
        self.assertEqual(self.run_cli(RUST_VERSION="1.99.0", PLAYWRIGHT_VERSION="").returncode, 0)
        self.assertEqual(self.env_file.read_text(), "PLAYWRIGHT_VERSION=1.65.2\n")

    def test_it_runs_from_the_callers_checkout(self) -> None:
        (self.root / "version.txt").write_text("1.100.0")
        self.script('echo "rust=$(cat version.txt)"')
        self.assertEqual(self.run_cli().returncode, 0)
        self.assertEqual(self.env_file.read_text(), "RUST_VERSION=1.100.0\n")

    def test_the_script_is_not_told_where_the_steps_commands_go(self) -> None:
        # A script that also writes to GITHUB_OUTPUT when it is set, as a step of its own would, just prints here.
        self.script('echo "rust=1.100.0"; [ -z "$GITHUB_ENV$GITHUB_OUTPUT$GITHUB_PATH$GITHUB_STATE" ]')
        proc = self.run_cli(GITHUB_OUTPUT="/o", GITHUB_PATH="/p", GITHUB_STATE="/s")
        self.assertEqual(proc.returncode, 0, proc.stdout)

    def test_a_wrong_path_or_a_failing_script_stops_the_run(self) -> None:
        self.script("echo rust=1.100.0; echo broken >&2; exit 3")
        for path, said in (("ci/versions.sh", "exit code 3"), ("ci/none.sh", "ci/none.sh"), ("../x", "'..'"), ("/bin/sh", "absolute")):
            with self.subTest(path=path):
                proc = self.run_cli(path)
                self.assertEqual(proc.returncode, 1)
                self.assertIn("::error::versions-script", proc.stdout)
                self.assertIn(said, proc.stdout)
                self.assertEqual(self.env_file.read_text(), "")


class Workflow(unittest.TestCase):
    def test_the_versions_are_read_before_they_are_used(self) -> None:
        text = (ROOT / ".github" / "workflows" / "images.yml").read_text(encoding="utf-8")
        steps = [text.index(s) for s in ("path: caller\n", "run: scripts/caller_versions.py caller", "run: scripts/workflow_inputs.py", "scripts/image_tag.py \\\n")]
        self.assertEqual(steps, sorted(steps))
        self.assertEqual(text.count("if: inputs.versions-script != ''"), 2)


if __name__ == "__main__":
    unittest.main()
