#!/usr/bin/env bash
# The whole build on a Linux PC, from your installed copy of the port to the two files that replace its own.
#
#   bash tools/build_linux.sh <folder>             every step; a step that is done already is left out
#   bash tools/build_linux.sh <folder> nro ...     only the steps named (made again): tools code nro package
#   bash tools/build_linux.sh nogame tools         what needs no game: does this PC have everything?
#
# <folder> is /switch/watchdogs-nx of your SD card (the card itself, or a copy of the folder without disc1 and disc2), with
# BanhMi93P's release v1.0.1 in it. Taken from there: Update/game.xex, the game's program, and out of watchdogs_nx.nro and
# deko3d_glsl.bin the table of the game's shaders. The result is out/sdcard/switch/watchdogs-nx: watchdogs_nx.nro and
# watchdogs_nx.toml. Logs: out/build/<step>.log. JOBS sets how many compilers run at once (as many as there are processors, at
# most one for every 2 GB of memory).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
PORT="${1:?the folder /switch/watchdogs-nx of your SD card}"; shift
STEPS=" ${*:-} "
export DEVKITPRO="${DEVKITPRO:-/opt/devkitpro}"
PY="$ROOT/tools/pyshim/python3"
MEM=$(($(sed -nE 's/^MemTotal: +([0-9]+) kB/\1/p' /proc/meminfo) / 2097152))
JOBS="${JOBS:-$(($(nproc) < MEM ? $(nproc) : (MEM > 0 ? MEM : 1)))}"
LOGS="$ROOT/out/build"
mkdir -p "$LOGS"
cd "$ROOT"
chmod +x "$PY"  # the repository keeps no executable bits

say() { printf '%s  %s\n' "$(date +%T)" "$*"; }
die() { say "$*"; exit 1; }
# run <log> <command...>: quiet, the end of the log when it fails
run() { local log="$LOGS/$1.log"; shift; "$@" >> "$log" 2>&1 || { tail -25 "$log"; die "failed: $* (see $log)"; }; }
# todo <step> <file made by it>
todo() { if [ "$STEPS" != "  " ]; then [[ "$STEPS" == *" $1 "* ]]; else [ ! -e "$2" ]; fi; }

# What must be there first.
if [ "$PORT" = nogame ]; then
  [ "$STEPS" = " tools " ] || die "only the step 'tools' works without the game"
else
  for f in Update/game.xex watchdogs_nx.nro deko3d_glsl.bin; do [ -f "$PORT/$f" ] || die "no $f in $PORT"; done
  PORT="$(realpath "$PORT")"
  GAME="$(realpath "$PORT/Update/game.xex")"
  SUM=$(sha256sum "$GAME" | cut -c1-64)
  [ "$SUM" = 02e589e369f7d7bb25023d7e2f4fca8f1fc9de47a16f2b1fe2b38622a1c681e0 ] ||
    die "this game.xex is not the one the port is made for (Title ID 555308B7, Title Update 4, v0.0.4.6): $SUM"
fi
for t in clang clang++ cmake ninja git python3 glslangValidator; do command -v $t > /dev/null || die "not installed: $t"; done
python3 -c 'from compression import zstd' 2> /dev/null || die "Python 3.14 or newer is needed (compression.zstd)"
python3 -c 'import numpy' 2> /dev/null || die "not installed: Python's numpy"
python3 -c 'import sys; sys.path.insert(0, "tools/pyshim"); import xxhash' 2> /dev/null || die "not installed: libxxhash"
[ -x "$DEVKITPRO/devkitA64/bin/aarch64-none-elf-g++" ] || die "no devkitA64 in $DEVKITPRO"
[ -f "$DEVKITPRO/portlibs/switch/lib/libopus.a" ] && [ -f "$DEVKITPRO/portlibs/switch/lib/libz.a" ] ||
  die "not installed: devkitPro's switch-libopus and switch-zlib"
case "$ROOT" in *[[:space:]]*) die "the path of this folder has a space in it: GCC's link step cannot work there" ;; esac
if [ "$PORT" != nogame ]; then
  mkdir -p app/assets
  [ "$(realpath -m app/assets/game.xex)" = "$GAME" ] || ln -sfn "$GAME" app/assets/game.xex
fi

