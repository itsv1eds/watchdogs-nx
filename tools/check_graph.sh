#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SDK="$ROOT/vendor/rehatched-base/sdk"
clang++ -std=c++23 -DSPDLOG_FMT_EXTERNAL -DSPDLOG_COMPILED_LIB \
    -I"$SDK/include" -I"$SDK/src/codegen" -I"$SDK/thirdparty/fmt/include" \
    -I"$SDK/thirdparty/spdlog/include" -I"$SDK/thirdparty/simde" \
    "$ROOT/tools/graph_regression.cpp" "$SDK/out/mac-arm64/librexcodegen.a" \
    -L"$SDK/out/mac-arm64" -lrexruntime -lfmt -lspdlog -ldisasm -lxxhash \
    "-Wl,-rpath,$SDK/out/mac-arm64" -o "$ROOT/out/graph_regression"
"$ROOT/out/graph_regression"
