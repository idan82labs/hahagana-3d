#!/bin/bash
# Builds the native helpers of the interior texture pipeline into $TEXCACHE/bin: ktxenc (KTX2 encoder) and strands.so (height-field strand rasteriser + AO).
# usage: status/tools/heavy status/pipeline/textures/int/build_native.sh
set -euo pipefail
H=$(cd "$(dirname "$0")" && pwd); export TEXCACHE=${TEXCACHE:-${SCRATCH:-/tmp/claude-0/s/725425805060/scratchpad}/texcache}
[ -f "$TEXCACHE/src/basisu/basisu_tool.o" ] || "$H/../build_basisu.sh" >/dev/null
B=$TEXCACHE/src/basisu
if [ ! -x "$TEXCACHE/bin/ktxenc" ] || [ "$H/ktxenc.cpp" -nt "$TEXCACHE/bin/ktxenc" ]; then
  g++ -std=c++17 -O2 -msse4.1 -DNDEBUG -DBASISU_SUPPORT_SSE=1 -DBASISD_SUPPORT_KTX2_ZSTD=1 -fno-strict-aliasing -w -pthread -I"$B" -o "$TEXCACHE/bin/ktxenc.tmp" "$H/ktxenc.cpp" $(ls "$B"/encoder/*.o "$B"/encoder/3rdparty/*.o "$B"/transcoder/*.o "$B"/zstd/zstd.o); mv -f "$TEXCACHE/bin/ktxenc.tmp" "$TEXCACHE/bin/ktxenc"
fi
if [ -f "$H/strands.c" ] && { [ ! -f "$TEXCACHE/bin/strands.so" ] || [ "$H/strands.c" -nt "$TEXCACHE/bin/strands.so" ]; }; then gcc -O3 -march=x86-64-v3 -ffast-math -shared -fPIC -o "$TEXCACHE/bin/strands.so" "$H/strands.c" -lm; fi
ls "$TEXCACHE/bin"
