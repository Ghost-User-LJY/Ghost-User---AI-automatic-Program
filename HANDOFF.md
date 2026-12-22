# Ghost User 작업 인수인계

- 작성일: 2026-12-21
- 최종 갱신: 2026-12-22 10:04 KST
- 목적: 현재 작업 상태, 구현된 기능, 검증 결과, 미완료 작업을 다음 작업자(GPT)에게 전달
- 프로젝트 경로: `/Users/ijaeyong/Documents/ChatGPT/자동화`
- GitHub 저장소: `Ghost-User-LJY/Ghost-User---AI-automatic-Program`
- GitHub Pages: `https://ghost-user-ljy.github.io/Ghost-User---AI-automatic-Program/`

## 1. 현재 상태 요약 (2026-12-22 10:03 KST 기준)

- 현재 브랜치: `main`
- 현재 HEAD: `d865d48` (`main...origin/main` 동기화됨)
- 작업 트리: **깨끗하지 않음 (미커밋 변경 있음)**
  - 수정 21개, 미추적 5개
  - 미추적 파일: `HANDOFF.md`, `.github/workflows/unit-tests.yml`, `dashboard/lib/dashboard/dashboard_privacy.dart`, `packaging/macos/privacy_ocr.swift`, `tests/test_privacy_regression.py`
  - 수정 파일: `DESIGN.md`, `README.md`, `docs/MACOS_INSTALL.md`, `docs/RELEASE.md`, `dashboard/lib/dashboard/dashboard.dart`, `dashboard_actions.dart`, `dashboard_core.dart`, `dashboard_overview.dart`, `dashboard_shell.dart`, `dashboard_workspace.dart`, `dashboard/test/widget_test.dart`, `ghost_user/account_form.py`, `engine.py`, `privacy.py`, `product.py`, `replay.py`, `reports.py`, `server.py`, `packaging/macos/build.sh`, `tests/test_engine.py`, `tests/test_product.py`
  - `git diff --stat`: 21개 파일, 963줄 추가, 150줄 삭제 (2026-12-22 10:02 기준)
- 미커밋 변경은 2026-12-21 오후~2026-12-22 10:02 사이에 작성됨. 작업 도중에도 `engine.py`, `replay.py`, `reports.py`, `server.py`, 테스트와 새 워크플로가 계속 갱신되었으므로, 갱신 직전에 `git status`와 `dist` 체크섬을 다시 확인해야 함
- 로컬 DMG(`dist/macos/release-arm64/`, 2026-12-22 09:55 빌드)는 10:01~10:02의 최신 소스 변경(ANR·로딩 성능 검사, 단위 테스트 워크플로 등)을 포함하지 않음. 릴리스 전에 다시 빌드해야 함
- `v1.0.0` GitHub Release와 태그는 **아직 발행되지 않음** (`git tag` 없음, `gh release list` 비어 있음)
- GitHub Pages는 `d865d48` 기준으로 배포 성공(run `50728251271`, HTTP 200). 미커밋 변경은 아직 Pages와 GitHub에 반영되지 않음
- 이전에 설계안으로만 정리했던 두 기능은 **코드·대시보드·테스트에 구현됐지만 미커밋 상태**
  - Gemini 전송 전 화면 미리보기·고정 가리기: 1단계 구현 완료. **매 화면 전송 전 승인(2단계)은 미구현**
  - 기준 빌드 대비 회귀 비교 자동 요약: 대부분 구현 완료
- 실행 안정성 보강(미커밋): ANR 감지, 로딩 지속·화면 응답 지연 의심 finding, 성능 확인 이벤트, GitHub Actions 단위 테스트 워크플로 추가
- `docs/MACOS_INSTALL.md` 18번째 줄의 OCR 문장을 실제 OCR·fail-closed 동작에 맞게 수정함 (5.3절 참고)

## 2. 완료된 작업

### 2.1 이전 세션에서 구현된 기능

- 규칙 기반 탐색 기본값 정리
- 기기별 패키지 설치 확인 및 실행 전 재확인
- PickWise 하드코딩 제거 및 시나리오 메타데이터화
- HTML 보고서 외부 브라우저 열기
  - `packaging/macos/launcher.swift`에서 `/api/report/html` 요청을 처리
  - Chrome이 보고서를 `~/Downloads/ghost-user-report.html`로 다운로드하고 WebView는 대시보드 유지
