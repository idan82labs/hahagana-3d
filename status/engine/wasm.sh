#!/bin/bash
# Build the browser module:  engine/wasm.sh <out folder> [--bench]      (CPU-heavy: run it through tools/heavy)
# Writes rt_wasm.js (ES module), rt_wasm_bg.wasm and type declarations.
set -e
out=$(realpath -m "${1:?output folder}"); cd "$(dirname "$0")"
cargo build --release -p rt-wasm --target wasm32-unknown-unknown
dir=$(cargo metadata --format-version 1 --no-deps | python3 -c 'import json, sys; print(json.load(sys.stdin)["target_directory"])')
wasm-bindgen --target web --out-dir "$out" "$dir/wasm32-unknown-unknown/release/rt_wasm.wasm"
ls -l "$out"/*.wasm | awk '{print $NF, $5 / 1e6 " MB"}'
[ "$2" = --bench ] && node crates/rt-wasm/bench.mjs "$out"
exit 0
