#!/usr/bin/env bash
# Build QEMU 8.2.2 with the ChronoCore device added to the mps2-an385 board.
#
#   tools/build_qemu.sh            -> qemu/build/qemu-system-arm
#
# - Source pinned to tag v8.2.2, commit 11aa0b1ff115b86160c4d37e7c37e6a6b13b77ea
#   (fetched from the official GitHub mirror github.com/qemu/qemu).
# - The three subprojects QEMU needs are pinned to the exact commits listed in
#   QEMU's own subprojects/*.wrap files (fetched from github.com/qemu/<name>).
# - Everything lives in qemu/src and qemu/build inside this repo (git-ignored).
#   The system qemu-system-arm is never touched.
# - Safe to re-run: existing folders are reused, nothing is deleted.
#
# Ubuntu/WSL build dependencies (once):
#   sudo apt-get install -y git ninja-build libglib2.0-dev libpixman-1-dev libfdt-dev \
#        flex bison python3-venv python3-distlib python3-setuptools pkg-config
# macOS (once): brew install ninja glib pixman dtc pkg-config meson
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$ROOT/qemu/src"
BUILD="$ROOT/qemu/build"
TAG="v8.2.2"
COMMIT="11aa0b1ff115b86160c4d37e7c37e6a6b13b77ea"
SUBPROJECTS="keycodemapdb:f5772a62ec52591ff6870b7e8ef32482371f22c6 \
berkeley-softfloat-3:b64af41c3276f97f0e181920400ee056b9c88037 \
berkeley-testfloat-3:e7af9751d9f9fd3b47911f51a5cfd08af256a9ab"
START=$(date +%s)

# 1. Source at the pinned commit
if [ ! -d "$SRC/.git" ]; then
  git clone --depth 1 --branch "$TAG" https://github.com/qemu/qemu.git "$SRC"
fi
GOT="$(git -C "$SRC" rev-parse HEAD)"
[ "$GOT" = "$COMMIT" ] || { echo "FAIL: QEMU source is $GOT, expected $COMMIT"; exit 1; }
echo "QEMU source OK: $TAG = $COMMIT"

# 2. Subprojects at the commits QEMU's .wrap files ask for
for entry in $SUBPROJECTS; do
  name="${entry%%:*}"; rev="${entry##*:}"
  dir="$SRC/subprojects/$name"
  grep -q "revision = $rev" "$SRC/subprojects/$name.wrap" \
    || { echo "FAIL: $name.wrap does not pin $rev"; exit 1; }
  if [ ! -d "$dir/.git" ]; then
    mkdir -p "$dir"
    git -C "$dir" init -q
    git -C "$dir" remote add origin "https://github.com/qemu/$name.git"
    git -C "$dir" fetch -q --depth 1 origin "$rev"
    git -C "$dir" checkout -q FETCH_HEAD
  fi
  [ "$(git -C "$dir" rev-parse HEAD)" = "$rev" ] || { echo "FAIL: $name not at $rev"; exit 1; }
  if [ -d "$SRC/subprojects/packagefiles/$name" ]; then
    cp -R "$SRC/subprojects/packagefiles/$name/." "$dir/"
  fi
  echo "subproject OK: $name = $rev"
done

# 3. Add ChronoCore: copy the device model, apply the board/meson patch once
cp "$ROOT/qemu/chronocore.c" "$SRC/hw/timer/chronocore.c"
PATCH="$ROOT/qemu/0001-mps2-an385-add-chronocore.patch"
if git -C "$SRC" apply --check "$PATCH" 2>/dev/null; then
  git -C "$SRC" apply "$PATCH"; echo "patch applied"
elif git -C "$SRC" apply --check -R "$PATCH" 2>/dev/null; then
  echo "patch already applied"
else
  echo "FAIL: patch does not apply cleanly"; exit 1
fi

# 4. Configure (only once) and build just the ARM system emulator
mkdir -p "$BUILD"
if [ ! -f "$BUILD/build.ninja" ]; then
  (cd "$BUILD" && "$SRC/configure" --target-list=arm-softmmu --disable-docs --disable-download --disable-werror \
      --disable-sdl --disable-gtk --disable-vnc --disable-opengl --disable-tools \
      --disable-guest-agent --disable-slirp)
fi
JOBS="$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 2)"
ninja -C "$BUILD" -j"$JOBS" qemu-system-arm

END=$(date +%s)
echo
"$BUILD/qemu-system-arm" --version | head -1
echo "Built: $BUILD/qemu-system-arm in $((END - START)) s"
du -sh "$SRC" "$BUILD" 2>/dev/null || true