- MIT LICENSE 추가 및 Noto 폰트 OFL 안내 추가
- README, `site/`, `docs/` 문서 정리
- GitHub Pages Actions 워크플로 추가

### 2.2 v1.0.0 릴리스 준비

- `docs/releases/v1.0.0.md` 릴리스 노트 작성 (현재 프라이버시·회귀 기능 설명은 없음)
- `docs/RELEASE.md` 릴리스 절차 정리
- 릴리스 파일 이름 규칙:
  - `Ghost-User-1.0.0-macos-arm64.dmg`
  - `Ghost-User-1.0.0-macos-arm64.dmg.sha256`
  - 결과 폴더: `dist/macos/release-arm64/`
- `packaging/macos/build.sh` 동작:
  - `Info.plist` 버전과 `uname -m`으로 파일명 생성
  - Flutter 웹 대시보드 빌드
  - `packaging/macos/privacy_ocr.swift`를 Swift로 컴파일해 `privacy-ocr` 헬퍼 생성 후 PyInstaller 번들(`_internal/privacy-ocr`)에 포함
  - 임시 작업 폴더에서 빌드·체크섬 검증 후 `dist/macos/release-<arch>/`로 이동
  - 이전 `dist/macos/release-*` 폴더는 삭제하지 않고 `~/.Trash/Ghost User 이전 빌드.XXXXXX`로 이동. 이동 실패 시 복원 후 종료
  - 종료 시 `trap`으로 임시 작업 폴더 삭제

### 2.3 GitHub Pages

- Pages Source: GitHub Actions
- 워크플로 run `50728251271`: success, headSha `d865d48...`
- 공개 URL HTTP 200 확인 (2026-12-22 09:59 KST 재확인)

### 2.4 macOS DMG 빌드 및 검증 (현재 로컬 결과물)

로컬 결과물 (`dist/macos/release-arm64/`, 2026-12-22 09:55 빌드):

- `Ghost-User-1.0.0-macos-arm64.dmg`
  - 크기: 38,428,273바이트
- `Ghost-User-1.0.0-macos-arm64.dmg.sha256`
- `Ghost User.app`

검증 결과 (2026-12-22 09:59 KST 확인):

- SHA-256: `805f5bb7e4ba3e3523044cb30226cc31bf0c0545d02a581a6596793734502d2d`
- `.sha256` 파일 값과 `shasum -a 256` 계산 값 일치
- `hdiutil verify` VALID
- `Info.plist`: 버전 `1.0.0`, 빌드 번호 `1` (`dashboard/pubspec.yaml`: `1.0.0+1`)
- ad hoc 서명 (`Signature=adhoc`, `TeamIdentifier=not set`)
- 실행 파일(`GhostUserLauncher`), 내장 서버(`ghost-user-server`), `_internal/privacy-ocr` 모두 arm64
- 앱 번들 `Contents/Resources/LICENSE`가 저장소 `LICENSE`와 일치
- 앱 번들에 `_internal/privacy-ocr` 포함 확인

주의:

- 이전 빌드(2026-12-21)에서 수행한 앱 실행·대시보드 연결·`/api/health`·`/api/state`·`/api/devices`·AXWebArea URL·HTML 보고서 외부 열기 검증은 **2026-12-22 09:55 빌드에 대한 재검증 기록이 아님**
- 최신 빌드는 패키징 무결성 검사만 다시 확인함. 릴리스 전에 앱 실행과 주요 기능을 다시 확인해야 함
- `hdiutil`은 deprecated 경고를 낼 수 있지만 결과는 VALID
- 이전 확인에서 8765 포트를 다른 Python 프로세스가 사용해 앱이 8767을 사용한 적이 있음. 현재 실행 중인 프로세스와 포트는 보장되지 않음
- 테스트용 임시 스크린샷은 삭제했고, `~/Downloads/ghost-user-report.html` 테스트 파일은 남아 있을 수 있음

### 2.5 2026-12-21~22 미커밋 구현 내용

#### 실행 안정성 보강 (2026-12-22 10:01~10:02 추가)

