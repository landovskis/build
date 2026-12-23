"""What the Dockerfiles must keep doing: `python3 -m unittest discover -s scripts/tests`."""

from __future__ import annotations

import unittest
from pathlib import Path

DOCKERFILES = Path(__file__).resolve().parents[2] / "dockerfiles"


class E2eImage(unittest.TestCase):
    def test_only_the_headless_shell_is_installed(self) -> None:
        # Playwright runs headless tests in the shell; the full browser is about 200 MB more to pull for each job.
        text = (DOCKERFILES / "e2e.Dockerfile").read_text(encoding="utf-8")
        self.assertIn("install --with-deps --only-shell chromium", text)


if __name__ == "__main__":
    unittest.main()
