#!/bin/bash
# Build Brogue CE 1.15.1 for Windows (x86_64) via mingw-w64 cross-compiler.
#
# Default: builds the LOCALIZED (Chinese) version.
#   1. Runs tools/apply-translation.py to regenerate src-zh/ from src/
#      (src/ holds the upstream + CJK rendering engine changes).
#   2. Runs tools/subset-font.py --check-only to verify the subset font
#      covers every character used by the translation.
#   3. Cross-compiles src-zh/ to src-zh/bin/brogue.exe and copies the
#      runtime DLLs next to it.
#
# Use --english to build the English version from src/ instead
# (regression testing against the untranslated game).
#
# Requires: gcc-mingw-w64-x86-64, SDL2 + SDL2_image + SDL2_ttf mingw dev
# packages in deps/.
# Usage: ./build-windows.sh [--english]
set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"
DEPS="$ROOT/deps"
SDL2_PREFIX="$DEPS/SDL2-2.32.10/x86_64-w64-mingw32"
SDL2IMG_PREFIX="$DEPS/SDL2_image-2.8.12/x86_64-w64-mingw32"
SDL2TTF_PREFIX="$DEPS/SDL2_ttf-2.24.0/x86_64-w64-mingw32"

# SDL2_ttf (CJK text) must be present: the game links it and ships its DLL.
if [ ! -f "$SDL2TTF_PREFIX/lib/libSDL2_ttf.dll.a" ]; then
    echo "ERROR: SDL2_ttf mingw dev package not found at $SDL2TTF_PREFIX" >&2
    echo "Expected: $SDL2TTF_PREFIX/lib/libSDL2_ttf.dll.a (from SDL2_ttf-devel-*-mingw.tar.gz in deps/)" >&2
    exit 1
fi
if [ ! -f "$SDL2TTF_PREFIX/bin/SDL2_ttf.dll" ]; then
    echo "ERROR: SDL2_ttf.dll not found at $SDL2TTF_PREFIX/bin/SDL2_ttf.dll" >&2
    exit 1
fi

mkdir -p "$ROOT/tools/bin"
ln -sf /usr/bin/x86_64-w64-mingw32-windres "$ROOT/tools/bin/windres"
export PATH="$ROOT/tools/bin:$PATH"

if [ "${1:-}" = "--english" ]; then
    SRC="$ROOT/src"
    echo "Building ENGLISH version from $SRC"
else
    # Localized build: regenerate src-zh/ from src/ + translation tables.
    echo "=== Applying translation (src/ -> src-zh/) ==="
    python3 "$ROOT/tools/apply-translation.py" --force
    echo "=== Verifying subset font covers all translated characters ==="
    python3 "$ROOT/tools/subset-font.py" --check-only
    SRC="$ROOT/src-zh"
    echo "Building LOCALIZED (Chinese) version from $SRC"
fi

# Clean any Linux .o files so the Windows build is fresh
find "$SRC" -name '*.o' -delete
rm -f "$SRC/bin/brogue.exe"

cd "$SRC"
make SYSTEM=WINDOWS \
    CC=x86_64-w64-mingw32-gcc \
    SDL_CONFIG="$SDL2_PREFIX/bin/sdl2-config" \
    CFLAGS="-I$SDL2IMG_PREFIX/include/SDL2 -I$SDL2TTF_PREFIX/include/SDL2" \
    LDLIBS="-L$SDL2IMG_PREFIX/lib -L$SDL2TTF_PREFIX/lib" \
    bin/brogue.exe

echo "Built: $SRC/bin/brogue.exe"
file "$SRC/bin/brogue.exe"

# Copy the runtime DLLs next to the exe and verify they are all present.
# SDL2_ttf.dll only depends on SDL2.dll + system DLLs (FreeType is linked
# statically into it), but all three SDL DLLs must ship with the exe.
for dll in "$SDL2_PREFIX/bin/SDL2.dll" "$SDL2IMG_PREFIX/bin/SDL2_image.dll" "$SDL2TTF_PREFIX/bin/SDL2_ttf.dll"; do
    cp -f "$dll" "$SRC/bin/"
done
for dll in SDL2.dll SDL2_image.dll SDL2_ttf.dll; do
    if [ ! -f "$SRC/bin/$dll" ]; then
        echo "ERROR: missing runtime DLL next to the exe: $SRC/bin/$dll" >&2
        exit 1
    fi
done
echo "Runtime DLLs OK: $(ls "$SRC/bin/"*.dll)"
# Verify SDL2_ttf.dll's own imports resolve to SDL2.dll + system DLLs only.
missing_imports=$(x86_64-w64-mingw32-objdump -p "$SRC/bin/SDL2_ttf.dll" | grep "DLL Name:" | awk '{print $3}' | grep -v -i -E '^(SDL2\.dll|GDI32\.dll|KERNEL32\.dll|msvcrt\.dll|RPCRT4\.dll|USER32\.dll|USP10\.dll)$' || true)
if [ -n "$missing_imports" ]; then
    echo "ERROR: SDL2_ttf.dll has unexpected DLL dependencies (would be missing at runtime): $missing_imports" >&2
    exit 1
fi
echo "SDL2_ttf.dll dependencies OK (SDL2.dll + system DLLs only)"
