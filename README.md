<div align="center">
  <img src="site/assets/ghost.png" alt="Ghost User 로고" width="96" />
  <h1>Ghost User</h1>
  <p><strong>사용자처럼 Android 앱을 탐색하는 자동 QA 도구</strong></p>
  <p>테스트 목표를 설정하면 앱을 탐색하고, 결함의 증거와 재현 기록을 수집합니다.</p>
  <p>
    <a href="https://github.com/Ghost-User-LJY/Ghost-User---AI-automatic-Program/actions/workflows/unit-tests.yml"><img src="https://github.com/Ghost-User-LJY/Ghost-User---AI-automatic-Program/actions/workflows/unit-tests.yml/badge.svg" alt="Tests" /></a>
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue" alt="MIT License" /></a>
    <img src="https://img.shields.io/badge/macOS-Apple%20Silicon-555" alt="macOS Apple Silicon" />
    <img src="https://img.shields.io/badge/Android-Emulator-3DDC84" alt="Android Emulator" />
  </p>
  <p>
    <a href="https://ghost-user-ljy.github.io/Ghost-User---AI-automatic-Program/">웹사이트</a> ·
    <a href="https://github.com/Ghost-User-LJY/Ghost-User---AI-automatic-Program/releases">Releases</a> ·
    <a href="docs/MACOS_INSTALL.md">설치 가이드</a> ·
    <a href="https://github.com/Ghost-User-LJY/Ghost-User---AI-automatic-Program/issues">이슈 제보</a>
  </p>
</div>

![Ghost User 대시보드 예시](site/assets/dashboard-preview.png)

<p align="center"><sub>합성 테스트 데이터로 구성한 대시보드 예시</sub></p>

## 주요 기능

- **자동 탐색** · 터치, 스크롤, 뒤로 가기를 실행하고 자연어 테스트 목표를 검증합니다.
- **결함 탐지** · 앱 충돌, ANR, 로딩 지연과 UI·기능 이상 후보를 기록합니다.
- **실시간 대시보드** · 테스트 진행 상황, 클릭 위치, 화면 캡처와 탐색 기록을 확인합니다.
- **회귀 비교** · 동일한 조건의 이전 실행과 비교해 신규·지속·미관찰 결함 및 체크포인트 변화를 확인합니다.
- **개인정보 보호** · UI 정보와 로컬 OCR 기반 자동 마스킹, 사용자 지정 가리기 및 식별 가능한 위험 행동 차단을 지원합니다.
- **반복 가능한 테스트** · 프로젝트 설정, 여러 에뮬레이터 병렬 실행, 행동 재실행, HTML 보고서 및 결과 ZIP을 지원합니다.
- **Android Studio 연동** · 대시보드에서 AVD 실행, 부팅 완료 대기, 자동 기기 선택 및 APK 설치를 지원합니다.

## 탐색 방식

| | 규칙 기반 탐색 | Gemini AI 탐색 |
|---|---|---|
| API 키 | 필요 없음 | 필요 |
| 동작 | UI 요소를 규칙에 따라 조작 | 화면과 UI 정보를 분석해 다음 행동 결정 |
| 결함 확인 | 충돌 등 실행 중 이상 감지 | UI·기능 이상 후보 및 목표 달성 여부 판단 |
| 추천 용도 | 기초 탐색, 안정성 확인 | 자연어 시나리오, 복잡한 화면 검증 |

## 시작하기

### macOS 앱

