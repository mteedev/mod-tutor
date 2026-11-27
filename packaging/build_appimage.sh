#!/bin/sh
# build_appimage.sh VERSION - wraps dist/ModTutor (from PyInstaller) into an AppImage.
#   ./packaging/build_appimage.sh 1.0.0   ->   dist/ModTutor-1.0.0-x86_64.AppImage
# Needs appimagetool on PATH (or APPIMAGETOOL=/path/to/it).
set -eu
VERSION="${1:?give the version, e.g. 1.0.0}"
TOOL="${APPIMAGETOOL:-appimagetool}"
APPDIR=build/AppDir
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/lib/gio-modules" "$APPDIR/usr/share/applications" \
         "$APPDIR/usr/share/icons/hicolor/256x256/apps"
cp -r dist/ModTutor "$APPDIR/usr/lib/ModTutor"
cp packaging/linux/AppRun "$APPDIR/AppRun"
chmod +x "$APPDIR/AppRun"
cp packaging/linux/mod-tutor.desktop "$APPDIR/mod-tutor.desktop"
cp packaging/linux/mod-tutor.desktop "$APPDIR/usr/share/applications/"
cp modtutor/art/icon.png "$APPDIR/mod-tutor.png"
cp modtutor/art/icon.png "$APPDIR/usr/share/icons/hicolor/256x256/apps/mod-tutor.png"
ln -sf mod-tutor.png "$APPDIR/.DirIcon"
ARCH=x86_64 "$TOOL" --no-appstream "$APPDIR" "dist/ModTutor-$VERSION-x86_64.AppImage"
echo "Made dist/ModTutor-$VERSION-x86_64.AppImage"
