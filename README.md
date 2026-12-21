# Ghost User

Android 앱을 자동으로 탐색해 화면과 행동을 기록하고, 충돌과 UI 이상 후보를 찾아주는 디지털 유령 사용자입니다.

## 주요 기능

- Android 에뮬레이터에서 터치, 스크롤, 뒤로 가기 등을 자동 실행
- 스크린샷, UI 트리, 행동 기록과 충돌 보고서 저장
- Flutter 웹 대시보드에서 탐색 실행·중지 및 결과 확인
- Gemini API를 사용한 AI 탐색 모드 (선택)
- 여러 에뮬레이터 병렬 실행, 시나리오·프로젝트 설정, HTML 보고서

## 구성

- `ghost_user/` — Python 서버와 탐색 엔진
- `dashboard/` — Flutter 웹 대시보드와 Android 데모 앱
- `packaging/` — macOS 앱 패키징
- `tests/` — 테스트

## 요구 사항

- Python 3.10 이상
- Flutter SDK
- Android SDK Platform-Tools, Android 에뮬레이터
- Gemini API 키 (AI 탐색 모드 사용 시)

## 빠른 시작

### 1. 데모 앱 설치

```bash
cd dashboard
flutter pub get
flutter build apk --debug -t lib/demo.dart
~/Library/Android/sdk/platform-tools/adb install -r build/app/outputs/flutter-apk/app-debug.apk
flutter build web
cd ..
```

### 2. 서버 실행

```bash
python3 -m ghost_user.server
```

브라우저에서 `http://127.0.0.1:8765`에 접속해 에뮬레이터를 선택하고 탐색을 시작합니다.

## Gemini 모드 (선택)

`http://127.0.0.1:8765/gemini`에서 API 키를 설정하거나 환경 변수를 사용합니다.

```bash
export GEMINI_API_KEY="your-api-key"
export GEMINI_MODEL="gemini-3.5-flash-lite"
python3 -m ghost_user.server
```

기본 탐색은 외부 API 없이 동작합니다. Gemini 모드는 화면 이미지와 UI 정보를 Google Gemini API로 전송합니다.

## 테스트

```bash
python3 -m unittest discover -s tests -v
cd dashboard
flutter analyze
flutter test
```

## 문서

- [제품화 및 기능 상세](docs/PRODUCTIZATION.md)
- [macOS 설치와 빌드](docs/MACOS_INSTALL.md)
- [디자인 시스템](DESIGN.md)