- `ghost_user/engine.py`
  - `Screen.loading` 추가: `parse_screen()`이 `ProgressBar` 클래스나 `로딩 중`, `loading`, `please wait` 등 상태 텍스트를 보고 로딩 상태 판별
  - `Android.crashes()`가 `logcat -b events -s am_anr:I`에서 대상 패키지의 `am_anr` 기록을 감지해 `ANR: ...` 항목으로 추가
  - `report_failures()` 추가: 새 crash와 ANR을 각각 `crash`(Android 앱 충돌), `anr`(Android 앱 응답 없음) finding으로 발행. crash에는 `crash_signature` 저장
  - `settle_loading()` 추가: 로딩 표시가 관찰된 경우에만 최대 15초 동안 1초 간격으로 다시 캡처(`scan_pixels=False`)하며 대기. 중지 요청 시 대기 중단
  - `loading_finding()` 추가: 로딩 관찰 후 5초 이상 걸리면 `performance` 카테고리 의심 finding 발행 (`로딩 지속 의심` 또는 `화면 응답 지연 의심`, `duration_ms`, `step`, `reproduction`)
  - `explore()`가 캡처 후 `settle_loading()`·`loading_finding()`을 호출하고 `performance_check` 이벤트를 기록
- `ghost_user/replay.py`
  - 재현 중에도 `report_failures()`, `settle_loading()`, `loading_finding()`을 사용하고 `performance_check` 이벤트를 기록
- `ghost_user/reports.py`
  - `resolved_verified`가 `crash`/`anr` finding은 재현에서 같은 카테고리 finding이 없을 때, `performance` finding은 같은 단계의 `performance_check`에서 `loading`이 아니고 `wait_ms < 5000`일 때 해결 확인으로 인정
- `.github/workflows/unit-tests.yml` 추가 (미추적)
  - push, pull_request, workflow_dispatch에서 실행
  - `python` job: Ubuntu, Python 3.13, `Pillow` 설치 후 `python -m unittest discover -s tests -q`
  - `flutter` job: Ubuntu, Flutter `3.47.1`, `dashboard`에서 `flutter pub get`, `dart analyze lib test`, `flutter test --no-pub`

#### 프라이버시: 미리보기·고정 가리기·로컬 OCR

- `ghost_user/privacy.py`
  - 기존 `PATTERNS`, `redact_text()`, `blank_png()`, `mask_image()` 유지
  - `PRIVATE_FIELD` 패턴 추가 (비밀번호·OTP·이메일·전화번호·주소·이름·계좌번호 등 필드명)
  - `text_regions(png, width, height)` 추가: macOS Vision OCR(`packaging/macos/privacy_ocr.swift` 또는 번들 `privacy-ocr`)로 이미지 속 텍스트와 픽셀 영역 추출. macOS가 아니거나 OCR 실행·해석 실패 시 `None` 반환
  - `normalized_regions(value)` 추가: 0~1000 정수 좌표, 최대 32개, 좌표 범위·순서 검증
  - `pixel_regions()`, `overlaps_region()` 추가
  - `mask_image()`: `None` 포함 시 전체 `blank_png()`, PIL 오류 시 전체 blank 유지
- `ghost_user/engine.py`
  - `Config.mask_regions` 추가. `Config`에 `privacy_mode` 필드는 없고, 저장된 레거시 `privacy_mode: "approval"` 값은 무시하고 자동 진행
  - `parse_screen(png, xml, package, mask_regions=(), *, scan_pixels=False)`
    - 고정 가리기 영역을 픽셀로 변환해 자동 마스킹 `regions`와 합침
    - 고정 영역과 겹치는 UI 노드는 지문 계산에서 제외하고 라벨·행동 후보에서도 제외 (`[가림]` 처리)
    - 다른 패키지 노드의 라벨이 있으면 가림
    - `scan_pixels=True`이면 OCR 수행. OCR 실패(`None`) 시 전체 화면 가림(fail-closed). OCR 텍스트가 `redact_text` 대상이거나 `PRIVATE_FIELD`에 맞으면 해당 영역 가림
    - 위험 조작(`DANGEROUS_ACTION`: 구매·결제·주문·송금·구독·탈퇴·삭제·로그아웃·로그인·회원가입·전송·제출 등)은 후보에서 제외 (`dangerous_action()`, `dangerous_node()`)
  - `Android.capture()`가 `parse_screen(png, xml, package, config.mask_regions, scan_pixels=True)`를 호출 (3회 재시도 유지)
