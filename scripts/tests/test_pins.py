"""The pinned versions and content variables agree across files: `python3 -m unittest discover -s scripts/tests`.

NODE_VERSION, SCCACHE_VERSION and JUST_VERSION are pinned in three places: docker-bake.hcl's defaults (local builds),
the reusable workflow's input defaults (callers) and the CI smoke job's expected versions. And the image tag must hash
every bake variable that reaches an image, which the workflow passes to scripts/image_tag.py one by one. A release that
moves one place and not another would build images whose tools differ from what the tag and the smoke checks say.
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import image_tag  # noqa: E402

# Bake variables that name or label the images rather than change what is in them.
NOT_CONTENT = {"REGISTRY", "TAG", "PREFIX", "SOURCE"}

# The pinned variables and the reusable workflow's inputs that set them.
PINNED = {"NODE_VERSION": "node-version", "SCCACHE_VERSION": "sccache-version", "JUST_VERSION": "just-version"}


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def bake_variables() -> dict[str, str]:
    """Every `variable "NAME" { default = "VALUE" ... }` of docker-bake.hcl, as NAME: VALUE."""
    return dict(re.findall(r'^variable "(\w+)" \{\n  default = "([^"]*)"$', read("docker-bake.hcl"), re.M))


def workflow_input_default(name: str) -> str:
    """The default of one input of images.yml (inputs are indented six spaces, their keys eight)."""
    match = re.search(rf'^      {re.escape(name)}:\n(?:        .*\n)*?        default: "?([^"\n]*)"?$', read(".github/workflows/images.yml"), re.M)
    if not match:
        raise AssertionError(f"images.yml has no default for the input {name}")
    return match.group(1)


def smoke_env(name: str) -> str:
    """The value of one variable in ci.yml's smoke job environment."""
    smoke = read(".github/workflows/ci.yml").split("\n  smoke:\n", 1)[1]
    match = re.search(rf"^      {re.escape(name)}: (\S+)$", smoke, re.M)
    if not match:
        raise AssertionError(f"ci.yml's smoke job does not set {name}")
    return match.group(1)


class Pins(unittest.TestCase):
    def test_bake_defaults_are_full_versions(self) -> None:
        variables = bake_variables()
        for name in PINNED:
            with self.subTest(name=name):
                self.assertRegex(variables.get(name, ""), r"^[0-9]+\.[0-9]+\.[0-9]+$")

    def test_workflow_defaults_match_bake(self) -> None:
        variables = bake_variables()
        for name, input_name in PINNED.items():
            with self.subTest(name=name):
                self.assertEqual(workflow_input_default(input_name), variables[name])

    def test_smoke_expects_the_defaults(self) -> None:
        variables = bake_variables()
        for name in PINNED:
            with self.subTest(name=name):
                self.assertEqual(smoke_env(name), variables[name])


class ContentVars(unittest.TestCase):
    def test_every_bake_content_variable_is_hashed(self) -> None:
        self.assertEqual(set(image_tag.CONTENT_VARS), set(bake_variables()) - NOT_CONTENT)

    def test_workflow_passes_every_content_variable(self) -> None:
        passed = re.findall(r'--set "(\w+)=\$\1"', read(".github/workflows/images.yml"))
        self.assertEqual(passed, list(image_tag.CONTENT_VARS))


if __name__ == "__main__":
    unittest.main()
