#!/bin/bash
set -euo pipefail

if [[ "$(uname -s)" != Darwin ]]; then
  echo "macOS에서 빌드하세요." >&2
  exit 1
fi

root="$(cd "$(dirname "$0")/../.." && pwd)"
build_python="${GHOST_USER_BUILD_PYTHON:-python3}"
for tool in flutter swiftc codesign ditto hdiutil shasum; do
  if ! command -v "$tool" >/dev/null; then
    echo "$tool 명령이 필요합니다." >&2
    exit 1
  fi
done
if ! "$build_python" -c 'import sys, PyInstaller, certifi, PIL, dmgbuild; assert sys.version_info >= (3, 10)' >/dev/null 2>&1; then
  echo "Python 3.10 이상과 requirements-build.txt의 패키지가 필요합니다." >&2
  exit 1
fi

arch="$(uname -m)"
version="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$root/packaging/macos/Info.plist" 2>/dev/null || true)"
if [[ -z "$version" ]]; then
  echo "Info.plist에서 버전을 읽지 못했습니다." >&2
  exit 1
fi
dmg_name="Ghost-User-${version}-macos-${arch}.dmg"

dist_dir="$root/dist/macos"
release_dir="$dist_dir/release-${arch}"
mkdir -p "$root/.build" "$dist_dir"
work_dir="$(mktemp -d "$root/.build/macos.XXXXXX")"
trap 'rm -rf "$work_dir"' EXIT
build_id="$(uuidgen)"
printf '%s\n' "$build_id" > "$work_dir/ghost-user-build-id.txt"
image_root="$work_dir/image"
app="$image_root/Ghost User.app"
resources="$app/Contents/Resources"

echo "Flutter 웹 대시보드를 빌드합니다."
(
  cd "$root/dashboard"
  flutter build web --release --no-web-resources-cdn
)

echo "화면 문자 인식 도구를 빌드합니다."
swiftc "$root/packaging/macos/privacy_ocr.swift" -framework Vision \
  -module-cache-path "$work_dir/swift-cache" -o "$work_dir/privacy-ocr"

echo "Python 서버를 묶습니다."
PYINSTALLER_CONFIG_DIR="$work_dir/cache" "$build_python" -m PyInstaller \
  --noconfirm --onedir --name ghost-user-server \
  --paths "$root" --collect-data certifi \
  --add-binary "$work_dir/privacy-ocr:." \
  --add-data "$root/dashboard/build/web:dashboard/build/web" \
  --add-data "$root/ghost_user/gemini_setup.html:ghost_user" \
  --add-data "$work_dir/ghost-user-build-id.txt:." \
  --distpath "$work_dir/dist" --workpath "$work_dir/pyinstaller" --specpath "$work_dir" \
  "$root/packaging/macos/server_entry.py"

mkdir -p "$app/Contents/MacOS" "$resources/engine"
ditto "$work_dir/dist/ghost-user-server" "$resources/engine/ghost-user-server"
cp "$root/packaging/macos/Info.plist" "$app/Contents/Info.plist"
/usr/libexec/PlistBuddy -c "Add :GhostUserBuildID string $build_id" "$app/Contents/Info.plist"
cp "$root/packaging/macos/GhostUser.icns" "$resources/GhostUser.icns"
cp "$root/LICENSE" "$resources/LICENSE"
swiftc "$root/packaging/macos/launcher.swift" -framework AppKit -framework WebKit \
  -module-cache-path "$work_dir/swift-cache" -Xcc "-fmodules-cache-path=$work_dir/clang-cache" \
  -o "$app/Contents/MacOS/GhostUserLauncher"
codesign --force --deep --sign - "$app"
codesign --verify --deep --strict "$app"

staging="$work_dir/release"
mkdir -p "$staging"
dmg="$staging/$dmg_name"
"$build_python" -m dmgbuild -s "$root/packaging/macos/dmg_settings.py" \
  -D "app=$app" -D "background=$work_dir/dmg-background.png" "Ghost User" "$dmg"
ditto "$app" "$staging/Ghost User.app"
(
  cd "$staging"
  shasum -a 256 "$dmg_name" > "$dmg_name.sha256"
  shasum -a 256 -c "$dmg_name.sha256"
)
# 검증을 마친 결과만 배치하고 이전 릴리스는 휴지통으로 이동한다.
trash_dir=""
restore_releases() {
  if [[ -n "$trash_dir" ]]; then
    for old in "$trash_dir"/release-*; do
      if [[ -d "$old" ]]; then mv "$old" "$dist_dir/"; fi
    done
  fi
}
for old in "$dist_dir"/release-*; do
  if [[ -d "$old" ]]; then
    if [[ -z "$trash_dir" ]]; then
      trash_dir="$(mktemp -d "$HOME/.Trash/Ghost User 이전 빌드.XXXXXX")"
    fi
    if ! mv "$old" "$trash_dir/"; then
      restore_releases
      exit 1
    fi
  fi
done
if ! mv "$staging" "$release_dir"; then
  restore_releases
  exit 1
fi
if [[ -n "$trash_dir" ]]; then echo "이전 릴리스 휴지통 이동: $trash_dir"; fi
echo "앱과 DMG, 체크섬이 준비되었습니다. $release_dir"
echo "릴리스 파일: $release_dir/$dmg_name"
echo "체크섬 파일: $release_dir/$dmg_name.sha256"
