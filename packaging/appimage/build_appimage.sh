#!/usr/bin/env bash
set -euo pipefail

# Build a portable Linux x86_64 AppImage for Jarvis AI (Mark LVIII).
# Run on Linux (Ubuntu/Debian/Kali) with Python 3.11-3.13.

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
APP_NAME="JarvisAI"
DIST_DIR="${ROOT_DIR}/dist"
WORK_DIR="${ROOT_DIR}/build/appimage"
APPDIR="${WORK_DIR}/${APP_NAME}.AppDir"

cd "${ROOT_DIR}"

echo "▶ Installing build dependencies (PyInstaller)..."
python3 -m pip install --upgrade pip
python3 -m pip install -r requirements.txt pyinstaller

rm -rf "${APPDIR}" "${DIST_DIR}/${APP_NAME}" "${WORK_DIR}/pyinstaller"
mkdir -p "${APPDIR}/usr/bin" "${APPDIR}/usr/share/applications" "${APPDIR}/usr/share/icons/hicolor/256x256/apps"

echo "▶ Bundling Jarvis AI with PyInstaller..."
python3 -m PyInstaller \
  --noconfirm \
  --clean \
  --onedir \
  --windowed \
  --name "jarvis-ai" \
  --workpath "${WORK_DIR}/pyinstaller" \
  --distpath "${DIST_DIR}" \
  --add-data "actions:actions" \
  --add-data "agents:agents" \
  --add-data "config/__init__.py:config" \
  --add-data "config/jarvis.ico:config" \
  --add-data "core/face_model.obj:core" \
  --add-data "core/prompt.txt:core" \
  --add-data "dashboard/static:dashboard/static" \
  --add-data "locales:locales" \
  --add-data "models:models" \
  --add-data "plugins:plugins" \
  --add-data "providers:providers" \
  --hidden-import "PyQt6.QtMultimedia" \
  --hidden-import "PyQt6.QtMultimediaWidgets" \
  --hidden-import "sounddevice" \
  --hidden-import "google.genai" \
  main.py

cp -r "${DIST_DIR}/jarvis-ai/"* "${APPDIR}/usr/bin/"
cp "${ROOT_DIR}/packaging/appimage/jarvis-ai.desktop" "${APPDIR}/jarvis-ai.desktop"
cp "${ROOT_DIR}/packaging/appimage/jarvis-ai.desktop" "${APPDIR}/usr/share/applications/jarvis-ai.desktop"
cp "${ROOT_DIR}/packaging/appimage/jarvis.png" "${APPDIR}/jarvis.png"
cp "${ROOT_DIR}/packaging/appimage/jarvis.png" "${APPDIR}/usr/share/icons/hicolor/256x256/apps/jarvis.png"

cat > "${APPDIR}/AppRun" <<'EOF'
#!/usr/bin/env bash
HERE="$(dirname "$(readlink -f "${0}")")"
export PATH="${HERE}/usr/bin:${PATH}"
export LD_LIBRARY_PATH="${HERE}/usr/bin:${LD_LIBRARY_PATH:-}"
exec "${HERE}/usr/bin/jarvis-ai" "$@"
EOF
chmod +x "${APPDIR}/AppRun"

APPIMAGETOOL="${WORK_DIR}/appimagetool-x86_64.AppImage"
if [ ! -x "${APPIMAGETOOL}" ]; then
  echo "▶ Downloading appimagetool..."
  curl -fsSL -o "${APPIMAGETOOL}" \
    "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage"
  chmod +x "${APPIMAGETOOL}"
fi

mkdir -p "${DIST_DIR}"
OUT_APPIMAGE="${DIST_DIR}/${APP_NAME}-x86_64.AppImage"
echo "▶ Packaging ${OUT_APPIMAGE}..."
ARCH=x86_64 "${APPIMAGETOOL}" --appimage-extract-and-run "${APPDIR}" "${OUT_APPIMAGE}"
chmod +x "${OUT_APPIMAGE}"

echo "✅ Built AppImage: ${OUT_APPIMAGE}"
