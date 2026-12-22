# Ghost User macOS 릴리스 절차

저장소 루트에서 실행합니다. 아래 예시는 `v1.0.0` 기준입니다. 다음 릴리스에서는 버전 값과 `docs/releases/v<버전>.md`만 바꾸면 명령이 그대로 동작합니다.

## 1. 버전 정하기

릴리스 버전은 다음 값을 맞춥니다.

- `packaging/macos/Info.plist`의 `CFBundleShortVersionString`: 현재 `1.0.0`
- `packaging/macos/Info.plist`의 `CFBundleVersion`: 현재 `1`
- `dashboard/pubspec.yaml`의 `version`: 현재 `1.0.0+1`

값을 올린 뒤 `docs/releases/v<버전>.md`에 릴리스 노트를 만듭니다. Git 태그는 `v1.0.0`처럼 `v`를 붙입니다.

## 2. 빌드하기

macOS Apple Silicon에서 실행합니다. Flutter SDK, Xcode 명령줄 도구, Python 3.10 이상이 필요합니다.

```bash
python3 -m venv .build/venv
.build/venv/bin/python -m pip install -r packaging/macos/requirements-build.txt
GHOST_USER_BUILD_PYTHON="$PWD/.build/venv/bin/python" bash packaging/macos/build.sh
```

빌드 결과는 `dist/macos/release-<arch>/`에 남습니다. 이 폴더에 아래 파일이 자동으로 생성됩니다.

- `Ghost-User-<버전>-macos-<arch>.dmg`
- `Ghost-User-<버전>-macos-<arch>.dmg.sha256`

`build.sh`는 `Info.plist`의 버전과 빌드한 Mac의 `uname -m` 값으로 이름을 정합니다. 앱 번들에는 `Contents/Resources/LICENSE`가 포함됩니다. 새 빌드와 체크섬 검증이 완료되면 이전 `dist/macos/release-*` 폴더는 macOS 휴지통으로 이동하고, 임시 작업 폴더는 스크립트가 끝날 때 삭제됩니다. `dist/`는 `.gitignore` 대상이라 Git에 커밋하지 않습니다.

## 3. 검증하기

`build.sh`가 체크섬을 만들고 `shasum -a 256 -c`로 검증합니다. 빌드 후 최신 결과를 다시 확인하려면 아래 명령을 실행합니다.

```bash
release_dir="dist/macos/release-$(uname -m)"
version="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' packaging/macos/Info.plist)"
base="Ghost-User-${version}-macos-$(uname -m)"

hdiutil verify "$release_dir/${base}.dmg"
codesign --verify --deep --strict "$release_dir/Ghost User.app"
(cd "$release_dir" && shasum -a 256 -c "${base}.dmg.sha256")
```

체크섬 파일은 `<64자리 SHA-256 해시>  Ghost-User-<버전>-macos-<arch>.dmg` 형식의 한 줄입니다. DMG를 다시 빌드하면 해시가 바뀌고 체크섬 파일도 함께 다시 만들어집니다. 사용자는 DMG와 체크섬 파일을 같은 폴더에 받은 뒤 `shasum -a 256 -c Ghost-User-<버전>-macos-<arch>.dmg.sha256`로 확인합니다.

## 4. GitHub Releases에 올리기

로컬 `main`을 원격 `main`과 동기화한 뒤 최신 커밋을 푸시합니다. GitHub CLI에 로그인되어 있어야 합니다.

### GitHub CLI 사용

```bash
release_dir="dist/macos/release-$(uname -m)"
version="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' packaging/macos/Info.plist)"
base="Ghost-User-${version}-macos-$(uname -m)"

gh release create "v${version}" \
  "$release_dir/${base}.dmg" \
  "$release_dir/${base}.dmg.sha256" \
  --repo Ghost-User-LJY/Ghost-User---AI-automatic-Program \
  --target main \
  --title "Ghost User v${version}" \
  --notes-file "docs/releases/v${version}.md" \
  --latest
```

### GitHub 웹 사용

아래 예시는 `v1.0.0` 기준입니다.

1. 저장소의 **Releases → Draft a new release**를 엽니다.
2. **Choose a tag**에서 새 태그 `v1.0.0`을 만들고 대상 브랜치로 `main`을 선택합니다.
3. Release title에 `Ghost User v1.0.0`을 입력하고, 설명에 `docs/releases/v1.0.0.md` 내용을 붙여 넣습니다.
4. **Attach binaries**에 `Ghost-User-1.0.0-macos-arm64.dmg`와 `Ghost-User-1.0.0-macos-arm64.dmg.sha256`를 올립니다.
5. **Set as the latest release**를 선택하고 **Publish release**를 누릅니다.

## 5. 배포 전 확인 사항

- 현재 빌드는 Apple Silicon(arm64) 전용입니다.
- 현재 서명은 로컬 **ad hoc 서명**입니다. 다른 사람이 내려받아 실행하면 Gatekeeper 경고가 나타날 수 있습니다. 정식 배포에는 Apple Developer ID 서명과 공증이 필요합니다.
- 앱은 Android SDK Platform-Tools, Android 에뮬레이터, 테스트 앱이 별도로 필요합니다.
- 테스트용 앱과 합성 데이터에서만 사용하고, Gemini 모드는 화면 이미지와 UI 정보가 Google Gemini API로 전송된다는 점을 릴리스 설명에 적습니다.

## 6. 릴리스 후 확인

```bash
gh api repos/Ghost-User-LJY/Ghost-User---AI-automatic-Program/releases/latest \
  --jq '{tag: .tag_name, prerelease: .prerelease, assets: [.assets[] | {name, size}]}'
```

`latest` 릴리스에 DMG와 `.sha256` 파일이 모두 표시되는지 확인합니다. 체크섬 파일을 내려받아 `shasum -a 256 -c`가 통과하는지도 확인합니다. 랜딩 페이지의 다운로드 버튼은 최신 릴리스의 DMG와 체크섬 파일로 연결되어 있으므로 릴리스 발행 후 바로 사용할 수 있습니다.

## 7. 랜딩 페이지 배포

랜딩 페이지는 `.github/workflows/pages.yml`이 `site/` 폴더를 GitHub Pages로 배포합니다. 최초 1회 저장소 설정이 필요합니다.

1. `https://github.com/Ghost-User-LJY/Ghost-User---AI-automatic-Program/settings/pages`를 엽니다.
2. **Build and deployment → Source**에서 **GitHub Actions**를 선택합니다.
3. `main`에 `site/**` 또는 워크플로 변경을 푸시하거나 **Actions → Deploy landing page to GitHub Pages → Run workflow**를 실행합니다.

배포 주소는 `https://ghost-user-ljy.github.io/Ghost-User---AI-automatic-Program/`입니다. Pages 설정 전에는 워크플로의 Configure Pages 단계가 실패합니다.
