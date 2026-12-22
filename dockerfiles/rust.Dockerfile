# The Rust toolchain: what a project needs to build, format and test Rust (and, optionally, wasm-bindgen), with the
# caller's checkout mounted at /src (see dockerfiles/README.md). Nothing of the checkout is built into the image, and it
# has no Node. Built from the shared repository root, from which nothing is copied: every input is a build arg.

# The Rust release the image is built on. Required: the bake file (or `--build-arg`) must give it.
ARG RUST_VERSION

FROM rust:${RUST_VERSION}-slim
# The wasm-bindgen-cli version, which must match the project's wasm-bindgen crate exactly. Empty: not installed.
ARG WASM_BINDGEN_VERSION=""
# Space-separated folders under /src that are made writable by any user (see the last RUN). Empty: none.
ARG WRITABLE_DIRS=""
# procps: tests that send a signal through an external `kill` need it, which the slim image does not have.
# hadolint ignore=DL3008 # the distribution's current procps, as the Debian release of the base image ships it; a pin would go stale with every rebuild
RUN apt-get update \
    && apt-get install -y --no-install-recommends procps \
    && rm -rf /var/lib/apt/lists/*
# The wasm target and the components the recipes use.
RUN rustup target add wasm32-unknown-unknown \
    && rustup component add rustfmt clippy
# sccache (see ENV below) keeps only its local disk cache, so it is built without the cloud backends. It has its own
# layer, above the wasm-bindgen install, so that a new version of that does not build it again. It and the tools below
# go in /usr/local/bin, outside CARGO_HOME (below). Its version is a build arg, declared just above the layer that uses
# it, so that a rebuild gets the same sccache and a new version of `just` (below) does not build it again.
# Required: the bake file (or `--build-arg`) must give it.
ARG SCCACHE_VERSION
RUN [ -n "$SCCACHE_VERSION" ] \
    || { echo "SCCACHE_VERSION is not set: the image cannot install sccache" >&2; exit 1; }
RUN cargo install sccache --version "$SCCACHE_VERSION" --locked --no-default-features --root /usr/local \
    && rm -rf /usr/local/.crates.toml /usr/local/.crates2.json \
        "$CARGO_HOME/registry" "$CARGO_HOME/git" "$CARGO_HOME"/.package-cache* "$CARGO_HOME"/.global-cache
# wasm-bindgen-cli must match the wasm-bindgen crate exactly, so its version is the project's pin, given as
# WASM_BINDGEN_VERSION. Empty: it is not installed. `just` goes in /usr/local/bin too, at JUST_VERSION, so that a
# rebuild gets the same `just`. Required: the bake file (or `--build-arg`) must give it.
ARG JUST_VERSION
RUN [ -n "$JUST_VERSION" ] \
    || { echo "JUST_VERSION is not set: the image cannot install just" >&2; exit 1; }
RUN if [ -n "$WASM_BINDGEN_VERSION" ]; then \
        cargo install wasm-bindgen-cli --version "$WASM_BINDGEN_VERSION" --locked --root /usr/local; \
    fi \
    && cargo install just --version "$JUST_VERSION" --locked --root /usr/local \
    && rm -rf /usr/local/.crates.toml /usr/local/.crates2.json \
        "$CARGO_HOME/registry" "$CARGO_HOME/git" "$CARGO_HOME"/.package-cache* "$CARGO_HOME"/.global-cache
# Cargo's downloads (the registry, the git dependencies) and the locks that guard them, in one directory, so that
# one volume shares them all between containers that run at once; the toolchain's proxies stay in
# /usr/local/cargo/bin, on the PATH. Cargo's output goes to /target, out of the mounted checkout, so it never mixes
# with the host's own target/ (another platform's binaries). A checkout's folders that hold the host's own files too
# are mounted over with volumes (the README); a volume takes its owner from the image's directory, so those are listed
# in WRITABLE_DIRS and are writable by any user (`--user`).
ENV CARGO_HOME=/cargo CARGO_TARGET_DIR=/target
# Fewer repeat compiles and smaller target volumes: rustc runs through sccache, whose cache in /sccache one volume
# shares between all checkouts. sccache cannot cache incremental builds, which also take much of a target volume, so
# they are off. Debug info keeps files and line numbers, for backtraces, and no variables. CI can turn sccache off
# (RUSTC_WRAPPER) and set incremental builds and debug info itself. Each container's sccache server listens on a socket
# in its own /tmp: over TCP, containers on the host's network (`--network host`) would share one server, which compiles
# in its own container's files. The server does not stop when idle, so that `sccache --show-stats` still has the
# build's counts however long the container runs on.
ENV RUSTC_WRAPPER=sccache SCCACHE_DIR=/sccache SCCACHE_CACHE_SIZE=10G SCCACHE_SERVER_UDS=/tmp/sccache.sock \
    SCCACHE_IDLE_TIMEOUT=0 \
    CARGO_INCREMENTAL=0 CARGO_PROFILE_DEV_DEBUG=line-tables-only
RUN mkdir -p "$CARGO_HOME" "$CARGO_TARGET_DIR" "$SCCACHE_DIR" /src \
    && chmod 1777 "$CARGO_HOME" "$CARGO_TARGET_DIR" "$SCCACHE_DIR" \
    && for d in $WRITABLE_DIRS; do mkdir -p "/src/$d" && chmod 1777 "/src/$d"; done
WORKDIR /src
