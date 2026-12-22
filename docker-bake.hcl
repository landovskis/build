# Builds the four toolchain images, the Rust one before the e2e one that starts from it. From the repository root:
#   PREFIX=<prefix> RUST_VERSION=<version> docker buildx bake rust js docs     (without e2e)
#   PREFIX=<prefix> RUST_VERSION=<version> PLAYWRIGHT_VERSION=<version> docker buildx bake   (all four)
# Every variable is read from the environment. The reusable workflow sets them from its inputs; locally, the images are
# `${PREFIX}<name>:latest`. dockerfiles/README.md lists the variables.
#
# NODE_VERSION, SCCACHE_VERSION and JUST_VERSION default to the versions of this release, the same as the reusable
# workflow's input defaults (scripts/tests checks they agree), so that the same inputs always build the same tools. An
# empty value in the environment replaces the default, and the image that needs it fails to build.

variable "REGISTRY" {
  default = ""
}

variable "TAG" {
  default = "latest"
}

# The start of every image's name, after the registry: the images are `${REGISTRY}${PREFIX}<rust|js|docs|e2e>:${TAG}`.
variable "PREFIX" {
  default = ""
  validation {
    condition     = PREFIX != ""
    error_message = "PREFIX is not set: it is the start of every image's name, e.g. PREFIX=myproject-"
  }
}

# The repository the images are built for, which links a GHCR package to it. Empty: no source label.
variable "SOURCE" {
  default = ""
}

variable "RUST_VERSION" {
  default = ""
  validation {
    condition     = RUST_VERSION != ""
    error_message = "RUST_VERSION is not set: it is the Rust release the images are built on, e.g. RUST_VERSION=1.100.0"
  }
}

# The Node release of the js, docs and e2e images, as a full version.
variable "NODE_VERSION" {
  default = "26.15.1"
}

# The sccache and just versions installed in the rust (and so the e2e) image.
variable "SCCACHE_VERSION" {
  default = "0.22.0"
}

variable "JUST_VERSION" {
  default = "1.60.0"
}

# Empty: wasm-bindgen-cli is not installed.
variable "WASM_BINDGEN_VERSION" {
  default = ""
}

# Required by the e2e image alone. Bake checks every variable's validation whichever targets are asked for, so a check
# here would also stop `bake rust`; e2e.Dockerfile fails on an empty value instead.
variable "PLAYWRIGHT_VERSION" {
  default = ""
}

# Space-separated folders under /src that each image makes writable by any user. Empty: none.
variable "RUST_WRITABLE_DIRS" {
  default = ""
}

variable "JS_WRITABLE_DIRS" {
  default = ""
}

variable "DOCS_WRITABLE_DIRS" {
  default = ""
}

variable "E2E_WRITABLE_DIRS" {
  default = ""
}

group "default" {
  targets = ["rust", "js", "docs", "e2e"]
}

# What every image carries: the repository it is built for, when SOURCE is set.
target "_common" {
  context = "."
  labels  = SOURCE != "" ? { "org.opencontainers.image.source" = SOURCE } : {}
}

target "rust" {
  inherits   = ["_common"]
  dockerfile = "dockerfiles/rust.Dockerfile"
  args = {
    RUST_VERSION         = RUST_VERSION
    SCCACHE_VERSION      = SCCACHE_VERSION
    JUST_VERSION         = JUST_VERSION
    WASM_BINDGEN_VERSION = WASM_BINDGEN_VERSION
    WRITABLE_DIRS        = RUST_WRITABLE_DIRS
  }
  tags = ["${REGISTRY}${PREFIX}rust:${TAG}"]
}

target "js" {
  inherits   = ["_common"]
  dockerfile = "dockerfiles/js.Dockerfile"
  args = {
    NODE_VERSION  = NODE_VERSION
    WRITABLE_DIRS = JS_WRITABLE_DIRS
  }
  tags = ["${REGISTRY}${PREFIX}js:${TAG}"]
}

target "docs" {
  inherits   = ["_common"]
  dockerfile = "dockerfiles/docs.Dockerfile"
  args = {
    NODE_VERSION  = NODE_VERSION
    WRITABLE_DIRS = DOCS_WRITABLE_DIRS
  }
  tags = ["${REGISTRY}${PREFIX}docs:${TAG}"]
}

target "e2e" {
  inherits   = ["_common"]
  dockerfile = "dockerfiles/e2e.Dockerfile"
  contexts = {
    rust = "target:rust"
  }
  args = {
    NODE_VERSION       = NODE_VERSION
    PLAYWRIGHT_VERSION = PLAYWRIGHT_VERSION
    WRITABLE_DIRS      = E2E_WRITABLE_DIRS
  }
  tags = ["${REGISTRY}${PREFIX}e2e:${TAG}"]
}
