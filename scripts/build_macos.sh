#!/usr/bin/env bash
# Build the macOS .app and .dmg on a macOS runner (GitHub Actions).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-python3}"
VERSION="$("$PYTHON" -c 'import runpy; ns = runpy.run_path("pdf_workbench/constants.py"); print(ns["VERSION"])')"

case "$(uname -m)" in
  arm64) ARCH="arm64" ;;
  x86_64) ARCH="x64" ;;
  *) echo "Unsupported macOS architecture: $(uname -m)" >&2; exit 1 ;;
esac

echo "Building PDF 工作台 ${VERSION} for macOS ${ARCH}"

# The Windows-built .icns is not checked in: generate it from the common PNG.
ICONSET="build/icon.iconset"
rm -rf "$ICONSET" assets/icon.icns
mkdir -p "$ICONSET"
for spec in "16 16x16" "32 16x16@2x" "32 32x32" "64 32x32@2x" \
            "128 128x128" "256 128x128@2x" "256 256x256" "512 256x256@2x" \
            "512 512x512" "1024 512x512@2x"; do
  size="${spec%% *}"
  name="${spec##* }"
  sips -z "$size" "$size" assets/icon.png --out "$ICONSET/icon_${name}.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o assets/icon.icns

export PDF_WORKBENCH_VERSION="$VERSION"
"$PYTHON" -m PyInstaller packaging/macos/PDFWorkbench.spec \
  --noconfirm --clean --distpath dist/macos --workpath build/macos

APP="dist/macos/PDFWorkbench.app"
if [[ ! -d "$APP" ]]; then
  echo "PyInstaller output is missing: $APP" >&2
  exit 1
fi

# Packaged smoke check: offscreen lets it run on a headless runner.
SMOKE_DIR="build/smoke"
mkdir -p "$SMOKE_DIR"
SMOKE_PNG="$SMOKE_DIR/macos-smoke.png"
rm -f "$SMOKE_PNG"
QT_QPA_PLATFORM=offscreen "$APP/Contents/MacOS/PDFWorkbench" --smoke-shot "$SMOKE_PNG"
if [[ ! -s "$SMOKE_PNG" ]]; then
  echo "Packaged smoke test did not produce a screenshot." >&2
  exit 1
fi

# Drag-to-Applications disk image.
STAGING="build/dmg"
rm -rf "$STAGING"
mkdir -p "$STAGING"
cp -R "$APP" "$STAGING/"
ln -s /Applications "$STAGING/Applications"

DMG="dist/macos/PDFWorkbench-${VERSION}-macos-${ARCH}.dmg"
rm -f "$DMG"
hdiutil create -volname "PDF 工作台" -srcfolder "$STAGING" -ov -format UDZO "$DMG" >/dev/null
shasum -a 256 "$DMG" > "$DMG.sha256"

echo "DMG: $DMG ($(du -h "$DMG" | cut -f1))"
cat "$DMG.sha256"
