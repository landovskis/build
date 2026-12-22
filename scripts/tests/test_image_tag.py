"""The toolchain images' tag (scripts/image_tag.py): `python3 -m unittest discover -s scripts/tests`.

Callers pull the images from GHCR by this tag and build them only when it is missing, so the tag must move with exactly
what the images are built from: the Dockerfiles, the bake file and the content variables. A change to anything else
(Markdown, the README) must keep it, or every caller would build the images again.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import image_tag  # noqa: E402


class ImageTag(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        (self.root / "dockerfiles").mkdir()
        (self.root / "dockerfiles" / "rust.Dockerfile").write_text("FROM rust:1.100.0-slim\n", encoding="utf-8")
        (self.root / "dockerfiles" / "README.md").write_text("# Images\n", encoding="utf-8")
        (self.root / "docker-bake.hcl").write_text('target "rust" {}\n', encoding="utf-8")

    def tag(self, values: dict[str, str] | None = None) -> str:
        return image_tag.image_tag(self.root, values or {})

    def test_is_16_hex(self):
        self.assertRegex(self.tag(), r"^[0-9a-f]{16}$")

    def test_stable(self):
        self.assertEqual(self.tag({"RUST_VERSION": "1.100.0"}), self.tag({"RUST_VERSION": "1.100.0"}))

    def test_dockerfile_moves_tag(self):
        before = self.tag()
        (self.root / "dockerfiles" / "rust.Dockerfile").write_text("FROM rust:1.101.0-slim\n", encoding="utf-8")
        self.assertNotEqual(before, self.tag())

    def test_bake_file_moves_tag(self):
        before = self.tag()
        (self.root / "docker-bake.hcl").write_text('target "rust" { args = {} }\n', encoding="utf-8")
        self.assertNotEqual(before, self.tag())

    def test_markdown_does_not_move_tag(self):
        before = self.tag()
        (self.root / "dockerfiles" / "README.md").write_text("# Images\n\nMore words.\n", encoding="utf-8")
        (self.root / "README.md").write_text("# build\n", encoding="utf-8")
        self.assertEqual(before, self.tag())

    def test_each_content_var_moves_tag(self):
        before = self.tag()
        for name in image_tag.CONTENT_VARS:
            with self.subTest(name=name):
                self.assertNotEqual(before, self.tag({name: "x"}))

    def test_missing_bake_file_fails(self):
        (self.root / "docker-bake.hcl").unlink()
        with self.assertRaises(SystemExit) as caught:
            self.tag()
        self.assertIn("docker-bake.hcl", str(caught.exception))

    def test_cli_missing_bake_file_fails(self):
        (self.root / "docker-bake.hcl").unlink()
        result = self.run_cli()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("docker-bake.hcl", result.stderr)

    def run_cli(self, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        clean = {k: v for k, v in os.environ.items() if k != "GITHUB_OUTPUT"}
        return subprocess.run(
            [sys.executable, str(SCRIPTS / "image_tag.py"), "--root", str(self.root), *args],
            capture_output=True,
            text=True,
            env={**clean, **(env or {})},
        )

    def test_cli_rejects_unknown_var(self):
        result = self.run_cli("--set", "PREFIX=a")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("PREFIX", result.stderr)

    def test_cli_rejects_malformed_set(self):
        result = self.run_cli("--set", "RUST_VERSION")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("NAME=VALUE", result.stderr)

    def test_cli_rejects_newline_in_value(self):
        result = self.run_cli("--set", "RUST_VERSION=1.100.0\nWASM_BINDGEN_VERSION=9")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("RUST_VERSION", result.stderr)
        self.assertIn("newline", result.stderr)

    def test_cli_set_matches_function(self):
        result = self.run_cli("--set", "RUST_VERSION=1.100.0")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), self.tag({"RUST_VERSION": "1.100.0"}))

    def test_cli_writes_github_output(self):
        with tempfile.NamedTemporaryFile("r+", encoding="utf-8") as out:
            result = self.run_cli(env={"GITHUB_OUTPUT": out.name})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(out.read().endswith(f"tag={result.stdout.strip()}\n"))


if __name__ == "__main__":
    unittest.main()