- `ghost_user/server.py`
  - `POST /api/privacy/preview` 추가: `serial`, `package`, `profile`로 로컬 모드 대상을 실행·캡처한 뒤 마스킹된 미리보기 토큰 반환
  - `GET /api/privacy/preview/<token>.png` 추가: 180초 만료, 최대 16개 임시 보관, 원본 미리보기는 저장하지 않음
- 대시보드
  - 새 파일 `dashboard/lib/dashboard/dashboard_privacy.dart`: `PrivacyEditor` 위젯(드래그 또는 두 모서리 클릭으로 가리기 영역 추가, 되돌리기, 추가 가림 초기화)
  - `dashboard_core.dart`에 `_maskRegions` 상태 추가
  - `dashboard_overview.dart`: Gemini 모드에서 `화면 미리보기 · 가리기 N개` 버튼 표시. 프로젝트 저장·불러오기와 `/api/start` 요청에 `mask_regions` 포함
  - 프로젝트 메타데이터에 고정 가리기 영역 저장, 실행 시 `Config.mask_regions`로 전달, 재현(`replay`)은 원본/현재 실행 config의 `mask_regions` 상속
- 탐색·재현 동작: 고정·자동 마스킹된 `step-NNN.png`만 저장하고 Gemini에는 그 마스킹된 화면을 `inlineData`로 전송

#### 회귀 비교 자동화

- `ghost_user/reports.py`
  - `validate_report()` 추가: 보고서 JSON 구조 검증, `read_report()`와 ZIP 가져오기(`product.import_run`)에서 사용
  - `crash_signature(evidence)` 추가: 로그캣 타임스탬프·PID를 제거하고 예외 종류·핵심 메시지·주요 프레임으로 서명 계산. `finding_key()`가 crash finding의 `signature`로 구분
  - `build_identity(report)` 추가: `versionName`, `versionCode`, `lastUpdateTime`, `build_label`
  - `condition_differences(base, current, *, replay=False)` 추가: `package`, `scenario`, `profile`, `goal`, `mode`, `quality`, `persona`, `max_steps`, `mask_regions`, `privacy_mode`와 기기 정보(`device` 또는 `serial`) 비교. 레거시 `approval` 실행은 `privacy_approved` 이벤트의 추가 마스킹도 비교
  - `select_baseline(current, reports)` 추가: 완료 실행만, 자기 자신·replay·같은 `batch_id` 제외, 비교 조건이 같은 후보만, 최신순. 빌드 식별자가 다른 후보를 우선하고 없으면 같은 빌드 최신 후보
  - `finding_refs(report)` 추가: finding key별 대표 항목(확정 상태 우선)과 `run_id`, `finding_index`
  - `compare_reports(base, current, replays=())` 확장: 기존 `new`, `repeated`, `not_observed`, `comparable`, `duration_reduction_percent` 유지. `base`, `current` 요약, `warnings`, `resolved_verified`, `checkpoint_changes`(`lost`, `gained`), `counts`, `triage_changes` 추가
  - `resolved_verified`: 기준 결함을 현재 빌드·같은 조건에서 해당 finding만 대상으로 완전 재현(`replay_result`의 `status == "not_observed"`, `actions_replayed == requested`)했을 때만 인정. `crash`/`anr`는 재현에서 같은 카테고리 finding이 없을 때, `performance`는 같은 단계의 `performance_check`가 `loading`이 아니고 `wait_ms < 5000`일 때 인정
  - `summary()`에 `regression` 요약(`base_id`, `counts`, `comparable`, `warnings`) 포함
- `ghost_user/server.py`
  - 완료된 일반 실행(재현 제외) 종료 시 `select_baseline()`으로 자동 기준을 선택하고 `report["regression"]`에 비교 결과 저장. 기준 없음·비교 실패 시 경고 요약 저장
  - `POST /api/regression/baseline` (`run_id`, `base_id`) 추가: 완료된 서로 다른 실행으로 기준을 바꾸고 `report["regression"]` 갱신
  - `GET /api/compare`는 `compare_reports(base, current, 전체 보고서)` 사용
  - `POST /api/replay`에 `regression_current_id` 지원: 현재 빌드의 해결 후보 finding인지 검증 후 재현 실행을 시작. 완료 시 기준 실행의 현재 비교를 다시 계산
  - `start_many`의 실행 보고서에 `regression_current_id` 기록
