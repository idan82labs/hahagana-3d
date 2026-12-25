#!/bin/bash
# Baked light of the building: pipeline/bake/bake_all.sh [L00 L04 L05 L02 L03 L06 L11 L01]      (L07-L10 are shown with the maps of L06)
# For every storey: a frozen copy of models and data with light map coordinates (unwrap.py), the light with partitions and furniture of the layout the offices open with
# (variant A), then models, maps and manifest go to the app in one step. The map of the bare shell for other layouts (variant B) is left out: see "Baked light" in engine/README.md.
# What has not changed is skipped; an interrupted run continues where it stopped, with the same copy. Every step is a job of tools/heavy, none of them longer than 15 minutes.
#   SIZE=2048 SIZE_B=1024   pixels of the maps of variant A and B        SPP=32 SPP_B=64 CACHE_SPP=64 PROBES=128   samples per texel, of the coarse map, per point of the volume
#   WORK=folder for copies and raw samples, 0.9 GB per storey (default ~/.cache/status-bake)     OUT=assets/bake     VARIANTS=A ("A B": the bare shell too)
#   NEXT=folder with newer models and data, paths as in status/: they are used and then installed together with their maps
#   EXCEPT=E1,E2 rooms whose lamps were changed on purpose: shown, but left out of the comparison with what the app shows now
#   NEW_LAYOUT=1 go on although a model that several storeys share has other surfaces than in the app (keep.py): all these storeys then need new light
#   ANYWAY=1 the light may differ from what the app shows now (rt-bake test)
#   FRESH=1 new copy although the last run was interrupted     RT_BAKE=program (default: built here)     FINISH="--step .03" more options for rt-bake finish
#   HEAVY_LANE=build FINISH_LANE=build   other lanes of tools/heavy, for two of these scripts side by side (different storeys, same WORK)
set -e
cd "$(dirname "$0")/../.."
SIZE=${SIZE:-2048} SIZE_B=${SIZE_B:-1024} SPP=${SPP:-32} SPP_B=${SPP_B:-64} CACHE_SPP=${CACHE_SPP:-64} PROBES=${PROBES:-128} WORK=${WORK:-${XDG_CACHE_HOME:-$HOME/.cache}/status-bake} OUT=${OUT:-assets/bake}
export NEXT EXCEPT NEW_LAYOUT LANE=${HEAVY_LANE:-bake}
[ $# -gt 0 ] || set -- L00 L04 L05 L02 L03 L06 L11 L01
if [ -z "$RT_BAKE" ]; then
  (cd engine && HEAVY_LANE= ../tools/heavy cargo build --release -p rt-bake)
  RT_BAKE=$(cd engine && cargo metadata --format-version 1 --no-deps | python3 -c 'import json, sys; print(json.load(sys.stdin)["target_directory"])')/release/rt-bake
fi
mkdir -p "$WORK/files" "$WORK/now" "$OUT"
# frozen copy: the models are being worked on while the light is computed. $1 storey, $2 folder
take() {
  local n=$2.new d f; rm -rf "$n"; mkdir -p "$n/assets" "$n/pipeline/bake/atlas" || return 1
  cp -rp data "$n/" && cp -rp assets/geo assets/furniture assets/plants "$n/assets/" && cp -p pipeline/bake/atlas/"$1".* "$n/pipeline/bake/atlas/" 2>/dev/null
  for d in assets/*; do [ -e "$n/$d" ] || ln -s "$PWD/$d" "$n/$d"; done
  [ -z "$NEXT" ] || (cd "$NEXT" && find . -type f) | while read -r f; do if [ "$NEXT/$f" -nt "$f" ]; then mkdir -p "$n/${f%/*}"; cp -p "$NEXT/$f" "$n/$f"; echo "${f#./}" >>"$n/next.txt"; echo "$1: ${f#./} of $(date -r "$NEXT/$f" +%T) from $NEXT"; fi; done
  python3 pipeline/bake/tidy.py "$n"/assets/geo/*.glb && python3 pipeline/bake/unwrap.py "$1" --src "$n" --out "$n" && { python3 pipeline/bake/keep.py "$1" "$n" || [ -n "$NEW_LAYOUT" ]; } && python3 pipeline/bake/install.py "$1" "$n" --note && rm -rf "$2" && mv "$n" "$2" && touch "$2/open"
}
export -f take
for level in "$@"; do
  now=$WORK/now/$level
  [ -f "$now/open" ] && [ -z "$FRESH" ] || HEAVY_LANE=$LANE tools/heavy bash -c 'take "$@"' - "$level" "$now"
  list=B fitout=; if [ -f "$now/assets/geo/fitout_$level.glb" ]; then list=${VARIANTS:-A} fitout=1; fi # without a fit-out there is only the shell, with its own furniture
  for v in $list; do
    size=$SIZE spp=$SPP; [ -n "$fitout" ] && [ $v = B ] && size=$SIZE_B spp=$SPP_B
    say="$level$v:"; o=(--level "$level" --variant $v --size "$size" --work "$WORK"); start=$SECONDS; how=(--spp "$spp" --cache-spp "$CACHE_SPP" --probes "$PROBES")
    # two minutes before a long run: is the light plausible, compared with what the app shows now?
    r=0; STATUS_DIR=$now HEAVY_LANE=$LANE tools/heavy "$RT_BAKE" bake "${o[@]}" "${how[@]}" --ask || r=$?
    if [ $r = 4 ] && [ -z "$ANYWAY" ]; then STATUS_DIR=$now HEAVY_LANE=$LANE tools/heavy "$RT_BAKE" test --level "$level" --variant $v --work "$WORK" --against "$PWD/$OUT" --against-atlas "$PWD/pipeline/bake/atlas" ${EXCEPT:+--except "$EXCEPT"} || { echo "$say stopped"; exit 1; }; fi
    while :; do
      r=0; STATUS_DIR=$now HEAVY_LANE=$LANE tools/heavy "$RT_BAKE" bake "${o[@]}" "${how[@]}" || r=$?
      [ $r = 3 ] || break # 3: time is up, continue
    done
    [ $r = 0 ] || { echo "$say failed"; exit $r; }
    note=$WORK/$level$v.json; raw=$WORK/$level$v.$size
    if [ "$raw.maps" -nt "$note" ] || [ "$raw.bands" -nt "$raw.maps" ] || [ data/materials.json -nt "$note" ] || [ ! -f "$note" ] || ! grep -q "\"baked\": $size" "$note"; then
      STATUS_DIR=$now HEAVY_LANE=${FINISH_LANE:-$LANE} tools/heavy "$RT_BAKE" finish "${o[@]}" --as "$SIZE" --out "$WORK/files" --materials "$PWD/data/materials.json" --against "$PWD/$OUT" --against-atlas "$PWD/pipeline/bake/atlas" $FINISH
      exec 9>"$WORK/lock"; flock 9 # several storeys may be under way at once
      python3 pipeline/bake/install.py "$level" "$now" --rt-bake "$RT_BAKE" --work "$WORK" --out "$OUT"
      exec 9>&-; echo "$say done after $((SECONDS - start)) s, $(date +%T)"
    fi
  done
  rm -f "$now/open"
done
[ -f "$OUT/lm_codec.wasm" ] || pipeline/bake/build_decoder.sh
du -ch "$OUT"/* | tail -1
