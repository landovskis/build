# A documentation site (Node, for example Docusaurus): its dev server, its build and the Python scripts that check it,
# with the caller's checkout mounted at /src (see dockerfiles/README.md). Node at NODE_VERSION and Python 3. Nothing of
# the checkout is built into the image.

# The Node release the image is built on, as a full version (e.g. 26.15.1), so that a rebuild gets the same Node.
# Required: the bake file (or `--build-arg`) must give it.
ARG NODE_VERSION

FROM node:${NODE_VERSION}-slim
# Space-separated folders under /src that are made writable by any user (see the last RUN). Empty: none.
ARG WRITABLE_DIRS=""
# Checks that run on Python's standard library.
# hadolint ignore=DL3008 # the distribution's current python3, as the Debian release of the node image ships it; a pin would go stale with every rebuild
RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 \
    && rm -rf /var/lib/apt/lists/*
# A run as the host's user (`--user`) has no writable home for npm's cache, nor for Docusaurus's update check,
# which would otherwise end every build with a box asking for sudo.
ENV npm_config_cache=/tmp/npm-cache NO_UPDATE_NOTIFIER=1
# The dev server: `npm run start -- --host 0.0.0.0`.
EXPOSE 3000
# The README mounts volumes over checkout folders such as the site's node_modules (the host's packages may be another
# platform's); a volume takes its owner from the image's directory, so these are writable by any user.
RUN mkdir -p /src \
    && for d in $WRITABLE_DIRS; do mkdir -p "/src/$d" && chmod 1777 "/src/$d"; done
WORKDIR /src
