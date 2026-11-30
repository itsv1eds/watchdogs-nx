#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BASE="$ROOT/vendor/rehatched-base"
PIN=e54087eeb70d75a3fab680ec87b1ea65cd1877e7
mkdir -p "$ROOT/vendor" "$ROOT/out/logs"
if [[ ! -d "$BASE/.git" ]]; then
    git clone --depth 1 https://github.com/slicey64/rehatched-nx.git "$BASE"
    git -C "$BASE" fetch --depth 1 origin "$PIN"
    git -C "$BASE" checkout --detach "$PIN"
fi
[[ "$(git -C "$BASE" rev-parse HEAD)" == "$PIN" ]] || { echo 'Unexpected SDK revision'; exit 1; }
if git -C "$BASE" apply --reverse --check "$ROOT/patches/rehatched-sdk.patch" 2>/dev/null; then
    echo 'Local SDK patch is already applied'
else
    git -C "$BASE" apply --check "$ROOT/patches/rehatched-sdk.patch"
    git -C "$BASE" apply "$ROOT/patches/rehatched-sdk.patch"
fi
if git -C "$BASE" apply --reverse --check "$ROOT/patches/rehatched-memory-diagnostics.patch" 2>/dev/null; then
    echo 'Memory failure diagnostics patch is already applied'
else
    git -C "$BASE" apply --check "$ROOT/patches/rehatched-memory-diagnostics.patch"
    git -C "$BASE" apply "$ROOT/patches/rehatched-memory-diagnostics.patch"
fi
cmake -S "$BASE/sdk" -B "$ROOT/out/host-tools" -G Ninja \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
    -DCMAKE_C_COMPILER=/usr/bin/clang -DCMAKE_CXX_COMPILER=/usr/bin/clang++
cmake --build "$ROOT/out/host-tools" --target rexglue -j3
if [[ ! -x "$ROOT/out/python/bin/python3" ]]; then
    python3 -m venv "$ROOT/out/python"
fi
"$ROOT/out/python/bin/python3" -m pip install xxhash capstone