REXGLUE="$ROOT/sdk/out/linux-amd64/Release/rexglue"
T="$ROOT/out/deko3d_tools"

if todo tools "$LOGS/tools.done"; then
  : > "$LOGS/tools.log"
  say "tools: the code generator"
  (cd sdk && run tools cmake --preset linux-amd64)
  run tools ninja -C sdk/out/build/linux-amd64 -f build-Release.ninja -j "$JOBS" rexglue
  say "tools: the shader compilers for the port's own few shaders"
  [ -d "$T/SPIRV-Cross" ] ||
    run tools git clone -q --depth 1 https://github.com/KhronosGroup/SPIRV-Cross.git "$T/SPIRV-Cross"
  run tools cmake -S "$T/SPIRV-Cross" -B "$T/spirv-cross-build" -G Ninja -DCMAKE_BUILD_TYPE=Release \
    -DSPIRV_CROSS_ENABLE_TESTS=OFF -DSPIRV_CROSS_SHARED=OFF -DSPIRV_CROSS_ENABLE_C_API=OFF
  run tools ninja -C "$T/spirv-cross-build" -j "$JOBS" spirv-cross
  run tools cmake -S app/thirdparty/uam -B "$T/uam-build" -G Ninja -DCMAKE_BUILD_TYPE=Release
  run tools ninja -C "$T/uam-build" -j "$JOBS" uam_tool
  mkdir -p out/glslang/StandAlone && ln -sf "$(command -v glslangValidator)" out/glslang/StandAlone/glslangValidator.exe
  touch "$LOGS/tools.done"
fi

if todo code "$LOGS/code.done"; then
  : > "$LOGS/code.log"
  say "code: PowerPC to C++ (a few minutes)"
  rm -f "$LOGS/code.done"
  (cd app && REXGLUE_DUMP_IMAGE=../out/renut_image.bin run code "$REXGLUE" --no-vfs_index codegen --ignore-stamp renut_manifest.toml)
  say "code: the optimising passes (about a quarter of an hour)"
  run code "$PY" tools/embed_watchdogs_assets.py
  run code "$PY" tools/shader_table_from_release.py "$PORT"
  RENUT_POST_JOBS="$JOBS" run code "$PY" tools/post_codegen.py
  touch "$LOGS/code.done"
fi

B=app/out/switch-release
if todo nro "$B/renut.nro"; then
  : > "$LOGS/nro.log"
  # The profile's files are named by the paths of the sources; in the repository @ROOT@ stands for this folder's.
  P="$ROOT/out/pgo-inplace" AT="${ROOT//\//#}"
  mkdir -p "$P"
  for f in pgo-inplace/*.gcda; do n="${f##*/}"; cp "$f" "$P/${n//@ROOT@/$AT}"; done
  run nro bash tools/configure_linux.sh "$B" -DBANJO_PGO=use -DBANJO_PGO_DIR_IN_PLACE="$P" -DBANJO_SWITCH_LTO_JOBS="$JOBS"
  B="$(realpath "$B")"
  say "nro: the port's own code, with $JOBS jobs"
  # First: the calls that would go past a hook of these are sent through it before the game's code is compiled.
  mapfile -t OWN < <(ninja -C "$B" -t targets all | sed -nE 's/^(CMakeFiles\/[^:]*\.obj): .*/\1/p' | grep -v renut_recomp)
  run nro ninja -C "$B" -j "$JOBS" "${OWN[@]}"
  run nro "$PY" tools/check_hook_calls.py --build "$B" --nm "$DEVKITPRO/devkitA64/bin/aarch64-none-elf-gcc-nm" --fix
  say "nro: the game's code (half an hour or more; the link at the end is quiet for a while)"
  run nro ninja -C "$B" -j "$JOBS" renut
fi

if [ "$STEPS" = "  " ] || [[ "$STEPS" == *" package "* ]]; then
  OUT=out/sdcard/switch/watchdogs-nx
  mkdir -p $OUT
  cp "$B/renut.nro" $OUT/watchdogs_nx.nro
  cp app/watchdogs_switch.toml $OUT/watchdogs_nx.toml
  say "done: copy watchdogs_nx.nro and watchdogs_nx.toml of $OUT over those in /switch/watchdogs-nx on the SD card (keep the old ones)"
fi