- 대시보드
  - `dashboard_shell.dart`: 결과 상단 `_regressionSummary()` 배너 (기준 빌드 → 현재 빌드, 신규·지속·미관찰·해결 확인·누락 체크 개수, 경고, `상세 비교`, `기준 변경`, 재현 실행에서 `비교 대상 테스트로 돌아가기`)
  - `dashboard_actions.dart`: `chooseComparison()` 확장(항목 선택으로 화면 보기·`재현 확인`), `changeBaseline()` 추가, 회귀 재현 시 `regression_current_id` 전송
  - `dashboard_overview.dart`: 실행 기록 행에 `회귀 · 신규 N · 지속 N · 미관찰 N` 한 줄 요약 표시
  - `dashboard_workspace.dart`: finding 카드에 `신규`/`지속` 배지 표시, 이벤트 제목에 `privacy_pending`, `privacy_approved`, `performance`, `replay_result`, `notice`, `error` 라벨 추가
  - 제안했던 새 파일 `dashboard_regression.dart`는 만들지 않고 기존 파일에 구현됨

### 2.6 현재 검증 결과 (2026-12-22 10:02 KST)

- Python 테스트: `python3 -m unittest discover -s tests`
  - 결과: **44개 실행, OK (skipped=1)**, 약 4.3초
  - 파일별 테스트 수: `test_engine.py` 14, `test_privacy_regression.py` 9, `test_product.py` 7, `test_server.py` 3, `test_workflows.py` 11
  - `.build/venv/bin/python`과 시스템 `python3`에는 `pytest`가 없어 `python3 -m unittest`로 실행
- Dart 정적 분석: `cd dashboard && dart analyze lib test`
  - 결과: **통과 (`No issues found!`)**
- Flutter 정적 분석: `cd dashboard && flutter analyze`
  - 결과: **실패 (exit 255)**. 분석 서버 환경 오류 `FormatException: Unexpected end of input (at character 382)`가 계속 발생
- Flutter 테스트: `cd dashboard && flutter test`
  - 결과: **22개 통과** (`api_errors_test.dart` 6, `metrics_test.dart` 11, `widget_test.dart` 5)
  - 새 `privacy editor handles drag and two-corner selection` 위젯 테스트 포함

## 3. 아직 남은 릴리스 작업

1. 미커밋 변경 검토 후 사용자가 직접 커밋·푸시
2. 최신 소스로 DMG 재빌드 (`GHOST_USER_BUILD_PYTHON="$PWD/.build/venv/bin/python" bash packaging/macos/build.sh`). 현재 `dist/`는 2026-12-22 09:55 빌드라 이후 소스 변경을 포함하지 않음. 체크섬·크기도 재빌드 후 다시 기록해야 함
3. 최신 빌드로 앱 실행 검증
   - 앱 실행, 대시보드 연결, 내장 서버 `/api/health` (`service: ghost-user`, `adb_available`), `/api/state`, `/api/devices`
   - Gemini 설정의 `화면 미리보기 · 가리기`에서 마스킹된 미리보기 표시·영역 저장
   - `privacy-ocr`가 포함된 번들에서 OCR 실패 시 전체 가림(fail-closed) 동작
   - 회귀 배너·기준 변경·재현 확인·HTML 보고서 외부 열기
   - ANR·로딩 성능 finding과 `performance_check` 이벤트 기록
4. `docs/releases/v1.0.0.md`에 새 프라이버시·회귀·안정성 기능을 반영할지 결정하고, 필요하면 릴리스 노트 갱신
5. 사용자가 직접 `v1.0.0` GitHub Release와 태그 생성
   - 대상: 재빌드한 `dist/macos/release-arm64/Ghost-User-1.0.0-macos-arm64.dmg`와 체크섬 파일
   - 릴리스 노트: `docs/releases/v1.0.0.md`
6. 릴리스 발행 후 실제 다운로드·체크섬·Gatekeeper 설치 확인
7. Developer ID 서명·공증은 Apple Developer Program 자격/인증서가 필요해 보류 중
   - 현재는 ad hoc 서명 상태
8. 릴리스 후 `gh api .../releases/latest`로 공개 상태 확인

## 4. 프라이버시 기능 상세와 미구현 항목

### 4.1 구현된 범위 (1단계)

