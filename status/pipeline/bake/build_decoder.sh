#!/bin/bash
# Decoder of the light map files (engine/crates/lm-codec) as WebAssembly for the browser: assets/bake/lm_codec.wasm. usage: tools/heavy pipeline/bake/build_decoder.sh
set -e
root=$(cd "$(dirname "$0")/../.." && pwd); mkdir -p "$root/assets/bake"; cd "$root/engine"
export CARGO_TARGET_WASM32_UNKNOWN_UNKNOWN_RUSTFLAGS="-C target-feature=+simd128,+bulk-memory,+nontrapping-fptoint,+sign-ext,+mutable-globals -C link-arg=--strip-all --remap-path-prefix=$HOME=. --remap-path-prefix=$root=."
target=$(cargo metadata --format-version 1 --no-deps | python3 -c 'import json, sys; print(json.load(sys.stdin)["target_directory"])')
cargo build --release -p lm-codec --target wasm32-unknown-unknown
out=$root/assets/bake/lm_codec.wasm; cp "$target/wasm32-unknown-unknown/release/lm_codec.wasm" "$out"
if command -v wasm-opt >/dev/null; then wasm-opt -O3 --enable-simd --enable-bulk-memory --enable-nontrapping-float-to-int --enable-sign-ext --enable-mutable-globals "$out" -o "$out"; fi
echo "$out: $(stat -c %s "$out") bytes, gzip $(gzip -9c "$out" | wc -c)"
