#!/bin/bash
# Builds mono-2.0-bdwgc.dll (Windows x64) for KSP 1.12.5 from this repository on macOS (Apple Silicon or Intel), no sudo.
#
# Toolchain used for the release build (other versions will most likely work, but produce different bytes):
#   Homebrew llvm 23.1.4 (clang-cl, llvm-ml64), Homebrew lld 23.1.4 (lld-link), ninja 1.13.2, python3 (3.9+),
#   xwin 0.10.0 -> MSVC CRT 14.44.35220 + Windows SDK 10.0.26100 (static CRT, /MT).
#   brew install llvm lld ninja xwin
#
# Usage: ksp/build-windows-on-macos.sh [build-dir]        (default: ./build-win64)
# Env:   XWIN_DIR=...      reuse an existing `xwin splat` output (default: <build-dir>/xwin)
#        LLVM_BIN=...      directory with clang-cl / llvm-ml64 (default: $(brew --prefix llvm)/bin)
#        LLD_LINK=...      lld-link binary (default: lld-link from Homebrew lld)
#        EXTRA_CFLAGS=...  appended to the runtime compile flags
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
OUT=$(mkdir -p "${1:-$ROOT/build-win64}" && cd "${1:-$ROOT/build-win64}" && pwd)
XWIN_DIR=${XWIN_DIR:-$OUT/xwin}
LLVM_BIN=${LLVM_BIN:-$(brew --prefix llvm)/bin}
LLD_LINK=${LLD_LINK:-$(command -v lld-link || echo "$(brew --prefix lld)/bin/lld-link")}

for t in "$LLVM_BIN/clang-cl" "$LLVM_BIN/llvm-ml64" "$LLD_LINK"; do [ -x "$t" ] || { echo "missing $t (brew install llvm lld)"; exit 1; }; done
command -v ninja >/dev/null || { echo "missing ninja (brew install ninja)"; exit 1; }
"$LLVM_BIN/clang-cl" --version | head -1; "$LLD_LINK" --version

# 1. MSVC CRT + Windows SDK headers/libs (downloaded from Microsoft by xwin; you accept Microsoft's license)
if [ ! -d "$XWIN_DIR/crt" ]; then
  command -v xwin >/dev/null || { echo "missing xwin (brew install xwin)"; exit 1; }
  xwin --version
  xwin --accept-license --cache-dir "$OUT/xwin-cache" --arch x86_64 --variant desktop --sdk-version 10.0.26100 \
       ${XWIN_CRT_VERSION:+--crt-version "$XWIN_CRT_VERSION"} splat --output "$XWIN_DIR"
fi
grep -hE 'define _VC_CRT_(MAJOR|MINOR|BUILD)_VERSION' "$XWIN_DIR/crt/include/crtversion.h" | awk '{printf "%s ", $3} END {print "(MSVC CRT; release build used 14 44 35220)"}'

# 2. Generate build.ninja and build. KSP_RELEASE_DEFAULTS=1 = top-down heap + precise struct arrays on by default.
python3 -I "$ROOT/ksp/gen.py" --src "$ROOT" --out "$OUT" --xwin "$XWIN_DIR" \
  --clang-cl "$LLVM_BIN/clang-cl" --llvm-ml64 "$LLVM_BIN/llvm-ml64" --lld-link "$LLD_LINK" \
  --extra-cflags "/DKSP_RELEASE_DEFAULTS=1 ${EXTRA_CFLAGS:-}"
ninja -C "$OUT"
ls -l "$OUT/mono-2.0-bdwgc.dll" "$OUT/mono-2.0-bdwgc.pdb"
md5 -q "$OUT/mono-2.0-bdwgc.dll" 2>/dev/null || md5sum "$OUT/mono-2.0-bdwgc.dll"