- 자동 마스킹(UI 트리 + macOS Vision OCR)과 사용자가 미리보기에서 고정한 가리기 영역을 항상 먼저 합쳐 모든 캡처에 적용
- 원본 스크린샷은 저장하지 않고, 미리보기 토큰도 180초 임시 메모리 보관만 함
- 미리보기·Gemini 전송 이미지·저장 증거(`step-NNN.png`)·ZIP·HTML 보고서가 같은 마스킹 결과를 사용
- 고정 가리기 영역은 0~1000 정규화 좌표(최대 32개)로 `Config.mask_regions`, 프로젝트, 보고서 config에 저장되고 재현에 상속
- OCR을 사용할 수 없거나 실패하면 전체 화면을 가리는 기존 fail-closed 방식 유지
- 위험 조작(구매·결제·계정 변경·삭제 등)은 자동 실행 후보에서 제외

### 4.2 미구현: 매 화면 전송 전 승인 (2단계)

- 다음은 **아직 구현되지 않음**
  - 캡처·자동 마스킹 후 `choose_gemini()` 직전에 실행을 일시 정지하고 대시보드에서 추가 영역을 확인·지정한 뒤 `전송`을 눌러야 Gemini를 호출하는 모드
  - `privacy_pending` 이벤트 발행, `POST /api/privacy/confirm` API, 실행 중 일시정지·승인·가림 영역 API
  - `explore()`, `replay()`, `account_form.py`의 마지막 검토 호출에 대한 공통 승인 규칙
- 현재 동작:
  - `Config`에 `privacy_mode`가 없고, 저장된 레거시 `privacy_mode: "approval"`도 자동 진행으로 무시됨 (`tests/test_privacy_regression.py::test_legacy_approval_configuration_runs_automatically`)
  - README와 `docs/MACOS_INSTALL.md`도 "별도 화면별 확인 없이 자동 진행"으로 안내
  - `dashboard_workspace.dart`의 이벤트 제목 매핑에 `privacy_pending` 라벨만 남아 있음 (과거 보고서 표시 호환용)
- 구현 또는 폐기 여부를 먼저 결정해야 함. 구현한다면 서버 pause/confirm API, 대시보드 미리보기 다이얼로그 재사용, replay·계정 폼 감사 경로, 테스트를 함께 수정해야 함

## 5. 회귀 비교 기능 상세

### 5.1 현재 동작

- 완료된 일반 실행이 끝나면 같은 조건의 이전 완료 실행을 자동 기준으로 선택하고 `report["regression"]`에 결과를 저장
- 기준 후보가 없거나 비교 조건이 다르면 경고를 저장
- 대시보드는 저장된 `report["regression"]`으로 결과 상단 배너와 실행 기록 요약을 표시하고, 상세 다이얼로그에서는 `/api/compare`를 호출해 최신 판정을 반영
- 해결 후보는 `재현 확인` 버튼으로 기존 `/api/replay`에 `regression_current_id`를 붙여 실행하고, 완전 재현에서 관찰되지 않았을 때만 해결 확인으로 표시
- 기존 `compare_reports()` 필드와 `/api/compare`, CLI `--baseline` 호환성 유지

### 5.2 남은 한계

- 자동 기준 선택은 `condition_differences`가 비어 있는 후보만 사용하므로, 빌드 라벨만 바꾼 실행은 비교 가능하지만 `mode`·`quality`·`profile`·기기 등이 다르면 자동 비교되지 않음
- 실행 기록의 회귀 표시는 배지가 아니라 한 줄 텍스트 요약
- 해결 확인은 해당 finding을 대상으로 한 완전 재현이 성공해야만 인정되며, 재현에 실패하거나 중단되면 해결 후보로 남음

### 5.3 `docs/MACOS_INSTALL.md` OCR 안내 (수정 완료)

- 2026-12-22 10:04 KST에 18번째 줄을 다음 동작에 맞게 수정함
  - UI 트리에서 발견한 비밀번호·일반 입력 필드와 인식 가능한 이메일, 전화번호, 카드 번호, 일부 키 패턴을 가림
  - 비공개 입력에 초점이 있으면 전체 캡처를 가림
  - macOS에서는 모든 캡처에서 로컬 OCR(`privacy-ocr`)로 화면 이미지 속 텍스트를 인식해 민감 패턴·비공개 필드명과 일치하는 영역을 가림
  - OCR을 실행할 수 없거나 실패하면 전체 화면을 가림(fail-closed)
  - OCR이 인식하지 못한 텍스트, 이미지 안의 비텍스트 정보, 민감 패턴에 해당하지 않는 값은 자동 감지되지 않을 수 있음
