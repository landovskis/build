#!/usr/bin/env python3
"""Reads the versions a caller keeps in its own files, by running the script it names (the `versions-script` input).

    VERSIONS_SCRIPT=<path> scripts/caller_versions.py <caller's checkout>

The script prints `key=value` lines, the keys being those of VERSIONS. Each version whose input was left empty is written
to $GITHUB_ENV under the name the later steps read; an input that was given wins. It prints an `::error::` annotation and
exits 1 when the path or the output is wrong or the script fails. Standard library only.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

# What the script may print, and the environment variable each reaches the later steps in.
VERSIONS = {
    "rust": "RUST_VERSION",
    "wasm-bindgen": "WASM_BINDGEN_VERSION",
    "playwright": "PLAYWRIGHT_VERSION",
}
VALUE = re.compile(r"[0-9A-Za-z.+-]+")

# The files a step's commands go to: the script only prints.
COMMAND_FILES = ("GITHUB_ENV", "GITHUB_OUTPUT", "GITHUB_PATH", "GITHUB_STATE", "GITHUB_STEP_SUMMARY")


def parse(text: str) -> dict[str, str]:
    """The versions in the script's output, by environment variable."""
    found: dict[str, str] = {}
    for line in filter(None, text.splitlines()):
        key, _, value = line.partition("=")
        if key not in VERSIONS:
            raise ValueError(f"printed '{line}'; it may print only {', '.join(f'{k}=<version>' for k in VERSIONS)}")
        if not VALUE.fullmatch(value):
            raise ValueError(f"printed '{line}', whose value is not a version")
        if VERSIONS[key] in found:
            raise ValueError(f"printed {key} twice")
        found[VERSIONS[key]] = value
    if not found:
        raise ValueError("printed no version")
    return found


def read(root: Path, script: str) -> dict[str, str]:
    """Runs `script`, a path in the checkout `root`, from there, and parses what it prints."""
    if script.startswith("/"):
        raise ValueError("is absolute; it is relative to the caller's checkout")
    if ".." in script.split("/"):
        raise ValueError("has a '..' segment; it stays in the caller's checkout")
    env = {k: v for k, v in os.environ.items() if k not in COMMAND_FILES}
    try:
        proc = subprocess.run([str((root / script).resolve())], cwd=root, env=env, stdout=subprocess.PIPE, text=True)
    except OSError as error:
        raise ValueError(f"could not be run: {error.strerror}") from error
    if proc.returncode:
        raise ValueError(f"failed with exit code {proc.returncode}")
    return parse(proc.stdout)


def main() -> int:
    script = os.environ.get("VERSIONS_SCRIPT", "")
    try:
        versions = read(Path(sys.argv[1]), script)
    except ValueError as error:
        print(f"::error::versions-script {script}: {error}")
        return 1
    lines = "".join(f"{name}={value}\n" for name, value in versions.items() if not os.environ.get(name))
    print(lines, end="")
    if output := os.environ.get("GITHUB_ENV"):
        with open(output, "a", encoding="utf-8") as f:
            f.write(lines)
    return 0


if __name__ == "__main__":
    sys.exit(main())
