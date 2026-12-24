#!/bin/bash
# Rust engine -> browser modules in assets/rt/ (committed, so that nobody needs Rust to run the site). CPU-heavy: tools/heavy tools/build-wasm.sh [--photo]
#   rt_wasm.js + rt_wasm_bg.wasm        hierarchies, scene, queries for src/rt (small)
#   rt_photo.js + rt_photo_bg.wasm      with --photo: the path tracer for still images
set -e
root=$(cd "$(dirname "$0")/.." && pwd); out=$root/assets/rt; mkdir -p "$out"; cd "$root/engine"
export CARGO_TARGET_WASM32_UNKNOWN_UNKNOWN_RUSTFLAGS="--remap-path-prefix=$HOME=. --remap-path-prefix=$root=."
target=$(cargo metadata --format-version 1 --no-deps | python3 -c 'import json, sys; print(json.load(sys.stdin)["target_directory"])')
module() { # name, cargo options
  cargo build --release -p rt-wasm --target wasm32-unknown-unknown "${@:2}"
  wasm-bindgen --target web --no-typescript --remove-name-section --remove-producers-section --out-name "$1" --out-dir "$out" "$target/wasm32-unknown-unknown/release/rt_wasm.wasm"
  if command -v wasm-opt >/dev/null; then wasm-opt -O3 --enable-simd --enable-bulk-memory --enable-nontrapping-float-to-int --enable-sign-ext --enable-mutable-globals "$out/$1_bg.wasm" -o "$out/$1_bg.wasm"; fi
  echo "$1_bg.wasm $(($(stat -c %s "$out/$1_bg.wasm") / 1024)) kB, gzip $(($(gzip -9c "$out/$1_bg.wasm" | wc -c) / 1024)) kB"
}
module rt_wasm --no-default-features
if [ "$1" = --photo ]; then module rt_photo --features photo; fi
