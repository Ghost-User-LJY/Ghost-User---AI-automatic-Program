# Ghost User

Android 앱을 자동으로 탐색하는 디지털 유령 사용자 MVP.

제품화 방향과 출시 계획은 [제품화 문서](docs/PRODUCTIZATION.md), 화면 토큰과 컴포넌트 규칙은 [디자인 시스템](DESIGN.md), 설치 패키지 사용법은 [macOS 설치와 빌드](docs/MACOS_INSTALL.md)에서 확인할 수 있습니다.

## 구성

- Python 표준 라이브러리 서버 · 탐색, ADB 연결, Gemini 요청, 충돌 보고서 생성
- Flutter 웹 대시보드 · 에뮬레이터 선택, 탐색 실행/중지, 화면 및 행동 기록 확인
- Android 데모 앱 · 테스트 전용 결제 경로에서 의도적으로 네이티브 예외 발생

## 실행

필요 환경은 Python 3.10 이상, Flutter SDK, Android SDK Platform-Tools, Android 에뮬레이터입니다. APK 자동 인식에는 Android SDK Build-Tools가 필요합니다. 소스 개발 환경에서는 `python3 -m pip install pillow`로 이미지 영역 마스킹을 사용할 수 있습니다. Pillow가 없는 환경에서는 민감 영역이 감지된 프레임 전체를 가립니다. macOS 설치본에는 Pillow가 포함되어 있습니다.

### 1. 데모 앱 설치

Android Studio Device Manager에서 에뮬레이터를 실행합니다.

```bash
cd dashboard
flutter pub get
flutter build apk --debug -t lib/demo.dart
~/Library/Android/sdk/platform-tools/adb install -r build/app/outputs/flutter-apk/app-debug.apk
flutter build web
cd ..
```

### 2. 엔진 및 대시보드 실행

```bash
python3 -m ghost_user.server
```