- README 13번째 줄의 설명과 일치함

## 6. 이전에 제안한 기타 다음 기능

우선순위 제안:

- 0순위: Developer ID 서명·공증
- 1순위: 첫 실행 환경 진단 마법사 (**미구현**)
  - `GET /api/doctor` 없음
  - `dashboard_setup_wizard.dart` 없음
  - 기존 ADB/Emulator/AVD/패키지/APK 점검 API 재사용 제안
- 2순위: Gemini 전송 전 미리보기·마스킹 (1단계 구현, 화면별 승인 2단계 미구현)
- 3순위: 회귀 비교 자동화 (구현 완료, 미커밋)
- 4순위: 실행 안정성·자동 복구 (ANR 감지·로딩 성능 의심 finding은 구현됨, 자동 복구는 미구현)
- 후순위: CLI/CI, 보존 정책, 플랫폼 확장 (미구현)

## 7. 주요 파일 지도

- `ghost_user/privacy.py`: 민감 텍스트 정규식(`PATTERNS`, `PRIVATE_FIELD`), `redact_text()`, Vision OCR `text_regions()`, `normalized_regions()`, `pixel_regions()`, `overlaps_region()`, `blank_png()`, `mask_image()`
- `ghost_user/engine.py`: `Config`(`mask_regions` 포함), `parse_screen()`(로딩 판별 포함), `Android.capture()`(OCR·고정 가림), 위험 조작 판별, `report_failures()`(crash·ANR), `settle_loading()`, `loading_finding()`, `explore()`, `choose_gemini()`, `compact_image()`
- `ghost_user/replay.py`: 재현 시 캡처·Gemini 전송·crash·ANR·로딩 성능 확인·replay 결과
- `ghost_user/server.py`: HTTP API(`/api/start`, `/api/batch`, `/api/replay`, `/api/stop`, `/api/state`, `/api/compare`, `/api/privacy/preview`, `/api/privacy/preview/<token>.png`, `/api/regression/baseline` 등), 실행 스레드, 자동 기준 선택·회귀 저장, 미리보기 임시 보관
- `ghost_user/reports.py`: `validate_report()`, `finding_key()`, `crash_signature()`, `build_identity()`, `condition_differences()`, `select_baseline()`, `finding_refs()`, `compare_reports()`, `summary()`, `issue_draft()`, `html_report()`
- `ghost_user/cli.py`: CLI와 baseline 비교 출력
- `ghost_user/product.py`: ADB/Emulator/AVD/패키지/APK 점검, ZIP 가져오기 검증(`validate_report`)
- `ghost_user/account_form.py`: 계정 폼 점검, Gemini 감사 시 `scan_pixels=True`
- `dashboard/lib/dashboard/dashboard.dart`: part 목록과 `_DashboardState` mixin 조합(`dashboard_privacy.dart` 포함)
- `dashboard/lib/dashboard/dashboard_privacy.dart`: `PrivacyEditor` 미리보기·가리기 다이얼로그(새 파일)
- `dashboard/lib/dashboard/dashboard_dialogs.dart`: Gemini/기기 설정 다이얼로그, `_confirmGemini()`
- `dashboard/lib/dashboard/dashboard_actions.dart`: 기기 갱신, polling, 시작, 확장 비교 다이얼로그(`chooseComparison`), `changeBaseline()`, 회귀 재현
- `dashboard/lib/dashboard/dashboard_core.dart`: 대시보드 상태(`_maskRegions` 등), 요청 헬퍼, 초기화
- `dashboard/lib/dashboard/dashboard_workspace.dart`: 저장 화면·리뷰·결함 표시, 회귀 배지, 이벤트 라벨
- `dashboard/lib/dashboard/dashboard_shell.dart`: 화면 틀, 회귀 비교 요약 배너(`_regressionSummary()`)
- `dashboard/lib/dashboard/dashboard_overview.dart`: 설정 화면, 실행 기록 요약, AVD 시작, 미리보기 버튼, 프로젝트 `mask_regions` 저장·불러오기
- `packaging/macos/launcher.swift`: 앱 연결, HTML 보고서 외부 열기
- `packaging/macos/privacy_ocr.swift`: macOS Vision 텍스트 인식 JSON 출력 헬퍼(새 파일)
- `packaging/macos/build.sh`: 웹·OCR 헬퍼·서버·실행기 빌드, DMG 생성, 이전 릴리스 휴지통 이동
- `docs/RELEASE.md`, `docs/MACOS_INSTALL.md`, `docs/releases/v1.0.0.md`, `README.md`, `DESIGN.md`: 릴리스·프라이버시·사용 안내
- `tests/test_workflows.py`: 요약·비교·이슈 초안 테스트
- `.github/workflows/unit-tests.yml`: Python unittest와 Flutter 분석·테스트 CI 워크플로 (새 파일, 미추적)
- `tests/test_engine.py`: 캡처·보고서·crash·ANR·로딩 성능·탐색 테스트
- `tests/test_product.py`: 제품 점검·ZIP 가져오기·민감 화면 테스트
- `tests/test_server.py`: 인증 키 등 서버 테스트
- `tests/test_privacy_regression.py`: 고정 가림·OCR 설정·회귀 기준 선택·해결 확인·crash signature 테스트 (새 파일)
- `dashboard/test/api_errors_test.dart`, `metrics_test.dart`, `widget_test.dart`: 대시보드 테스트 (`widget_test.dart`에 프라이버시 편집기 테스트 추가)

