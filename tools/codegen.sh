#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REX="$ROOT/vendor/rehatched-base/sdk/out/mac-arm64/rexglue"
mkdir -p "$ROOT/out/logs"
cd "$ROOT/app"
export REXGLUE_DUMP_IMAGE="$ROOT/out/game_base_image.bin"
"$REX" codegen watchdogs_manifest.toml "$@" 2>&1 | tee "$ROOT/out/logs/codegen.log"
