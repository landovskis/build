"""The reusable workflow's input checks (scripts/workflow_inputs.py): `python3 -m unittest discover -s scripts/tests`."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import workflow_inputs  # noqa: E402


class Targets(unittest.TestCase):
    def test_e2e_adds_rust(self) -> None:
        self.assertEqual(workflow_inputs.normalise_targets("js e2e"), ["rust", "js", "e2e"])

    def test_dedupes(self) -> None:
        self.assertEqual(workflow_inputs.normalise_targets("rust rust"), ["rust"])

    def test_canonical_order(self) -> None:
        self.assertEqual(workflow_inputs.normalise_targets("e2e docs js rust"), ["rust", "js", "docs", "e2e"])

    def test_unknown_target_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "php"):
            workflow_inputs.normalise_targets("rust php")

    def test_empty_targets_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "targets"):
            workflow_inputs.normalise_targets("  ")


class Validate(unittest.TestCase):
    def test_valid(self) -> None:
        workflow_inputs.validate(prefix="p-", rust_version="1.100.0", playwright_version="", targets=["rust"])

    def test_missing_rust_version(self) -> None:
        with self.assertRaisesRegex(ValueError, "rust-version"):
            workflow_inputs.validate(prefix="p-", rust_version="", playwright_version="", targets=["rust"])

    def test_missing_prefix(self) -> None:
        with self.assertRaisesRegex(ValueError, "prefix"):
            workflow_inputs.validate(prefix="", rust_version="1.100.0", playwright_version="", targets=["rust"])

    def test_e2e_needs_playwright(self) -> None:
        with self.assertRaisesRegex(ValueError, "playwright-version"):
            workflow_inputs.validate(
                prefix="p-", rust_version="1.100.0", playwright_version="", targets=["rust", "e2e"]
            )

    def test_playwright_not_needed_without_e2e(self) -> None:
        workflow_inputs.validate(prefix="p-", rust_version="1.100.0", playwright_version="", targets=["rust", "js"])


class Prefix(unittest.TestCase):
    def check(self, prefix: str) -> None:
        workflow_inputs.validate(prefix=prefix, rust_version="1.100.0", playwright_version="", targets=["rust"])

    def test_accepts_usual_prefixes(self) -> None:
        for prefix in ("p-", "cityloom-", "a.b_c-1", "0x"):
            self.check(prefix)

    def test_rejects_bad_prefixes(self) -> None:
        for prefix in ("P-", "-p", ".p", "a b", "a/b", "a:b", "a\nb", "p-\n", "é"):
            with self.subTest(prefix=prefix), self.assertRaisesRegex(ValueError, "prefix"):
                self.check(prefix)


class WritableDirs(unittest.TestCase):
    def check(self, **dirs: str) -> None:
        workflow_inputs.validate(
            prefix="p-", rust_version="1.100.0", playwright_version="", targets=["rust"], writable_dirs=dirs
        )

    def test_accepts_plain_relative_paths(self) -> None:
        self.check(**{"rust-writable-dirs": "a b/c d.e target", "js-writable-dirs": ""})

    def test_rejects_bad_entries(self) -> None:
        for bad in ("*", "a/*", "a?", "a[0]", "/etc", "..", "a/../b", "../a", "a/.."):
            with self.subTest(entry=bad), self.assertRaisesRegex(ValueError, "e2e-writable-dirs"):
                self.check(**{"e2e-writable-dirs": f"ok {bad}"})

    def test_dots_inside_a_name_are_fine(self) -> None:
        self.check(**{"rust-writable-dirs": "..foo a..b .cache"})


class Registry(unittest.TestCase):
    def test_registry_lowercases_owner(self) -> None:
        self.assertEqual(workflow_inputs.registry("Landovskis"), "ghcr.io/landovskis/")


class Cli(unittest.TestCase):
    def run_cli(self, **env: str) -> tuple[subprocess.CompletedProcess[str], str]:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "output"
            full = {"PATH": os.environ["PATH"], "GITHUB_OUTPUT": str(out), **env}
            proc = subprocess.run(
                [sys.executable, str(SCRIPTS / "workflow_inputs.py")], env=full, capture_output=True, text=True
            )
            return proc, out.read_text(encoding="utf-8") if out.exists() else ""

    def test_writes_outputs(self) -> None:
        proc, out = self.run_cli(
            PREFIX="p-", TARGETS="js e2e", RUST_VERSION="1.100.0", PLAYWRIGHT_VERSION="1.65.2", OWNER="Landovskis"
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("targets=rust js e2e\n", out)
        self.assertIn("registry=ghcr.io/landovskis/\n", out)

    def test_cli_checks_writable_dirs(self) -> None:
        proc, out = self.run_cli(
            PREFIX="p-", TARGETS="rust", RUST_VERSION="1.100.0", OWNER="o", JS_WRITABLE_DIRS="../x"
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("js-writable-dirs", proc.stdout)
        self.assertEqual(out, "")

    def test_error_annotation_and_exit_code(self) -> None:
        proc, out = self.run_cli(PREFIX="", TARGETS="rust", RUST_VERSION="1.100.0", OWNER="o")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("::error::", proc.stdout)
        self.assertIn("prefix", proc.stdout)
        self.assertEqual(out, "")


if __name__ == "__main__":
    unittest.main()
