#!/usr/bin/env python3
"""Checks the reusable images workflow's inputs and normalises its targets. Standard library only.

In the workflow it reads PREFIX, TARGETS, RUST_VERSION, PLAYWRIGHT_VERSION and OWNER from the environment, prints an
`::error::` annotation and exits 1 when an input is wrong, and otherwise appends `targets=` and `registry=` to
$GITHUB_OUTPUT.
"""

from __future__ import annotations

import os
import sys

# The targets of docker-bake.hcl, in the order they are built and named.
TARGETS = ("rust", "js", "docs", "e2e")


def normalise_targets(text: str) -> list[str]:
    """The targets named in `text`, deduplicated, in canonical order, with `rust` added when `e2e` is there (e2e starts from it)."""
    requested = text.split()
    if not requested:
        raise ValueError("targets is empty: name at least one of " + " ".join(TARGETS))
    for name in requested:
        if name not in TARGETS:
            raise ValueError(f"targets: unknown target '{name}'; known: {' '.join(TARGETS)}")
    wanted = set(requested)
    if "e2e" in wanted:
        wanted.add("rust")
    return [name for name in TARGETS if name in wanted]


def validate(*, prefix: str, rust_version: str, playwright_version: str, targets: list[str]) -> None:
    """Raises ValueError, naming the input, when a required input is missing."""
    if not prefix:
        raise ValueError("prefix is not set: it is the start of every image's name, e.g. prefix: myproject-")
    if not rust_version:
        raise ValueError("rust-version is not set: it is the Rust release the images are built on, e.g. 1.100.0")
    if "e2e" in targets and not playwright_version:
        raise ValueError("playwright-version is not set: the e2e target needs it to install Chromium")


def registry(owner: str) -> str:
    """Where GHCR keeps the owner's images: lowercase, ending in a slash."""
    return f"ghcr.io/{owner.lower()}/"


def main() -> int:
    env = os.environ
    try:
        targets = normalise_targets(env.get("TARGETS", ""))
        validate(
            prefix=env.get("PREFIX", ""),
            rust_version=env.get("RUST_VERSION", ""),
            playwright_version=env.get("PLAYWRIGHT_VERSION", ""),
            targets=targets,
        )
    except ValueError as error:
        print(f"::error::{error}")
        return 1
    lines = f"targets={' '.join(targets)}\nregistry={registry(env.get('OWNER', ''))}\n"
    if output := env.get("GITHUB_OUTPUT"):
        with open(output, "a", encoding="utf-8") as f:
            f.write(lines)
    else:
        print(lines, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