## 8. 작업 시 지켜야 할 사항

- 응답은 한국어로 작성. 코드·명령어·오류 메시지는 원문 유지
- 사용자가 명시적으로 구현을 요청하기 전에는 코드를 수정하지 않음
- 리뷰 요청은 분석과 수정안 제시로 한정
- 기존 기능과 미커밋 작업을 보존
- 기존 아키텍처, 상태 관리, 코드 스타일, `DESIGN.md` 토큰 준수
- Flutter는 공식 권장 방식, null safety, 타입 안정성, 비동기·위젯 생명주기, API 오류, 플랫폼 차이, 접근성 고려
- 새 패키지는 기존 패키지를 우선하고 필요한 경우에만 추가
- Git/GitHub는 읽기 전용 조회만 가능
  - 커밋·푸시·PR·릴리스 생성·상태 변경은 사용자가 직접 수행
  - 브랜치 생성/전환/삭제/병합은 승인 필요
  - `git reset --hard`, `git clean`, force push 금지
- 검증 명령:
  - Python: `python3 -m unittest discover -s tests` (`pytest`는 설치되어 있지 않음)
  - Dart: `cd dashboard && dart analyze lib test`
  - Flutter 테스트: `cd dashboard && flutter test`
  - `flutter analyze`는 현재 분석 서버 `FormatException` 환경 오류로 실패하므로, 원인을 해결하기 전에는 `dart analyze lib test` 결과를 기준으로 함
- 소스 루트는 `/Users/ijaeyong/Documents/ChatGPT/자동화`
  - Freebuff 워크스페이스가 아니므로 터미널·파일 도구는 이 절대 경로 사용

## 9. 다음 작업자에게 권장하는 순서

1. 먼저 현재 `git status`와 `git log`를 확인해 사용자 또는 다른 작업자가 추가 변경을 했는지 확인
2. 미커밋 변경을 검토하고 사용자가 커밋·푸시하도록 안내
3. v1.0.0 GitHub Release 발행 여부 확인
   - 미발행이면 최신 DMG 실행 검증 후 사용자에게 발행·다운로드 검증을 안내
4. 화면별 전송 승인 모드를 구현할지 폐기할지 사용자와 결정
   - 구현 시: 서버 pause/confirm API → `explore()`/`replay()`/`account_form.py` 공통 승인 지점 → 대시보드 미리보기 재사용 → 테스트 순서
5. 구현 요청이 있으면 나머지 미구현 항목(환경 진단 마법사 등) 우선순위를 확인
6. 각 구현 후 `python3 -m unittest discover -s tests`, `cd dashboard && dart analyze lib test`, `cd dashboard && flutter test`를 실행하고 결과를 기록
7. 설계만 요청받은 경우에는 계속 코드 수정 없이 제안과 영향 범위만 정리
