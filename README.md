# build

Shared build infrastructure: the generic toolchain Dockerfiles and the reusable CI workflow that builds, caches and publishes them, so that every project builds in the same images instead of keeping its own copy.

## Images

Four images hold the tools to build and test a project without installing them on the host: `rust`, `js`, `docs` and `e2e` (the Rust image plus Node and Chromium's headless shell). They hold tools only; a project's checkout is mounted at `/src`. Nothing in this repository is specific to one project: every project-specific input is a variable. [`dockerfiles/README.md`](dockerfiles/README.md) lists what each image holds and every variable.

An image is named `ghcr.io/<owner>/<prefix><rust|js|docs|e2e>:<tag>`. The tag is a hash of what the image is built from (the Dockerfiles, the bake file and the version and folder inputs), so a caller's images are rebuilt only when one of those changes.

## Calling the workflow

[`images.yml`](.github/workflows/images.yml) builds the images the caller asks for, unless GHCR already has them at the tag, and publishes them under the caller's owner. The caller's job needs `packages: write`:

```yaml
jobs:
  images:
    permissions:
      contents: read
      packages: write
    uses: landovskis/build/.github/workflows/images.yml@<sha> # v1.1.0
    with:
      prefix: myproject-
      rust-version: 1.100.0
      wasm-bindgen-version: 0.2.130
      playwright-version: 1.65.2
      rust-writable-dirs: target node_modules .tools
      js-writable-dirs: node_modules
      docs-writable-dirs: website/node_modules
      e2e-writable-dirs: tests/e2e/node_modules

  test:
    needs: images
    runs-on: ubuntu-26.04
    container: ${{ needs.images.outputs.registry }}myproject-rust:${{ needs.images.outputs.tag }}
    steps:
      - run: cargo test
```

Pin `<sha>` to the commit of a release tag, with the tag in a comment, as above.

### Inputs

All inputs are strings.

| Input                  | Default             | What it sets                                                                                                  |
| ---------------------- | ------------------- | ------------------------------------------------------------------------------------------------------------- |
| `prefix`               | required            | Start of every image's name, after the registry.                                                              |
| `targets`              | `rust js docs e2e`  | The images to build, space-separated. `e2e` starts from `rust`, so asking for it adds `rust`.                 |
| `rust-version`         | required            | The Rust release the `rust` and `e2e` images are built on.                                                    |
| `versions-script`      | empty               | Path, in the caller's repository, of a script that prints the versions the caller keeps in its own files.     |
| `node-version`         | `26.15.1`           | Node release of `js`, `docs` and `e2e` (the `node` image's tag, without `-slim`).                             |
| `sccache-version`      | `0.22.0`            | Version of `sccache` to install in `rust` (and so `e2e`).                                                     |
| `just-version`         | `1.60.0`            | Version of `just` to install in `rust` (and so `e2e`).                                                        |
| `wasm-bindgen-version` | empty               | Version of `wasm-bindgen-cli` to install; it must match the project's `wasm-bindgen` crate. Empty: none.      |
| `playwright-version`   | required for `e2e`  | Playwright version whose Chromium build the `e2e` image installs.                                             |
| `rust-writable-dirs`   | empty               | Space-separated folders under `/src` made writable by any user in `rust` (and so `e2e`). Plain relative paths. |
| `js-writable-dirs`     | empty               | The same, in `js`.                                                                                            |
| `docs-writable-dirs`   | empty               | The same, in `docs`.                                                                                          |
| `e2e-writable-dirs`    | empty               | The same, in `e2e`, in addition to `rust-writable-dirs`.                                                      |
| `source`               | empty               | Repository URL for the `org.opencontainers.image.source` label, which links a GHCR package to it.             |

`versions-script` saves the caller a job that would only read versions and pass them on. The script is run from the root of the caller's checkout and prints any of `rust=<version>`, `wasm-bindgen=<version>` and `playwright=<version>`, one a line, and nothing else. Each is used when the input of that name is empty, so a caller with a script can leave `rust-version` and `playwright-version` out. The script runs in the job that may push packages, so point it only at code you would let do that.

The run fails, naming the input, when `prefix` or `rust-version` is empty, when `targets` names anything but `rust`, `js`, `docs` or `e2e`, when `e2e` is a target and `playwright-version` is empty, or when `node-version`, `sccache-version` or `just-version` is not a full `MAJOR.MINOR.PATCH` version, or is empty while a target needs it.

`node-version`, `sccache-version` and `just-version` default to the latest stable versions when the release was cut, so a caller pinned to a release builds the same tools every time its images are rebuilt; a later release may move the defaults, which changes the tag. Set them to move on without waiting for a release, or to stay on older versions. They are part of the tag, like every version input.

### Outputs

| Output     | What it is                                                                       |
| ---------- | -------------------------------------------------------------------------------- |
| `tag`      | The images' tag, the same for every target.                                      |
| `registry` | Where they are: `ghcr.io/<owner>/`, with the owner in lowercase, ending in `/`. |

An image's reference is `<registry><prefix><target>:<tag>`.

A pull request from a fork has a token that cannot push packages. It can use only images that a maintainer's run has already pushed; when they are missing, the run fails with a message saying so.

The `e2e` image has Chromium's headless shell only, which is what Playwright runs headless tests in. A test that sets `channel` or runs headed needs the full browser, which the image does not have.

## Building locally

From a checkout of this repository, with the same variables as the workflow's inputs, in capitals:

```bash
PREFIX=myproject- RUST_VERSION=1.100.0 docker buildx bake rust js docs
PREFIX=myproject- RUST_VERSION=1.100.0 WASM_BINDGEN_VERSION=0.2.130 PLAYWRIGHT_VERSION=1.65.2 docker buildx bake
```

`NODE_VERSION`, `SCCACHE_VERSION` and `JUST_VERSION` default to the same versions as the workflow's inputs. The images are `myproject-<target>:latest`; `REGISTRY` and `TAG` change that. `scripts/smoke.sh` checks the built images (its header says how), and `scripts/image_tag.py` prints the tag the workflow would use. The tests run with `python3 -m unittest discover -s scripts/tests`. See [`dockerfiles/README.md`](dockerfiles/README.md) for all the variables.

## Versioning

Releases are tags `v1.0.0`, `v1.1.0`, … of this repository; there is no moving `v1` tag. A caller pins the workflow by the commit SHA of a tag and notes the tag in a comment (`@<sha> # v1.0.0`), and moves to a new release by changing both. A change to a Dockerfile or the bake file, or to the default `node-version`, `sccache-version` or `just-version`, changes every caller's image tag, so callers rebuild their images on moving to a release that has one. The Rust and Node base images are pinned by version tag, not by digest, so a rebuild can still pick up the Debian updates their maintainers push under the same tag; the tools in them do not change.
