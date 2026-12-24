#!/bin/bash
# Baked light of the building: pipeline/bake/bake_all.sh [L04 L05 L02 L03 L06 L01 L00 L11]      (L07-L10 are shown with the maps of L06)
# For every storey: light map coordinates (unwrap.py), light of the bare shell (variant B) and, if there is a fit-out, with its partitions (variant A), then the files for the app.
# What has not changed is skipped; an interrupted run continues where it stopped. Every step is a job of tools/heavy, none of them longer than 15 minutes.
#   SIZE=1024 SPP=64 CACHE_SPP=64 PROBES=128   pixels, samples per texel, of the coarse map, per point of the volume
#   WORK=folder for raw samples, 110 MB per storey and variant (default ~/.cache/status-bake)     OUT=assets/bake     GEO=, ATLAS= folders with drafts
#   VARIANTS="B A"     RT_BAKE=program (default: built here)     FINISH="--raw" more options for rt-bake finish     LOOSE=1 ignores changes outside the storey
#   FINISH_LANE=build lets the last step of one storey run beside the light of the next, if two of these scripts share the storeys
#   With GEO nothing is unwrapped, the drafts must have their light map coordinates already
set -e
cd "$(dirname "$0")/../.."
SIZE=${SIZE:-1024} SPP=${SPP:-64} CACHE_SPP=${CACHE_SPP:-64} PROBES=${PROBES:-128} WORK=${WORK:-${XDG_CACHE_HOME:-$HOME/.cache}/status-bake} OUT=${OUT:-assets/bake} ATLAS=${ATLAS:-pipeline/bake/atlas}
[ $# -gt 0 ] || set -- L04 L05 L02 L03 L06 L01 L00 L11
if [ -z "$RT_BAKE" ]; then
  (cd engine && ../tools/heavy cargo build --release -p rt-bake)
  RT_BAKE=$(cd engine && cargo metadata --format-version 1 --no-deps | python3 -c 'import json, sys; print(json.load(sys.stdin)["target_directory"])')/release/rt-bake
fi
mkdir -p "$WORK/files" "$OUT"
# copies of the models and of their atlas: other programs may write new ones during the bake
take() { python3 pipeline/bake/unwrap.py "$1" && rm -rf "$2" && mkdir -p "$2" && cp -p pipeline/bake/atlas/"$1".* "$2" && python3 -c 'import json, sys; [print(f["glb"]) for f in json.load(open(sys.argv[1]))["files"]]' "$2/$1.atlas.json" | xargs cp -pt "$2"; }
export -f take; given=$GEO
for level in "$@"; do
  if [ -z "$given" ]; then GEO=$WORK/now/$level ATLAS=$GEO; HEAVY_LANE=bake tools/heavy bash -c 'take "$@"' - "$level" "$GEO"; fi
  for v in ${VARIANTS:-B A}; do
    [ $v = B ] || [ -f "${GEO:-assets/geo}/fitout_$level.glb" ] || continue
    say="$level$v:"; o=(--level "$level" --variant $v --size "$SIZE" --atlas "$ATLAS" --work "$WORK"); start=$SECONDS
    while :; do
      r=0; tools/heavy "$RT_BAKE" bake "${o[@]}" --spp "$SPP" --cache-spp "$CACHE_SPP" --probes "$PROBES" ${GEO:+--geo "$GEO"} ${LOOSE:+--loose} || r=$?
      [ $r = 3 ] || break # 3: time is up, continue
    done
    [ $r = 0 ] || { echo "$say failed"; exit $r; }
    note=$WORK/$level$v.json; raw=$WORK/$level$v.$SIZE
    if [ "$raw.maps" -nt "$note" ] || [ "$raw.bands" -nt "$raw.maps" ] || [ data/materials.json -nt "$note" ] || [ "$ATLAS/$level.atlas.json" -nt "$note" ] || [ ! -f "$note" ]; then
      HEAVY_LANE=${FINISH_LANE:-bake} tools/heavy "$RT_BAKE" finish "${o[@]}" --out "$WORK/files" $FINISH
      echo "$say done after $((SECONDS - start)) s"
    fi
  done
  # what is finished goes to the app: manifest last, every file in one step
  exec 9>"$WORK/lock"; flock 9 # several storeys may be under way at once
  "$RT_BAKE" pack --work "$WORK" --out "$WORK/files" ${given:+--geo "$given"}
  for f in "$WORK"/files/*.lm "$WORK"/files/*.bin "$WORK/files/manifest.json"; do
    [ -f "$f" ] && ! cmp -s "$f" "$OUT/${f##*/}" && cp "$f" "$OUT/.new" && mv "$OUT/.new" "$OUT/${f##*/}"
  done
  exec 9>&-
done
[ -f "$OUT/lm_codec.wasm" ] || pipeline/bake/build_decoder.sh
du -ch "$OUT"/* | tail -1
