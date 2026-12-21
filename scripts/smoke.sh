#!/usr/bin/env bash
# Checks the four built toolchain images. Exits non-zero on the first failure.
#
#   scripts/smoke.sh <image-ref-prefix> <tag> <playwright-version> <rust-dirs> <js-dirs> <docs-dirs> <e2e-dirs>
#
# The images are <image-ref-prefix><rust|js|docs|e2e>:<tag>, e.g. `ghcr.io/owner/proj-` (REGISTRY and PREFIX of the bake
# file). The last four arguments are each image's writable directories as one space-separated string (empty: none), as
# given to the bake file; the e2e image also holds the Rust image's. RUST_VERSION and WASM_BINDGEN_VERSION are read from
# the environment: rustc must report the first; wasm-bindgen the second when it is set (empty: not installed).
set -euo pipefail

if [ "$#" -ne 7 ]; then
    echo "usage: $0 <image-ref-prefix> <tag> <playwright-version> <rust-dirs> <js-dirs> <docs-dirs> <e2e-dirs>" >&2
    exit 2
fi
prefix=$1 tag=$2 playwright=$3 rust_dirs=$4 js_dirs=$5 docs_dirs=$6 e2e_dirs=$7
: "${RUST_VERSION:?RUST_VERSION is not set}"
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
for image in js docs e2e; do
    expect_contains "$image node" "v" "$(run "$image" node --version)"
done
expect_contains "docs python3" "Python 3" "$(run docs python3 --version)"

browser=$(run e2e sh -c 'ls -d "$PLAYWRIGHT_BROWSERS_PATH"/chromium-*' | head -n 1)
[ -n "$browser" ] || fail "e2e: no chromium-* directory in PLAYWRIGHT_BROWSERS_PATH (Playwright $playwright)"
echo "ok: e2e: $browser (Playwright $playwright)"

# shellcheck disable=SC2086 # the lists are space-separated on purpose
{
    check_dirs rust $rust_dirs
    check_dirs js $js_dirs
    check_dirs docs $docs_dirs
    check_dirs e2e $rust_dirs $e2e_dirs
}
echo "smoke: all checks passed"
