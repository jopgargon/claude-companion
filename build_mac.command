#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

CI_MODE=0
if [[ "${1:-}" == "--ci" ]]; then
  CI_MODE=1
fi

ARCH="$(uname -m)"
if [[ "$ARCH" == "arm64" ]]; then
  XRAY_ASSET="Xray-macos-arm64-v8a.zip"
  ARCH_TAG="AppleSilicon-arm64"
else
  XRAY_ASSET="Xray-macos-64.zip"
  ARCH_TAG="Intel-x64"
fi

echo "=== [1/5] Downloading official Xray-core for macOS ($ARCH_TAG) ==="
mkdir -p vendor/xray
TMP_ZIP="$(mktemp -t xray_mac_XXXXXX.zip)"
curl -fsSL --retry 3 -o "$TMP_ZIP" \
  "https://github.com/XTLS/Xray-core/releases/latest/download/${XRAY_ASSET}"
unzip -oq "$TMP_ZIP" -d vendor/xray
rm -f "$TMP_ZIP"
chmod +x vendor/xray/xray

if [[ "$CI_MODE" -eq 0 ]]; then
  echo "=== [2/5] Preparing local Python virtual environment ==="
  python3 -m venv .venv
  source .venv/bin/activate
fi

echo "=== [3/5] Installing Python dependencies & generating icon.icns ==="
python3 -m pip install --upgrade pip
python3 -m pip install -r requirements.txt
python3 scripts/generate_icns.py

echo "=== [4/5] Building ClaudeCompanion.app via PyInstaller ==="
rm -rf build dist
python3 -m PyInstaller --noconfirm --clean ClaudeCompanionMac.spec

echo "=== [5/5] Ad-hoc signing & packaging DMG + ZIP ==="
xattr -cr dist/ClaudeCompanion.app || true
codesign --force --deep --sign - dist/ClaudeCompanion.app

ZIP_OUT="dist/ClaudeCompanion-macOS-${ARCH_TAG}.zip"
DMG_OUT="dist/ClaudeCompanion-macOS-${ARCH_TAG}.dmg"
DMG_STAGE="$(mktemp -d -t claude_companion_dmg_XXXXXX)"

cp -R dist/ClaudeCompanion.app "${DMG_STAGE}/"
ln -s /Applications "${DMG_STAGE}/Applications"

hdiutil create -volname "Claude Companion" -srcfolder "$DMG_STAGE" -ov -format UDZO "$DMG_OUT"
rm -rf "$DMG_STAGE"

ditto -c -k --sequesterRsrc --keepParent dist/ClaudeCompanion.app "$ZIP_OUT"

echo ""
echo "Build complete!"
echo "  App: dist/ClaudeCompanion.app"
echo "  DMG: ${DMG_OUT}"
echo "  ZIP: ${ZIP_OUT}"
