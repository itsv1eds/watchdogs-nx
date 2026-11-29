#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SDK="$ROOT/vendor/rehatched-base/sdk"
OUT="$ROOT/out/memory-probe"
CXX="${DEVKITPRO:-/opt/devkitpro}/devkitA64/bin/aarch64-none-elf-g++"
ELF2NRO="${DEVKITPRO:-/opt/devkitpro}/tools/bin/elf2nro"
mkdir -p "$OUT"
"$CXX" -std=gnu++17 -O2 -g -fPIE -mtp=soft -ftls-model=local-exec -D__SWITCH__ -DNX \
  -I"$SDK/src/core" -I"${DEVKITPRO:-/opt/devkitpro}/libnx/include" \
  -specs="${DEVKITPRO:-/opt/devkitpro}/libnx/switch.specs" \
  "$ROOT/tools/memory_probe.cpp" \
  "$SDK/src/core/guest_memory_switch.cpp" \
  "$SDK/src/core/switch_own_process_handle.cpp" \
  -L"${DEVKITPRO:-/opt/devkitpro}/libnx/lib" -lnx -o "$OUT/memory_probe.elf"
"${DEVKITPRO:-/opt/devkitpro}/tools/bin/nacptool" --create "WD Memory Probe" "Local" "0.0.1" "$OUT/memory_probe.nacp"
"$ELF2NRO" "$OUT/memory_probe.elf" "$OUT/memory_probe.nro" --nacp="$OUT/memory_probe.nacp"
printf 'ELF: %s\nNRO: %s\n' "$OUT/memory_probe.elf" "$OUT/memory_probe.nro"
