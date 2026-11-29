#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BASE="$ROOT/vendor/rehatched-base"
XENOS="$BASE/app/thirdparty/reblue-XenosRecomp"
DXC_DIR="$XENOS/thirdparty/dxc-bin"
DXC_REV=12395e36295f950361ca842d8cc461492412facc

[[ "$(uname -s)" == Darwin && "$(uname -m)" == arm64 ]] || {
    echo 'This bootstrap currently supports Apple Silicon macOS'; exit 1;
}
for tool in cmake ninja curl spirv-cross zstd; do
    command -v "$tool" >/dev/null || { echo "Missing host tool: $tool"; exit 1; }
done
[[ -d "$BASE/.git" ]] || { echo 'Run tools/bootstrap_macos.sh first'; exit 1; }
if ! git -C "$BASE" apply --reverse --check "$ROOT/patches/xenos-deko-only.patch" 2>/dev/null; then
    git -C "$BASE" apply --check "$ROOT/patches/xenos-deko-only.patch"
    git -C "$BASE" apply "$ROOT/patches/xenos-deko-only.patch"
fi

mkdir -p "$DXC_DIR/bin/arm64" "$DXC_DIR/lib/arm64" "$ROOT/out/host-tools/bin"
for item in bin/arm64/dxc-macos lib/arm64/libdxcompiler.dylib; do
    if [[ ! -f "$DXC_DIR/$item" ]]; then
        curl --fail --location --silent --show-error \
            "https://raw.githubusercontent.com/renderbag/dxc-bin/$DXC_REV/$item" -o "$DXC_DIR/$item"
    fi
done
cp "$DXC_DIR/bin/arm64/dxc-macos" "$ROOT/out/host-tools/bin/dxc"
chmod +x "$ROOT/out/host-tools/bin/dxc"
install_name_tool -add_rpath "$DXC_DIR/lib/arm64" "$ROOT/out/host-tools/bin/dxc"
"$ROOT/out/host-tools/bin/dxc" --version

cmake -S "$XENOS" -B "$ROOT/out/shader-tools" -G Ninja \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
    -DCMAKE_C_COMPILER=/usr/bin/clang -DCMAKE_CXX_COMPILER=/usr/bin/clang++ -DRENUT_RECOMP=ON
cmake --build "$ROOT/out/shader-tools" --target XenosRecomp -j2
bash "$BASE/tools/deko3d_build_tools.sh"
echo 'Host graphics tools are ready'
