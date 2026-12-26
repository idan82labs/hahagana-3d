#!/bin/bash
# Rust engine -> browser modules in assets/rt/ (committed, so that nobody needs Rust to run the site). CPU-heavy: tools/heavy tools/build-wasm.sh [--photo] [--gpu] [--phone]
#   rt_wasm.js + rt_wasm_bg.wasm        hierarchies, scene, queries for src/rt (small)
#   rt_photo.js + rt_photo_bg.wasm      with --photo: the path tracer for still images
#   rt_gpu.js + rt_gpu_bg.wasm          with --gpu: 8-wide hierarchies and tables for the path tracer on the graphics card (src/gpu)
#   phone/rt_gpu.js + rt_gpu_bg.wasm    with --phone (as the last one): the same for phones (src/gpu/phone)
#   ../core/status_core.wasm            culling of the instances, noise tables, maps (src/core/native.js); no bindings, plain numbers and addresses
set -e
root=$(cd "$(dirname "$0")/.." && pwd); out=$root/assets/rt; mkdir -p "$out"; cd "$root/engine"
export CARGO_TARGET_WASM32_UNKNOWN_UNKNOWN_RUSTFLAGS="--remap-path-prefix=$HOME=. --remap-path-prefix=$root=."
target=$(cargo metadata --format-version 1 --no-deps | python3 -c 'import json, sys; print(json.load(sys.stdin)["target_directory"])')
module() { # name, crate, cargo options
  cargo build --release -p "$2" --target wasm32-unknown-unknown "${@:3}"
  wasm-bindgen --target web --no-typescript --remove-name-section --remove-producers-section --out-name "$1" --out-dir "$out" "$target/wasm32-unknown-unknown/release/${2//-/_}.wasm"
  if command -v wasm-opt >/dev/null; then wasm-opt -O3 --enable-simd --enable-bulk-memory --enable-nontrapping-float-to-int --enable-sign-ext --enable-mutable-globals "$out/$1_bg.wasm" -o "$out/$1_bg.wasm"; fi
  echo "$1_bg.wasm $(($(stat -c %s "$out/$1_bg.wasm") / 1024)) kB, gzip $(($(gzip -9c "$out/$1_bg.wasm" | wc -c) / 1024)) kB"
}
plain() { # crate
  CARGO_TARGET_WASM32_UNKNOWN_UNKNOWN_RUSTFLAGS="$CARGO_TARGET_WASM32_UNKNOWN_UNKNOWN_RUSTFLAGS -C strip=symbols" cargo build --release -p "$1" --target wasm32-unknown-unknown; local f=$root/assets/core/${1//-/_}.wasm; mkdir -p "$root/assets/core"
  cp "$target/wasm32-unknown-unknown/release/${1//-/_}.wasm" "$f"; chmod 644 "$f"; if command -v wasm-opt >/dev/null; then wasm-opt -O3 --enable-simd --enable-bulk-memory --enable-nontrapping-float-to-int --enable-sign-ext --enable-mutable-globals "$f" -o "$f"; fi
  echo "${f##*/} $(($(stat -c %s "$f") / 1024)) kB, gzip $(($(gzip -9c "$f" | wc -c) / 1024)) kB"
}
plain status-core
module rt_wasm rt-wasm --no-default-features
if [[ " $* " == *" --photo "* ]]; then module rt_photo rt-wasm --features photo; fi
if [[ " $* " == *" --gpu "* ]]; then module rt_gpu rt-gpu; fi
if [[ " $* " == *" --phone "* ]]; then out=$out/phone; mkdir -p "$out"; module rt_gpu rt-gpu-phone; fi
