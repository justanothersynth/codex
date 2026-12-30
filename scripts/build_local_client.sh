#!/usr/bin/env bash
# Build the checked-in macOS client without pulling Chromium submodules for the separate code-mode host.
set -euo pipefail
cd "$(dirname "$0")/.."
root=$(pwd -P)
mkdir -p .cache/local
src=$(mktemp -d "$root/.cache/local/source.XXXXXXXX")
trap 'rm -rf -- "$src"' EXIT
git archive HEAD codex-rs | tar -xf - -C "$src"
cd "$src/codex-rs"

version=$(sed -nE 's/^version = "([0-9]+\.[0-9]+\.[0-9]+)"$/\1/p' Cargo.toml)
channel=$(sed -nE 's/^channel = "([0-9]+\.[0-9]+\.[0-9]+)"$/\1/p' rust-toolchain.toml)
rev=$(sed -nE 's|^v8 = \{ git = "https://github.com/openai-oss-forks/rusty_v8\.git", rev = "([a-f0-9]{40})" \}$|\1|p' Cargo.toml)
if [[ -z "$version" || -z "$channel" || -z "$rev" ]]; then
    echo "Review the release's toolchain and dependency layout before building." >&2
    exit 1
fi
git init -q ../v8
git -C ../v8 fetch --no-tags --depth 1 https://github.com/openai-oss-forks/rusty_v8.git "$rev"
git -C ../v8 checkout -q --detach "$rev"
# Keep release packaging changes and the local path override out of the checkout.
sed -i '' 's|^v8 = { git = .*|v8 = { path = "../v8" }|' Cargo.toml
sed -i '' -e '/^source = "git+https:\/\/github.com\/openai-oss-forks\/rusty_v8.git/d' \
    -e "s/^version = \"0.0.0\"$/version = \"$version\"/" Cargo.lock
export CARGO_TARGET_DIR="$root/.cache/local/target"
export CARGO_PROFILE_RELEASE_DEBUG=0 CARGO_PROFILE_RELEASE_STRIP=symbols
export CARGO_BUILD_JOBS="${CARGO_BUILD_JOBS:-7}"
# An existing rustc earlier on PATH can otherwise be invoked by the pinned Cargo.
compiler=$(rustup which --toolchain "$channel" rustc)
export PATH="$(dirname "$compiler"):$PATH"
export DYLD_FALLBACK_LIBRARY_PATH="$(rustc --print sysroot)/lib${DYLD_FALLBACK_LIBRARY_PATH:+:$DYLD_FALLBACK_LIBRARY_PATH}"
rustc --version
cargo test --release --locked -p codex-app-server-remote-client
cargo build --release --locked -p codex-cli --bin codex
echo "$CARGO_TARGET_DIR/release/codex"