배포용 DMG는 [GitHub Releases](https://github.com/Ghost-User-LJY/Ghost-User---AI-automatic-Program/releases)에서 공개합니다.

**지원 환경**

- macOS Apple Silicon (arm64)
- Android Studio의 Android SDK Platform-Tools, Android Emulator와 테스트용 AVD
- Gemini API 키 (AI 탐색을 사용할 경우)

1. DMG를 열고 `Ghost User.app`을 응용 프로그램 폴더에 복사합니다.
2. Ghost User를 실행하고 `새 테스트`에서 AVD를 선택합니다.
3. 테스트할 앱을 설치하거나 기존 앱의 패키지 이름을 지정합니다.
4. 탐색 방식과 시나리오를 선택해 테스트를 실행합니다.
5. 실행 결과를 확인하고 HTML 보고서 또는 ZIP으로 저장합니다.

현재 DMG는 ad hoc 서명 빌드로, 최초 실행 시 Gatekeeper 경고가 나타날 수 있습니다. 자세한 절차는 [macOS 설치 가이드](docs/MACOS_INSTALL.md)를 참고하세요.

## 시나리오 예시

사용자 지정 시나리오에 테스트 목표를 입력하면 Gemini가 화면을 탐색하면서 체크포인트를 확인합니다.

```text
상품 목록에서 상품 상세 화면을 연다.
상세 화면의 상품 정보를 확인한다.
상품 목록으로 돌아온다.
```

테스트 완료 후 스크린샷, AI 판단, 행동 기록, 체크포인트 및 회귀 비교 결과를 확인할 수 있습니다. AI가 표시한 의심 결함은 재현을 통해 확인하세요.

## 개인정보 보호

Gemini 모드에서는 마스킹된 화면 이미지와 UI 정보, 최근 행동 기록을 Google Gemini API로 전송합니다.

- UI 트리와 macOS 로컬 OCR을 기반으로 민감 정보를 가립니다.
- `화면 미리보기 · 가리기`에서 추가 가리기 영역을 저장할 수 있습니다.
- OCR 실패 시 화면 전체를 가립니다.

자동 마스킹으로 모든 민감 정보를 식별할 수 있는 것은 아니므로, 테스트용 앱과 합성 데이터를 사용하세요.

## 개발 환경에서 실행하기

Python 3.10 이상, Flutter SDK, Android SDK 및 실행 중인 Android 에뮬레이터가 필요합니다.

```bash
python3 -m venv .build/venv
.build/venv/bin/python -m pip install pillow certifi

cd dashboard
flutter pub get
flutter build apk --debug -t lib/demo.dart
~/Library/Android/sdk/platform-tools/adb install -r build/app/outputs/flutter-apk/app-debug.apk
flutter build web --release --no-web-resources-cdn
cd ..

.build/venv/bin/python -m ghost_user.server
```

브라우저에서 `http://127.0.0.1:8765`를 엽니다. Gemini API 키는 `http://127.0.0.1:8765/gemini`에서 설정하거나 실행 환경의 `GEMINI_API_KEY` 변수를 사용합니다. 필요하면 `GEMINI_MODEL`도 지정할 수 있습니다.

## 프로젝트 구성

| 경로 | 역할 |
|---|---|
| `ghost_user/` | Python 탐색 엔진, Android 드라이버, 서버, 보고서 |
| `dashboard/` | Flutter 대시보드 및 Android 데모 |
| `packaging/` | macOS 앱·DMG 패키징 |
| `site/` | GitHub Pages 랜딩 페이지 |
| `docs/` | 설치 및 릴리스 문서 |
| `tests/` | Python 테스트 |

## 테스트

```bash
.build/venv/bin/python -m unittest discover -s tests -v
cd dashboard
dart analyze lib test
flutter test
```

[GitHub Actions](https://github.com/Ghost-User-LJY/Ghost-User---AI-automatic-Program/actions)에서 자동 테스트 결과를 확인할 수 있습니다.

## 문서 및 라이선스

- [macOS 설치·빌드](docs/MACOS_INSTALL.md)
- [릴리스 절차](docs/RELEASE.md)
- [v1.0.0 릴리스 노트](docs/releases/v1.0.0.md)

Ghost User는 [MIT License](LICENSE)로 공개됩니다. 포함된 Noto Sans KR 글꼴은 [SIL Open Font License 1.1](dashboard/assets/fonts/OFL-NotoSansKR.txt)을 따르며, 외부 패키지는 각 라이선스를 따릅니다.
