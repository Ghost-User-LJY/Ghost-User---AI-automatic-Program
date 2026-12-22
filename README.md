# Ghost User

Android 앱을 자동으로 탐색해 화면과 행동을 기록하고, 충돌과 UI 이상 후보를 찾아주는 디지털 유령 사용자입니다.

## 대시보드

![Ghost User 대시보드 예시 화면](site/assets/dashboard-preview.png)

대시보드에서 테스트 상태, 실행 화면, 탐색 기록을 한 곳에서 확인합니다. 위 이미지는 합성 데이터로 만든 예시 화면입니다.

## 주요 기능

- Gemini 전송 전에 자동 마스킹된 화면을 미리 보고 고정 영역을 추가할 수 있습니다. 모든 캡처에 UI 정보·macOS 로컬 OCR 기반 자동 마스킹과 고정 마스킹을 적용한 뒤 탐색합니다. 문자 인식에 실패하면 화면 이미지를 가립니다. 구매·결제·계정 변경 등 식별 가능한 위험 조작을 제외합니다.
- 완료된 테스트는 동일 조건의 이전 완료 실행을 자동으로 기준으로 선택해 신규·지속·미관찰 결함과 체크포인트 변화를 표시합니다. 해결 후보는 재현 확인 결과와 별도로 관리합니다.

- Android 에뮬레이터에서 터치, 스크롤, 뒤로 가기 등을 자동 실행
- 스크린샷, UI 트리, 행동 기록과 충돌 보고서 저장
- Flutter 웹 대시보드에서 탐색 실행·중지 및 결과 확인
- API 키 없이 동작하는 규칙 기반 탐색과 Gemini AI 탐색 (선택)
- 여러 에뮬레이터 병렬 실행, 시나리오·프로젝트 설정, HTML 보고서

## 사용 흐름

1. **기기와 앱 준비** — Android 에뮬레이터를 실행하고 테스트할 앱을 설치합니다. macOS 앱은 첫 실행 시 기존 Ghost User 서버를 찾아 연결하거나 내장 서버를 시작합니다.
2. **테스트 설정** — 대시보드에서 에뮬레이터와 앱 패키지(또는 APK 파일)를 선택하고, 탐색 모드와 시나리오·행동 횟수를 정합니다. 규칙 기반 탐색은 API 키 없이 동작하고, Gemini 탐색은 API 키가 필요합니다.
3. **테스트 실행** — `테스트 실행`을 누르면 엔진이 화면을 수집하고 터치, 스크롤, 뒤로 가기 등의 행동을 수행합니다. 대시보드에서 클릭 위치와 탐색 기록을 실시간으로 확인할 수 있습니다.
4. **결과 확인** — 실행 화면과 행동 기록을 살펴보고, AI가 표시한 의심 결함은 직접 재현해 판단합니다. 새 `FATAL EXCEPTION`은 확인된 충돌로 저장됩니다.
5. **결과 저장** — 완료된 테스트 결과를 ZIP으로 내려받아 보고서와 화면 증거를 보관합니다.

## 구성

- `ghost_user/` — Python 서버와 탐색 엔진
- `dashboard/` — Flutter 웹 대시보드와 Android 데모 앱
- `packaging/` — macOS 앱 패키징
- `site/` — GitHub Pages 랜딩 페이지
- `docs/` — 설치·릴리스 문서
- `tests/` — 테스트

## 요구 사항

- Python 3.10 이상
- Flutter SDK
- Android SDK Platform-Tools, Android 에뮬레이터
- Gemini API 키 (AI 탐색 모드 사용 시)

## 빠른 시작

### 1. 데모 앱과 대시보드 빌드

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

규칙 기반 탐색은 외부 API 없이 동작합니다. Gemini 모드는 화면 이미지와 UI 정보를 Google Gemini API로 전송합니다.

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
- [릴리스 절차](docs/RELEASE.md)
- [디자인 시스템](DESIGN.md)

## 라이선스

이 프로젝트는 [MIT License](LICENSE)로 공개합니다. 자유롭게 사용, 수정, 배포할 수 있으며, 저작권 표시와 라이선스 문구를 함께 포함해야 합니다.

- 포함된 Noto Sans KR 글꼴은 [SIL Open Font License 1.1](dashboard/assets/fonts/OFL-NotoSansKR.txt)을 따릅니다.
- 그 밖의 외부 패키지는 각 패키지의 라이선스를 따릅니다.
