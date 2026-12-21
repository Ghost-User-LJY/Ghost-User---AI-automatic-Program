#!/bin/bash
set -euo pipefail

if [[ "$(uname -s)" != Darwin ]]; then
  echo "macOS에서 빌드하세요." >&2
  exit 1
fi

root="$(cd "$(dirname "$0")/../.." && pwd)"
build_python="${GHOST_USER_BUILD_PYTHON:-python3}"
for tool in flutter swiftc codesign ditto hdiutil; do
  if ! command -v "$tool" >/dev/null; then
    echo "$tool 명령이 필요합니다." >&2
    exit 1
  fi
done
if ! "$build_python" -c 'import sys, PyInstaller, certifi, PIL; assert sys.version_info >= (3, 10)' >/dev/null 2>&1; then
  echo "Python 3.10 이상과 requirements-build.txt의 패키지가 필요합니다." >&2
  exit 1
fi

mkdir -p "$root/.build" "$root/dist/macos"
work_dir="$(mktemp -d "$root/.build/macos.XXXXXX")"
image_root="$work_dir/image"
app="$image_root/Ghost User.app"
resources="$app/Contents/Resources"

echo "Flutter 웹 대시보드를 빌드합니다."
(
  cd "$root/dashboard"
  flutter build web --release --no-web-resources-cdn
)

echo "Python 서버를 묶습니다."
PYINSTALLER_CONFIG_DIR="$work_dir/cache" "$build_python" -m PyInstaller \
  --noconfirm --onedir --name ghost-user-server \
  --paths "$root" --collect-data certifi \
  --add-data "$root/dashboard/build/web:dashboard/build/web" \
  --add-data "$root/ghost_user/gemini_setup.html:ghost_user" \
  --distpath "$work_dir/dist" --workpath "$work_dir/pyinstaller" --specpath "$work_dir" \
  "$root/packaging/macos/server_entry.py"

mkdir -p "$app/Contents/MacOS" "$resources/engine"
ditto "$work_dir/dist/ghost-user-server" "$resources/engine/ghost-user-server"
cp "$root/packaging/macos/Info.plist" "$app/Contents/Info.plist"
cp "$root/packaging/macos/GhostUser.icns" "$resources/GhostUser.icns"
swiftc "$root/packaging/macos/launcher.swift" -framework AppKit -framework WebKit \
  -module-cache-path "$work_dir/swift-cache" -Xcc "-fmodules-cache-path=$work_dir/clang-cache" \
  -o "$app/Contents/MacOS/GhostUserLauncher"
codesign --force --deep --sign - "$app"
codesign --verify --deep --strict "$app"

dmg="$work_dir/Ghost-User.dmg"
hdiutil create -volname "Ghost User" -srcfolder "$image_root" -format UDZO "$dmg"
release_dir="$(mktemp -d "$root/dist/macos/release-$(uname -m)-XXXXXX")"
ditto "$app" "$release_dir/Ghost User.app"
cp "$dmg" "$release_dir/Ghost-User.dmg"
codesign --verify --deep --strict "$release_dir/Ghost User.app"
# 최신 빌드만 남기고 이전 빌드 앱과 임시 작업 폴더를 삭제한다.
for old in "$root"/dist/macos/release-*; do
  if [[ -d "$old" && "$old" != "$release_dir" ]]; then
    rm -rf "$old"
  fi
done
rm -rf "$root"/.build/macos.*
echo "앱과 DMG가 준비되었습니다. $release_dir"
