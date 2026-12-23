# Toolchain images

Four toolchain images, so that a project can be built and tested without installing its tools on the host. Each one
holds tools only. The caller's checkout is mounted at `/src` and the usual commands run inside the container. Nothing of
a checkout is built into an image: every input is a build arg, set through the bake file's variables.

| Image  | Dockerfile        | What it holds                                                                                                                                         | For                                   |
| ------ | ----------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------- |
| `rust` | `rust.Dockerfile` | Rust, the `wasm32-unknown-unknown` target, rustfmt, clippy, `wasm-bindgen-cli` (when a version is given), `just`, `sccache`, procps (`kill`); no Node | building, formatting and testing Rust |
| `js`   | `js.Dockerfile`   | Node at `NODE_VERSION`                                                                                                                                | `npm ci` and scripts                  |
| `docs` | `docs.Dockerfile` | Node at `NODE_VERSION`, Python 3                                                                                                                      | a documentation site and its checks   |
| `e2e`  | `e2e.Dockerfile`  | everything in `rust`, plus Node at `NODE_VERSION` with npm, and Chromium's headless shell at the build that the given Playwright expects                               | browser tests                         |

An image is named `${REGISTRY}${PREFIX}<rust|js|docs|e2e>:${TAG}`.

## Variables

Bake reads each from the environment.

| Variable               | Default            | What it changes                                                                                                    |
| ---------------------- | ------------------ | ------------------------------------------------------------------------------------------------------------------ |
| `REGISTRY`             | empty              | Start of every image reference, including its trailing `/`, e.g. `ghcr.io/owner/`. Empty: local images.            |
| `TAG`                  | `latest`           | Tag of every image.                                                                                                |
| `PREFIX`               | required           | Start of every image's name, after the registry, e.g. `myproject-`.                                                |
| `SOURCE`               | empty              | Repository URL for the `org.opencontainers.image.source` label, which links a GHCR package to it. Empty: no label. |
| `RUST_VERSION`         | required           | The Rust release the `rust` and `e2e` images are built on.                                                         |
| `NODE_VERSION`         | `26.15.1`          | Node release of `js`, `docs` and `e2e`, as a full version: the `node:<version>-slim` image they start from.        |
| `SCCACHE_VERSION`      | `0.22.0`           | Version of `sccache` installed in `rust` (and so `e2e`), with `cargo install --version … --locked`.                |
| `JUST_VERSION`         | `1.60.0`           | Version of `just` installed in `rust` (and so `e2e`), with `cargo install --version … --locked`.                   |
| `WASM_BINDGEN_VERSION` | empty              | Version of `wasm-bindgen-cli` to install; it must match the project's `wasm-bindgen` crate. Empty: not installed.  |
| `PLAYWRIGHT_VERSION`   | required for `e2e` | Playwright version whose Chromium build the `e2e` image installs. The `e2e` build fails when it is empty.          |
| `RUST_WRITABLE_DIRS`   | empty              | Space-separated folders under `/src` made writable by any user (mode `1777`) in `rust`, and so in `e2e`.           |
| `JS_WRITABLE_DIRS`     | empty              | The same, in `js`.                                                                                                 |
| `DOCS_WRITABLE_DIRS`   | empty              | The same, in `docs`.                                                                                               |
| `E2E_WRITABLE_DIRS`    | empty              | The same, in `e2e`, in addition to `RUST_WRITABLE_DIRS`.                                                           |

`NODE_VERSION`, `SCCACHE_VERSION` and `JUST_VERSION` default to this release's versions, the same as the reusable
workflow's input defaults, so that the same variables always build the same tools. An empty value replaces the default,
and the image that needs it fails to build.

The writable folders are for the volumes that a run mounts over a checkout's folders (such as `node_modules` or
`target`, whose host files may be another platform's): a volume takes its owner from the image's directory, so a run
with `--user` can write to it. Each entry is a plain relative path under `/src`: no globs and no `..`.

## Building

From the repository root:

```bash
PREFIX=myproject- RUST_VERSION=1.100.0 docker buildx bake rust js docs
PREFIX=myproject- RUST_VERSION=1.100.0 PLAYWRIGHT_VERSION=1.65.2 docker buildx bake
```

The second builds all four images, and builds `rust` before `e2e`, which starts from it. To build the e2e image on its
own with `docker build`, point it at a Rust image that is already built:
`docker build -t myproject-e2e --build-context rust=docker-image://myproject-rust --build-arg NODE_VERSION=26.15.1 --build-arg PLAYWRIGHT_VERSION=1.65.2 -f dockerfiles/e2e.Dockerfile .`
(a plain `docker build` has no bake defaults, so it gives `NODE_VERSION` itself).

`scripts/smoke.sh` checks the built images.
