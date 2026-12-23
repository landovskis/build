#!/usr/bin/env bash
# Checks the four built toolchain images. Exits non-zero on the first failure.
#
#   scripts/smoke.sh <image-ref-prefix> <tag> <playwright-version> <rust-dirs> <js-dirs> <docs-dirs> <e2e-dirs>
#
# The images are <image-ref-prefix><rust|js|docs|e2e>:<tag>, e.g. `ghcr.io/owner/proj-` (REGISTRY and PREFIX of the bake
# file). The last four arguments are each image's writable directories as one space-separated string (empty: none), as
# given to the bake file; the e2e image also holds the Rust image's. Versions are read from the environment: rustc must
# report RUST_VERSION; node exactly NODE_VERSION, and sccache and just exactly SCCACHE_VERSION and JUST_VERSION (all
# three required); wasm-bindgen WASM_BINDGEN_VERSION when it is set (empty: not installed).
set -euo pipefail

if [ "$#" -ne 7 ]; then
    echo "usage: $0 <image-ref-prefix> <tag> <playwright-version> <rust-dirs> <js-dirs> <docs-dirs> <e2e-dirs>" >&2
    exit 2
fi
prefix=$1 tag=$2 playwright=$3 rust_dirs=$4 js_dirs=$5 docs_dirs=$6 e2e_dirs=$7
: "${RUST_VERSION:?RUST_VERSION is not set}"
: "${NODE_VERSION:?NODE_VERSION is not set}"
: "${SCCACHE_VERSION:?SCCACHE_VERSION is not set}"
: "${JUST_VERSION:?JUST_VERSION is not set}"
wasm_bindgen=${WASM_BINDGEN_VERSION:-}
[ -n "$playwright" ] || { echo "smoke: the Playwright version is empty" >&2; exit 2; }

fail() { echo "FAIL: $*" >&2; exit 1; }

# run <image> <command…>: the command's output, in a throwaway container.
run() {
    local image="${prefix}$1:${tag}"
    shift
    docker run --rm "$image" "$@"
}

# expect_contains <what> <needle> <haystack>
expect_contains() {
    case $3 in
        *"$2"*) echo "ok: $1: $3" ;;
        *) fail "$1: '$3' does not contain '$2'" ;;
    esac
}

# expect_equals <what> <expected> <actual>
expect_equals() {
    [ "$3" = "$2" ] || fail "$1: '$3' is not '$2'"
    echo "ok: $1: $3"
}

# check_dirs <image> <dirs…>: each exists under /src with mode 1777.
check_dirs() {
    local image=$1 dir mode
    shift
    for dir in "$@"; do
        mode=$(run "$image" stat -c %a "/src/$dir") || fail "$image: /src/$dir does not exist"
        [ "$mode" = 1777 ] || fail "$image: /src/$dir has mode $mode, not 1777"
        echo "ok: $image: /src/$dir is 1777"
    done
}

for image in rust e2e; do
    expect_contains "$image rustc" "$RUST_VERSION" "$(run "$image" rustc --version)"
    if [ -n "$wasm_bindgen" ]; then
        expect_contains "$image wasm-bindgen" "$wasm_bindgen" "$(run "$image" wasm-bindgen --version)"
    fi
done
# sccache and just at the pinned versions; sccache set as rustc's wrapper, and its folders (with CARGO_HOME and
# CARGO_TARGET_DIR) usable by any user.
for image in rust e2e; do
    expect_equals "$image sccache" "sccache $SCCACHE_VERSION" "$(run "$image" sccache --version)"
    expect_equals "$image just" "just $JUST_VERSION" "$(run "$image" just --version)"
    wrapper=$(run "$image" printenv RUSTC_WRAPPER) || fail "$image: RUSTC_WRAPPER is not set"
    [ "$wrapper" = sccache ] || fail "$image: RUSTC_WRAPPER is '$wrapper', not sccache"
    echo "ok: $image: RUSTC_WRAPPER=sccache"
    for dir in /cargo /target /sccache; do
        mode=$(run "$image" stat -c %a "$dir") || fail "$image: $dir does not exist"
        [ "$mode" = 1777 ] || fail "$image: $dir has mode $mode, not 1777"
        echo "ok: $image: $dir is 1777"
    done
done
for image in js docs e2e; do
    expect_equals "$image node" "v$NODE_VERSION" "$(run "$image" node --version)"
done
expect_contains "docs python3" "Python 3" "$(run docs python3 --version)"

# Chromium's headless shell at the build this Playwright expects: ask Playwright where it would install each browser, and check each of
# those folders is in the image (a different Playwright expects a different build, in a differently named folder).
# shellcheck disable=SC2016 # the script is for the container's shell
locations=$(run e2e sh -c 'npx -y "playwright@$1" install --dry-run --only-shell chromium 2>/dev/null' sh "$playwright" \
    | sed -n 's/^ *Install location: *//p') || fail "e2e: playwright@$playwright could not report its install locations"
[ -n "$locations" ] || fail "e2e: playwright@$playwright reported no install location"
for location in $locations; do
    run e2e test -d "$location" || fail "e2e: $location is missing, so the image's Chromium is not the build of Playwright $playwright"
    echo "ok: e2e: $location (Playwright $playwright)"
done

# shellcheck disable=SC2016 # the script is for the container's shell
run e2e sh -c '! ls -d /ms-playwright/chromium-* 2>/dev/null' || fail "e2e: the full Chromium is in the image"
echo "ok: e2e: no full Chromium"
# And it starts, with the libraries it needs.
# shellcheck disable=SC2016 # the script is for the container's shell
page=$(run e2e sh -c 'shell=$(find /ms-playwright -type f \( -name chrome-headless-shell -o -name headless_shell \) | head -n 1) \
    && "$shell" --no-sandbox --dump-dom "data:text/html,<p>it draws</p>" 2>/dev/null') || fail "e2e: the headless shell does not start"
expect_contains "e2e headless shell" "<p>it draws</p>" "$page"

# shellcheck disable=SC2086 # the lists are space-separated on purpose
{
    check_dirs rust $rust_dirs
    check_dirs js $js_dirs
    check_dirs docs $docs_dirs
    check_dirs e2e $rust_dirs $e2e_dirs
}
echo "smoke: all checks passed"
