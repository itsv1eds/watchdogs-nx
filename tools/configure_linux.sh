#!/usr/bin/env bash
# Configures a Switch build folder on a Linux PC with the author's release options (tools/build_switch_watchdogs.ps1).
#   tools/configure_linux.sh <build folder> [more -D options]
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# (The folder's real path: GCC names a profile's files by it, and BANJO_PGO=use finds them only under the same names.)
mkdir -p "$1"; B="$(realpath "$1")"; shift
export DEVKITPRO="${DEVKITPRO:-/opt/devkitpro}"
PY="$ROOT/tools/pyshim/python3"
T="$ROOT/out/deko3d_tools"
cmake -S "$ROOT/app" -B "$B" -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_TOOLCHAIN_FILE="$ROOT/tools/switch/cmake/switch-devkitA64.cmake" -DREXSDK_DIR="$ROOT/sdk" \
  -DPYTHON_EXECUTABLE="$PY" -DPython3_EXECUTABLE="$PY" \
  -DBANJO_DEKO3D_SPIRV_CROSS="$T/spirv-cross-build/spirv-cross" -DBANJO_DEKO3D_UAM="$T/uam-build/uam" \
  -DREXGLUE_SWITCH_NVK=OFF -DREX_THREADING_HORIZON_WAITS=ON -DBANJO_RENUT_RENDERER=ON -DWATCHDOGS_RENUT_HOOKS=ON \
  -DKATAMARI_RENUT_HOOKS=OFF -DBANJO_RENUT_RELEASE_SHADERS=ON -DKATAMARI_BUILTIN_CONFIG=ON -DBANJO_SWITCH_LTO=ON \
  -DBANJO_SWITCH_LTO_JOBS=12 -DSSASR_NO_AB=ON -DSSASR_NO_THREADSAFE_STATICS_MORE=ON -DBANJO_GENERATED_NO_TRAPPING_MATH=ON \
  -DBLUR_NEAR_EXACT=ON -DBLUR_CARD_VIEWS_ONLY=OFF -DSASRT_HOT_LR_ELIDE=ON "$@"
