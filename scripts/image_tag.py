#!/usr/bin/env python3
"""Prints the tag of the toolchain images of dockerfiles/ (`.github/workflows/images.yml`).

    scripts/image_tag.py [--root <checkout>] [--set NAME=VALUE ...]

Callers pull ghcr.io/<owner>/<image>:<tag> and build the images only when that tag is missing, so the tag is a hash of
exactly what they are built from:

    every file under dockerfiles/ but its Markdown (the README does not change an image)
    docker-bake.hcl (required)
    the content variables (CONTENT_VARS), as `NAME=VALUE` lines in that fixed order; one not given counts as empty

Nothing else moves it. When GITHUB_OUTPUT is set, `tag=<tag>` is also written there. Standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
from pathlib import Path

# The inputs of an image that are not in the checkout: tool versions and the folders each image makes writable.
CONTENT_VARS = (
    "RUST_VERSION",
    "NODE_VERSION",
    "SCCACHE_VERSION",
    "JUST_VERSION",
    "WASM_BINDGEN_VERSION",
    "PLAYWRIGHT_VERSION",
    "RUST_WRITABLE_DIRS",
    "JS_WRITABLE_DIRS",
    "DOCS_WRITABLE_DIRS",
    "E2E_WRITABLE_DIRS",
)


def image_tag(root: Path, values: dict[str, str]) -> str:
    """The first 16 hex characters of a sha256 over the Dockerfiles, the bake file and the content variables."""
    digest = hashlib.sha256()
    files = {
        p.relative_to(root).as_posix(): p
        for p in (root / "dockerfiles").rglob("*")
        if p.is_file() and p.suffix != ".md"
    }
    bake = root / "docker-bake.hcl"
    if not bake.is_file():
        raise SystemExit(f"image_tag.py: no docker-bake.hcl under {root}")
    files[bake.relative_to(root).as_posix()] = bake
    for name in sorted(files):
        digest.update(name.encode() + b"\0")
        digest.update(files[name].read_bytes() + b"\0")
    for name in CONTENT_VARS:
        digest.update(f"{name}={values.get(name, '')}\n".encode())
    return digest.hexdigest()[:16]


def parse_values(pairs: list[str]) -> dict[str, str]:
    values: dict[str, str] = {}
    for pair in pairs:
        name, sep, value = pair.partition("=")
        if not sep:
            raise SystemExit(f"image_tag.py: --set wants NAME=VALUE, got '{pair}'")
        if name not in CONTENT_VARS:
            raise SystemExit(f"image_tag.py: unknown variable {name}; known: {', '.join(CONTENT_VARS)}")
        if "\n" in value or "\r" in value:
            raise SystemExit(f"image_tag.py: the value of {name} has a newline")
        values[name] = value
    return values


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--set", dest="pairs", action="append", default=[], metavar="NAME=VALUE")
    args = parser.parse_args()
    tag = image_tag(args.root, parse_values(args.pairs))
    print(tag)
    if output := os.environ.get("GITHUB_OUTPUT"):
        with open(output, "a", encoding="utf-8") as f:
            f.write(f"tag={tag}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