브라우저에서 터미널에 출력된 주소(기본 http://127.0.0.1:8765)에 접속합니다. macOS 앱은 8765~8775에서 기존 Ghost User 서버를 먼저 찾아 연결하고, 없으면 8765~8775의 빈 포트를 자동으로 선택합니다. 터미널에서 직접 실행한 서버는 `--port`로 지정한 주소를 사용합니다. 에뮬레이터를 선택하고 기본 패키지 `dev.ghostuser.ghost_user`로 기본 탐색을 시작합니다. 앱에 이미 설치된 다른 테스트 패키지를 입력할 수도 있습니다. 탐색은 Android 에뮬레이터로 범위를 제한합니다.

### 3. Gemini 모드 (선택)

서버 실행 후 터미널에 출력된 주소 뒤에 `/gemini`를 붙여 엽니다. 예: [Gemini API 설정](http://127.0.0.1:8765/gemini). 다른 포트에서 실행했다면 해당 포트 번호를 사용합니다. macOS Keychain에 API 키와 모델 정보를 저장하므로 서버 재시작 후에도 복원됩니다. 설정 화면에서 키를 삭제할 수 있습니다. 명시적인 환경 변수는 해당 실행에서 우선합니다. 터미널에서는 아래처럼 환경 변수를 전달할 수도 있습니다.

```bash
read -rs "GEMINI_API_KEY?Gemini API key: "
export GEMINI_API_KEY
export GEMINI_MODEL=gemini-3.5-flash-lite
python3 -m ghost_user.server
```

위 명령은 zsh 기준입니다. 환경에 따라 사용 가능한 모델을 GEMINI_MODEL에 지정하세요. Gemini 모드는 대상 화면 이미지, UI 행동 후보 및 최근 행동 기록을 Google Gemini API로 전송합니다. 테스트 앱과 합성 데이터에서만 사용하세요. 기본 탐색 모드는 API 키나 외부 AI 호출 없이 UI Automator의 접근성 정보를 이용합니다.

## 탐색 방식

1. 테스트 앱을 실행하고 포그라운드 패키지를 확인합니다.
2. 스크린샷과 UI 트리를 수집하고 화면 서명을 생성합니다. AI 모드는 직전 행동 전후 이미지와 기대 결과를 비교합니다.
3. 아직 시도하지 않은 요소의 행동을 선택합니다. Gemini 모드는 화면과 실행 후보를 모델에 전달합니다.
4. ADB로 터치, 연속 터치, 스크롤, 뒤로 가기를 실행합니다.
5. AI는 UI 겹침·잘림 및 기능 불일치의 구체적 증거를 의심 결함으로 기록합니다. crash Logcat의 새로운 FATAL EXCEPTION은 확인된 충돌로 저장합니다. 마지막 행동 후에도 화면을 검토합니다.

시나리오는 일반 탐색, 검색·필터, 상세·스크롤, 비교·선택 제한을 지원합니다. 검색은 접근성 정보에서 검색 입력란을 식별한 경우에만 고정 테스트 검색어를 입력합니다. AI 의심 결함은 사람이 재현해 확인해야 합니다.

탐색형은 새 요소를 먼저 선택하며, 성급한 사용자는 연속 클릭을 수행합니다. 초보 사용자 모드는 후보를 반대 순서로 선택합니다. UI 접근성 트리에 노출되지 않는 요소는 직접 선택할 수 없습니다.

## 결과

각 실행은 `runs/<run-id>/` 아래에 저장됩니다.

- `report.json` · 실행 상태, 설정, 순서대로 기록된 행동과 충돌 재현 단계
- `step-XXX.png` · 행동 직전 화면
- `crash.log` · 확인된 대상 앱 충돌의 Logcat 증거

대시보드는 현재 서버 실행 중 가장 최근 탐색을 표시하며, 이전 보고서는 파일로 열 수 있습니다.

## 검증

```bash
python3 -m unittest discover -s tests -v
cd dashboard
flutter analyze
flutter test
```

앱 충돌 탐지, AI 기반 UI 및 기능 이상 후보 탐지, 탐색 경로 기록과 스크린샷 수집을 지원합니다. 입력값 퍼징, 네트워크 장애 주입, 실제 기기/iOS 지원은 후속 개발 범위입니다.

Gemini REST 구조화 응답 참고: https://ai.google.dev/gemini-api/docs/structured-output

## 실행 워크스페이스

- 자동화 설정에서 여러 Android 에뮬레이터를 선택하면 최대 4대의 독립 실행을 병렬 시작할 수 있습니다. 동일 기기에는 한 번에 하나의 테스트만 실행합니다.
- 시나리오는 일반 탐색, 검색, 상세, 비교, 짧은/긴/숫자 검색어, 폼 검증, 접근성 및 오프라인입니다. 검색 입력은 승인된 고정 합성 문자열을 사용합니다. 실제 이메일·구매·계정 변경 같은 동작은 AI에게 허용하지 않습니다.
- 환경은 기본, 작은 화면(기존 물리 크기의 70%), 글자 크기 135%, Wi-Fi 및 모바일 데이터 일시 해제를 지원합니다. 실행 전 설정을 읽고 종료 시 복원하며 복원 실패는 보고서에 표시합니다.
- 빠른 분석 모드는 원본을 증거로 보존하면서 모델 전달 이미지를 최대 1600px로 줄이고, 안정화 대기를 단축합니다. 원본 해상도 모드도 있습니다.
- 검증 기록에서 이전·이후 화면, 행동 좌표, 기대/실제 결과와 체크포인트를 확인합니다. 모델 체크포인트와 실제 UI 텍스트 검증 결과를 구별하고, 의심 결함은 실제 결함으로 단정하지 않습니다.
- 완료된 실행 또는 개별 결함을 선택해 기록된 UI 레이블에 기반한 재실행을 할 수 있습니다. UI가 달라 대상 요소를 식별할 수 없으면 재현 불가로 종료합니다. 초기 앱 상태는 동일하게 준비해야 합니다.
- 실행 기록은 서버 재시작 후에도 조회할 수 있으며, 두 빌드의 소요 시간과 새 결함·재관찰 결함·이번에 관찰되지 않은 결함을 비교합니다. 관찰되지 않은 결함은 반드시 수정된 것으로 간주하지 않습니다.
- 결함을 선택하면 GitHub Issue Markdown 초안을 복사할 수 있습니다. 외부 서비스에는 자동으로 등록하지 않습니다.

### 사용자 정의 시나리오와 프로젝트

- 새 테스트에서 프로젝트 설정을 저장하고 불러올 수 있습니다. 사용자 지정 시나리오의 목표를 한 줄씩 입력하면 각 줄을 별도 체크포인트로 확인합니다. AI 목표 제안은 입력한 앱 설명을 Gemini에 보냅니다.
- 연결된 기기가 없으면 설치된 Android 가상 기기를 선택해 부팅할 수 있습니다. 부팅 후 기기 새로고침을 사용합니다.
- 전체 결함에서는 앱별 중복 후보와 관찰 횟수를 조회할 수 있습니다. 각 결함의 사람 판정과 심각도는 원래 AI 판정과 별도로 저장됩니다.
- 통계는 관찰한 화면 서명, UI 요소 관찰 수(중복 포함), AI 요청 토큰, 캡처 및 판단 시간, 종료 시점 PSS를 보여줍니다. 수동 테스트 시간을 입력하면 시간 절감률을 계산하고, 기록된 입력·출력 토큰과 사용자가 입력한 100만 토큰당 단가로 예상 API 비용을 계산합니다. 이 값은 전체 앱 커버리지를 보장하지 않으며 실제 청구 금액과 다를 수 있습니다.
- HTML 보고서를 저장하고 브라우저에서 인쇄해 PDF로 저장할 수 있습니다. 테스트 기록에서 Ghost User 결과 ZIP을 가져올 수 있습니다.

## CLI 및 GitHub Actions

로컬에서는 연결된 Android 에뮬레이터와 설치된 테스트 APK를 사용하는 CLI를 실행할 수 있습니다.

```bash
python3 -m ghost_user.cli --serial emulator-5554 --package kr.appsolute.pickwise \
  --scenario search --profile normal --max-steps 10 --build-label local-debug \
  --output runs --fail-on confirmed
```

`--baseline <실행 ID>`를 전달하면 같은 출력 디렉터리의 실행과 회귀 비교 JSON을 생성합니다. `--fail-on suspected`는 의심 결함에도 실패 처리하고, `none`은 결함 후보 때문에 실패시키지 않습니다. 실행 자체가 실패하거나 중단되면 항상 종료 코드 1을 반환합니다.

`--scenario custom --goal '테스트 목표' --project PickWise`로 사용자 지정 테스트를 실행합니다. `--suite detail accessibility`로 동일 기기에서 시나리오를 순서대로 실행할 수 있습니다.

`.github/workflows/ghost-user.yml`은 `self-hosted, android` 라벨을 가진 러너를 사용합니다. 러너에 Android SDK, 연결된 테스트 에뮬레이터 및 APK를 준비하고 GitHub 저장소 Secret에 `GEMINI_API_KEY`를 등록한 뒤 Actions에서 수동 실행하면 됩니다. 실행 보고서와 화면은 아티팩트로 보존됩니다. 이 워크플로는 GitHub에 등록하거나 실행하지 않은 로컬 구현입니다.

## PickWise 계정 폼 로컬 검증

실제 계정 입력은 공개 서비스나 사용자 계정 대신 **격리된 테스트용 PickWise 백엔드, Mailpit, Android 에뮬레이터**에서 검증합니다. 합성 계정의 비밀번호와 확인 코드는 보고서 또는 AI 입력으로 저장하지 않습니다. 빈 로그인 폼 검증 화면만 Gemini로 추가 검토합니다.

기존의 독립 테스트 Compose 프로젝트에서 Mailpit override인 `tests/fixtures/pickwise-auth-mailpit.compose.yaml`을 함께 사용하면 로컬 SMTP로만 이메일이 전달됩니다. 예를 들어 PickWise의 현재 테스트 이미지가 준비된 경우:

```bash
PICKWISE_BACKEND="/path/to/pickwise-app/backend"
docker compose -p pickwise-ghost-test --project-directory "$PICKWISE_BACKEND" \
  -f "$PICKWISE_BACKEND/compose.yaml" \
  -f "$PWD/tests/fixtures/pickwise-auth-mailpit.compose.yaml" \
  up -d --no-build api mailpit
```

테스트 전용 에뮬레이터에서 PickWise 최신 설치본을 실행하고, 게스트 상태의 **빈 로그인 화면**을 열어 다음을 실행합니다.

```bash
python3 -m ghost_user.account_form --serial emulator-5556 \
  --output runs/account-form-$(date +%Y%m%d-%H%M%S)
```

빈 폼, 잘못된 이메일·비밀번호, 미등록 계정, 비밀번호 확인 불일치, 로컬 가입 메일, 실제 가입, 로그아웃과 재로그인을 순서대로 검증합니다. 실제 계정 확인 코드는 로컬 Mailpit에서 읽고, 화면 증거에는 코드가 노출되지 않도록 처리합니다.
