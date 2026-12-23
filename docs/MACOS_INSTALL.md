# Ghost User macOS 설치와 빌드

## 설치

1. `Ghost-User-1.0.0-macos-arm64.dmg`처럼 버전이 포함된 DMG를 열고 `Ghost User.app`을 `Applications` 바로가기(응용 프로그램 폴더)로 드래그하여 복사합니다.
2. 앱을 실행하면 전용 Ghost User 창에서 대시보드가 열립니다. 연결할 수 있는 기존 Ghost User 서버가 있으면 그 서버에 연결하고, 없으면 내장 서버를 시작합니다. 대시보드는 메뉴의 `외부 브라우저로 열기`로 기본 브라우저에서도 열 수 있습니다.
3. Android Studio의 SDK Manager에서 **Android SDK Platform-Tools**와 **Android Emulator**를 설치하고, Device Manager에서 테스트용 AVD를 만듭니다.
4. `새 테스트` 화면의 `가상 기기 실행`에서 AVD를 선택하면 사용 가능한 빈 포트로 에뮬레이터가 시작됩니다. 부팅 완료까지 `부팅 완료를 기다리는 중…` 상태가 표시되고, 완료 후 기기 목록이 자동으로 새로고침되어 새 에뮬레이터가 선택됩니다. 부팅에 실패하거나 시간이 초과되면 오류와 다시 시도 안내가 표시됩니다.
5. `기기·앱 설정`에서 테스트할 에뮬레이터를 선택하고 테스트 앱을 준비합니다. APK를 선택하면 설치 후 패키지 이름이 자동으로 채워집니다. 이미 설치된 앱은 패키지 이름을 입력하고 `설치 확인`을 실행합니다. 패키지 설치를 확인한 뒤 설정을 적용해야 테스트를 실행할 수 있습니다.
6. Gemini 설정에서 키를 저장하고 API 연결 테스트를 실행합니다. 규칙 기반 탐색을 선택하면 API 키 없이 시작할 수 있습니다.
7. 대시보드에서 시나리오를 실행하고 완료된 결과의 `결과 ZIP` 버튼(좁은 화면에서는 결과 메뉴의 `전체 결과 ZIP 저장`)을 눌러 JSON, 화면 증거와 충돌 로그를 ZIP으로 저장합니다.

설치된 앱에는 Python 서버와 빌드된 Flutter 웹 대시보드가 포함됩니다. Android SDK, 에뮬레이터와 테스트 앱은 별도로 준비합니다. Android SDK는 `ANDROID_HOME`, `ANDROID_SDK_ROOT`, `~/Library/Android/sdk`, `~/Android/Sdk`에서 탐색하며, `가상 기기 실행`에는 SDK의 `emulator`가 필요합니다. ADB는 `ADB_PATH`, `PATH`, `ANDROID_HOME`, `ANDROID_SDK_ROOT`, 기본 SDK 경로에서 탐색합니다.

기본 포트 8765가 사용 중이면 실행기가 8766~8775에서 사용 가능한 포트를 선택합니다. 실행기는 8765~8775 포트를 차례로 확인해 이미 응답하는 Ghost User 서버가 있으면 그 서버와 해당 포트의 대시보드를 엽니다.

Gemini 키는 macOS Keychain에 저장됩니다. Gemini 모드는 화면 이미지와 UI 정보, 최근 행동 기록을 Google Gemini API로 전송합니다. 테스트 앱과 합성 데이터를 사용하세요.

새로운 탐색은 UI 트리에서 발견한 비밀번호·일반 입력 필드와 인식 가능한 이메일, 전화번호, 카드 번호, 일부 키 패턴을 가립니다. 비공개 입력에 초점이 있으면 전체 캡처를 가립니다. macOS에서는 모든 캡처에서 로컬 OCR로 화면 이미지 속 텍스트도 인식해 민감 패턴이나 비밀번호·이메일·주소·이름 같은 비공개 필드명과 일치하는 영역을 가립니다. OCR을 실행할 수 없거나 실패하면 전체 화면을 가립니다. OCR이 인식하지 못한 텍스트, 이미지 안의 비텍스트 정보, 민감 패턴에 해당하지 않는 값은 자동으로 감지되지 않을 수 있습니다. 기존 실행 기록은 생성 당시의 캡처를 포함하므로 공유 전에 확인하세요.

Gemini 탐색 설정에서 `화면 미리보기 · 가리기`를 열고 숨길 영역을 드래그할 수 있습니다. 고정 영역은 화면에 비례하는 좌표로 저장되며 테스트 중 이미지와 겹치는 UI 라벨·행동 후보에도 적용됩니다. 테스트가 시작되면 자동·고정 가림을 모든 캡처에 적용하고 Gemini 분석과 탐색을 자동으로 진행합니다. 고정 위치는 앱 화면 구조가 바뀌면 다시 확인하세요.

실행 기록은 `~/Library/Application Support/Ghost User/runs`에, 서버 로그는 `~/Library/Logs/Ghost User/server.log`에 저장됩니다. 실행기를 종료하면 이 실행기가 시작한 서버가 탐색 중지를 요청하고 환경 복원을 기다립니다. 이미 실행 중인 Ghost User 서버에 연결한 경우 해당 서버는 계속 실행됩니다.

현재 빌드는 로컬 **ad hoc 서명**을 사용하므로 첫 실행 시 Gatekeeper 경고가 나타날 수 있습니다. 경고가 나타나면 Finder에서 `Ghost User.app`을 오른쪽 클릭해 `열기`를 선택하거나, 시스템 설정 → 개인정보 보호 및 보안에서 `확인 없이 열기`를 선택합니다. 정식 배포에는 Apple Developer ID 서명과 공증이 필요합니다. 빌드는 실행한 Mac의 CPU 아키텍처를 대상으로 합니다.

## 개발자 빌드

macOS, Xcode 명령줄 도구, Flutter SDK, Python 3.10 이상이 필요합니다. 빌드 의존성은 별도 가상 환경에 설치합니다.

```bash
python3 -m venv .build/venv
.build/venv/bin/python -m pip install -r packaging/macos/requirements-build.txt
GHOST_USER_BUILD_PYTHON="$PWD/.build/venv/bin/python" bash packaging/macos/build.sh
```

빌드 스크립트는 Flutter 웹 리소스, Python 서버, 실행기를 묶고 서명 검증 후 DMG를 생성합니다. 결과는 `dist/macos/release-<아키텍처>/`에 저장되며, `Info.plist`의 `CFBundleShortVersionString`과 현재 아키텍처를 사용해 `Ghost-User-<버전>-macos-<아키텍처>.dmg`와 `.sha256` 체크섬 파일을 자동으로 만듭니다. 새 빌드가 준비되면 이전 `dist/macos/release-*` 디렉터리는 휴지통으로 이동하고, 임시 작업 폴더는 스크립트가 끝날 때 삭제합니다.

## 확인

```bash
release_dir="dist/macos/release-$(uname -m)"
codesign --verify --deep --strict "$release_dir/Ghost User.app"
hdiutil verify "$release_dir"/Ghost-User-*-macos-*.dmg
(
  cd "$release_dir"
  shasum -a 256 -c Ghost-User-*-macos-*.dmg.sha256
)
```

앱을 실행한 뒤 대시보드 연결과 ADB 상태를 확인합니다. `새 테스트` 화면에서 `가상 기기 실행`으로 AVD를 선택해 부팅 대기 표시, 기기 목록 자동 새로고침과 새 에뮬레이터 선택을 확인합니다. Gemini API 호출은 설정한 키와 테스트 앱을 사용해 별도로 실행합니다.
