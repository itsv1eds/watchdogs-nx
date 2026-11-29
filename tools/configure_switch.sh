#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cmake -S "$ROOT/app" -B "$ROOT/out/switch" -G Ninja \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
    -DCMAKE_EXPORT_COMPILE_COMMANDS=ON \
    -DREXSDK_DIR="$ROOT/vendor/rehatched-base/sdk" \
    -DCMAKE_TOOLCHAIN_FILE="$ROOT/vendor/rehatched-base/tools/switch/cmake/switch-devkitA64.cmake"
