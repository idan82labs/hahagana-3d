#!/usr/bin/env -S node --no-warnings
// Test runner for target wasm32-wasip1 (see .cargo/config.toml): wasi.mjs test.wasm [args…]
import { readFileSync } from 'node:fs';
import { WASI } from 'node:wasi';
const [, , file, ...args] = process.argv;
const wasi = new WASI({ version: 'preview1', args: [file, ...args], returnOnExit: true });
const { instance } = await WebAssembly.instantiate(readFileSync(file), wasi.getImportObject());
process.exitCode = wasi.start(instance);
