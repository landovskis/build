# Node for a project's JavaScript: `npm ci`, scripts and builds, with the caller's checkout mounted at /src (see
# dockerfiles/README.md). Node LTS. Nothing of the checkout is built into the image.
FROM node:lts-slim
# Space-separated folders under /src that are made writable by any user (see the last RUN). Empty: none.
ARG WRITABLE_DIRS=""
# A run as the host's user (`--user`) has no writable home for npm's cache.
ENV npm_config_cache=/tmp/npm-cache
# The README mounts volumes over checkout folders such as node_modules (the host's packages may be another platform's);
# a volume takes its owner from the image's directory, so these are writable by any user.
RUN mkdir -p /src \
    && for d in $WRITABLE_DIRS; do mkdir -p "/src/$d" && chmod 1777 "/src/$d"; done
WORKDIR /src
