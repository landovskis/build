# Browser tests (Playwright): the Rust image (dockerfiles/rust.Dockerfile) plus Node with npm, for Playwright, and
# Chromium with its system libraries, with the caller's checkout mounted at /src (see dockerfiles/README.md). Nothing of
# the checkout is built into the image.
# `rust` is the Rust image, given as a build context: docker-bake.hcl builds it first, or
# `docker build --build-context rust=docker-image://<rust image> …` takes one already built.

# The Node release copied in, as a full version (e.g. 26.15.1), so that a rebuild gets the same Node. Required: the
# bake file (or `--build-arg`) must give it.
ARG NODE_VERSION

FROM node:${NODE_VERSION}-slim AS node

# hadolint ignore=DL3006 # `rust` is a build context (the Rust image), not a registry image: it has no tag
FROM rust
# The Playwright version whose Chromium build is installed. Required: it is the version the project's tests lock.
ARG PLAYWRIGHT_VERSION
# Space-separated folders under /src that are made writable by any user (see the last RUN), in addition to the Rust
# image's. Empty: none.
ARG WRITABLE_DIRS=""
RUN [ -n "$PLAYWRIGHT_VERSION" ] \
    || { echo "PLAYWRIGHT_VERSION is not set: the image cannot install Chromium" >&2; exit 1; }
# Node with npm, both from the one image so they are always one release; the node image keeps npm and npx as links
# into its node_modules. A run as the host's user (`--user`) has no writable home for npm's cache.
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx
ENV npm_config_cache=/tmp/npm-cache
# Chromium at the build the given Playwright expects, outside the checkout so that `npm ci` in the project finds it,
# with the libraries it needs (`--with-deps`). Only the headless shell, which Playwright runs headless tests in: the full
# browser would add about 200 MB to what every job pulls. Rebuild the image when the project moves Playwright.
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
RUN npx -y "playwright@$PLAYWRIGHT_VERSION" install --with-deps --only-shell chromium \
    && rm -rf /tmp/npm-cache /var/lib/apt/lists/* \
    && chmod -R a+rX "$PLAYWRIGHT_BROWSERS_PATH"
# The README mounts volumes over checkout folders such as the tests' node_modules too (the host's packages may be
# another platform's); writable by any user.
RUN mkdir -p /src \
    && for d in $WRITABLE_DIRS; do mkdir -p "/src/$d" && chmod 1777 "/src/$d"; done
