#!/usr/bin/env python3
"""Checks the reusable images workflow's inputs and normalises its targets. Standard library only.

In the workflow it reads PREFIX, TARGETS, RUST_VERSION, NODE_VERSION, SCCACHE_VERSION, JUST_VERSION, PLAYWRIGHT_VERSION,
OWNER and the *_WRITABLE_DIRS from the environment, prints an `::error::` annotation and exits 1 when an input is wrong,
and otherwise appends `targets=` and `registry=` to $GITHUB_OUTPUT.
"""

from __future__ import annotations

import os
import re
import sys

# The targets of docker-bake.hcl, in the order they are built and named.
TARGETS = ("rust", "js", "docs", "e2e")

# What an image name may start with: lowercase, as OCI repository names are (ghcr.io/<owner>/<prefix><target>).
PREFIX = re.compile(r"[a-z0-9][a-z0-9._-]*")

# A pinned tool version: MAJOR.MINOR.PATCH, optionally with a pre-release. A shorter one (`26`, `0.22`) would be a
# moving Docker tag or a Cargo requirement, so a rebuild could get another version.
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?")

# The targets that need each pinned version: Node for the images with Node, sccache and just for the Rust image (which
# e2e starts from; normalise_targets adds it).
PINNED_VERSIONS = {
    "node-version": ("js", "docs", "e2e"),
    "sccache-version": ("rust",),
    "just-version": ("rust",),
}

# The writable-dirs inputs and the environment variables they arrive in.
WRITABLE_DIRS = {
    "rust-writable-dirs": "RUST_WRITABLE_DIRS",
    "js-writable-dirs": "JS_WRITABLE_DIRS",
    "docs-writable-dirs": "DOCS_WRITABLE_DIRS",
    "e2e-writable-dirs": "E2E_WRITABLE_DIRS",
}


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


def validate_writable_dirs(name: str, text: str) -> None:
    """Raises ValueError, naming the input `name`, unless every entry of `text` is a plain path relative to /src."""
    for entry in text.split():
        if any(c in entry for c in "*?["):
            raise ValueError(f"{name}: '{entry}' has a glob character (* ? [); name each folder")
        if entry.startswith("/"):
            raise ValueError(f"{name}: '{entry}' is absolute; folders are relative to /src")
        if ".." in entry.split("/"):
            raise ValueError(f"{name}: '{entry}' has a '..' segment; folders stay under /src")


def validate_version(name: str, text: str, targets: list[str]) -> None:
    """Raises ValueError, naming the input `name`, when a target needs it and it is empty, or when it is not a full version."""
    if not text:
        needed_by = [t for t in PINNED_VERSIONS[name] if t in targets]
        if needed_by:
            raise ValueError(f"{name} is empty, but the targets {' '.join(needed_by)} need it; leave the input out for this release's default")
        return
    if not VERSION.fullmatch(text):
        raise ValueError(f"{name} '{text}' is not a full version (MAJOR.MINOR.PATCH, e.g. 1.2.3), so a rebuild could get another one")


def validate(
    *,
    prefix: str,
    rust_version: str,
    playwright_version: str,
    targets: list[str],
    node_version: str,
    sccache_version: str,
    just_version: str,
    writable_dirs: dict[str, str] | None = None,
) -> None:
    """Raises ValueError, naming the input, when an input is missing or malformed."""
    if not prefix:
        raise ValueError("prefix is not set: it is the start of every image's name, e.g. prefix: myproject-")
    if not PREFIX.fullmatch(prefix):
        raise ValueError(f"prefix '{prefix}' is not valid: use lowercase letters, digits, '.', '_' and '-', starting with a letter or digit")
    if not rust_version:
        raise ValueError("rust-version is not set: it is the Rust release the images are built on, e.g. 1.100.0")
    if "e2e" in targets and not playwright_version:
        raise ValueError("playwright-version is not set: the e2e target needs it to install Chromium")
    validate_version("node-version", node_version, targets)
    validate_version("sccache-version", sccache_version, targets)
    validate_version("just-version", just_version, targets)
    for name, text in (writable_dirs or {}).items():
        validate_writable_dirs(name, text)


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
            node_version=env.get("NODE_VERSION", ""),
            sccache_version=env.get("SCCACHE_VERSION", ""),
            just_version=env.get("JUST_VERSION", ""),
            writable_dirs={name: env.get(var, "") for name, var in WRITABLE_DIRS.items()},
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
