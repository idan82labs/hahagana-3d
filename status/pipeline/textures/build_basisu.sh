#!/bin/bash
# Builds the Basis Universal encoder CLI (Apache-2.0) used by the texture pipeline. Result: $TEXCACHE/bin/basisu
# usage: status/tools/heavy status/pipeline/textures/build_basisu.sh
set -euo pipefail
TEXCACHE=${TEXCACHE:-${SCRATCH:-/tmp/claude-0/s/725425805060/scratchpad}/texcache}
V=v1_60; mkdir -p "$TEXCACHE/bin" "$TEXCACHE/src"; cd "$TEXCACHE"
[ -x bin/basisu ] && { echo "$TEXCACHE/bin/basisu"; exit 0; }
[ -f src/$V.tgz ] || curl -fsSL -o src/$V.tgz "https://github.com/BinomialLLC/basis_universal/archive/refs/tags/$V.tar.gz"
rm -rf src/basisu; mkdir -p src/basisu
W=; tar --version 2>/dev/null | grep -q GNU && W=--wildcards                      # other tars take patterns as they are
tar xzf src/$V.tgz -C src/basisu --strip-components=1 $W '*/encoder/*' '*/transcoder/*' '*/zstd/*' '*/basisu_tool.cpp' '*/LICENSE'
cd src/basisu
case $(uname -m) in x86_64|amd64) SSE="-msse4.1 -DBASISU_SUPPORT_SSE=1";; *) SSE="-DBASISU_SUPPORT_SSE=0";; esac
F="-O3 $SSE -DNDEBUG -DBASISD_SUPPORT_KTX2_ZSTD=1 -fno-strict-aliasing -D_LARGEFILE64_SOURCE=1 -D_FILE_OFFSET_BITS=64 -w -pthread"
{ echo "OBJS := $(ls encoder/*.cpp encoder/3rdparty/*.cpp transcoder/*.cpp basisu_tool.cpp | sed 's/\.cpp$/.o/' | tr '\n' ' ') zstd/zstd.o"
  echo "basisu: \$(OBJS)"; printf '\tg++ -pthread -o $@ $^\n'
  echo "%.o: %.cpp"; printf '\tg++ -std=c++17 %s -c -o $@ $<\n' "$F"
  echo "%.o: %.c";   printf '\tgcc %s -c -o $@ $<\n' "$F"; } > Makefile
make -j"${JOBS:-2}" basisu >/dev/null
cp basisu "$TEXCACHE/bin/basisu"; echo "$TEXCACHE/bin/basisu"
