import base64
import tempfile
import unittest
from pathlib import Path

from ghost_user.reports import html_report

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)
RUN_ID = "a" * 32
BASE_ID = "b" * 32


def rich_report():
    return {
        "id": RUN_ID,
        "status": "completed",
        "config": {
            "package": "com.example.notes",
            "scenario": "search",
            "mode": "gemini",
            "persona": "curious",
            "max_steps": 4,
            "profile": "normal",
            "quality": "fast",
            "build_label": "1.2.0-rc1",
            "goal": "",
            "serial": "emulator-5554",
            "platform": "android",
        },
        "checkpoints": {"input": "검색어 입력 반영", "results": "검색 결과·빈 상태 확인", "clear": "검색 초기화"},
        "started_at": "2026-12-22T05:00:00+00:00",
        "finished_at": "2026-12-22T05:00:48+00:00",
        "duration_ms": 48000,
        "build": {"versionName": "1.2.0", "versionCode": "120", "apkDigest": "abc123def456", "label": "1.2.0-rc1"},
        "device": {"model": "Pixel 7", "android": "15", "size": "1080x2400", "density": "420", "platform": "android"},
        "events": [
            {"type": "review", "number": 1, "after_step": 0, "screenshot": "step-001.png", "screen": "home",
             "outcome": "시작 화면이 표시됨", "completed_checks": [], "decision_ms": 1200, "capture_ms": 300},
            {"type": "step", "number": 1, "kind": "search", "screenshot": "step-001.png", "screen": "home",
             "width": 100, "height": 200, "target": {"id": 1, "label": "검색창", "x": 50, "y": 20, "kind": "search"},
             "text": "회의", "expected": "검색어가 표시된다", "reason": "검색 기능을 확인합니다."},
            {"type": "review", "number": 2, "after_step": 1, "screenshot": "step-002.png", "screen": "search",
             "outcome": "검색 결과가 표시됨", "completed_checks": ["input", "results"],
             "decision_ms": 900, "capture_ms": 200, "available_elements": 12,
             "available_targets": [{"id": 1, "label": "검색창", "kind": "search"}]},
            {"type": "finding", "status": "suspected", "category": "ui",
             "title": "버튼과 안내 문구가 겹침 <script>alert(1)</script>",
             "expected": "겹치지 않는다", "actual": "겹쳐 보인다", "confidence": "high",
             "bounds": [100, 200, 500, 600], "step": 1, "screenshot": "step-002.png",
             "before_screenshot": "step-001.png", "width": 1080, "height": 2400,
             "triage": {"verdict": "confirmed", "severity": "high"},
             "reproduction": [{"kind": "search", "target": {"label": "검색창"}, "text": "회의"}]},
            {"type": "finding", "status": "confirmed", "category": "crash", "title": "Android 앱 충돌",
             "expected": "", "actual": "", "message": "새로운 FATAL EXCEPTION이 확인되었습니다.",
             "step": 1, "log": "crash.log", "screenshot": "step-002.png", "reproduction": []},
            {"type": "notice", "message": "검색어 입력을 다시 시도합니다.", "step": 1},
            {"type": "performance", "pss_kb": 204800, "message": "테스트 종료 시점 앱 PSS 메모리"},
            {"type": "performance_check", "step": 1, "loading": False, "wait_ms": 1200},
            {"type": "replay_result", "status": "matched", "actions_replayed": 1, "requested": 1, "observed_again": ["ui:버튼"]},
            {"type": "environment", "phase": "applied", "profile": "offline", "message": "offline 테스트 환경 적용"},
        ],
        "regression": {
            "base_id": BASE_ID,
            "comparable": True,
            "warnings": ["같은 빌드의 반복 실행입니다."],
            "duration_reduction_percent": 25.0,
            "base": {"status": "completed", "duration_ms": 64000, "actions": 4, "visited_screens": 3,
                     "reviews": 5, "findings": 2, "confirmed": 0, "checks": ["input"]},
            "current": {"status": "completed", "duration_ms": 48000, "actions": 3, "visited_screens": 2,
                        "reviews": 4, "findings": 2, "confirmed": 1, "checks": ["input", "results"]},
            "counts": {"new": 0, "repeated": 1, "not_observed": 1, "resolved_verified": 0},
            "new": [],
            "repeated": [{"title": "버튼과 안내 문구가 겹침", "status": "suspected"}],
            "not_observed": [{"title": "이전 결함", "status": "suspected"}],
            "resolved_verified": [],
            "triage_changes": [{"key": "ui:x"}],
        },
    }


class HtmlReportTests(unittest.TestCase):
    def test_report_contains_findings_evidence_timeline_and_regression(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            (directory / "step-001.png").write_bytes(PNG)
            (directory / "step-002.png").write_bytes(PNG)
            (directory / "crash.log").write_text(
                "12-22 05:00:10.000  1234  1234 E AndroidRuntime: FATAL EXCEPTION: main\n"
                "12-22 05:00:10.000  1234  1234 E AndroidRuntime: java.lang.IllegalStateException: boom\n"
                "12-22 05:00:10.000  1234  1234 E AndroidRuntime: \tat com.example.notes.MainActivity.onCreate(MainActivity.kt:42)\n"
            )
            html = html_report(rich_report(), directory).decode("utf-8")

        self.assertIn("<!doctype html>", html)
        self.assertIn('<html lang="ko">', html)
        self.assertIn("<title>Ghost User 테스트 보고서 · com.example.notes</title>", html)
        self.assertIn('onclick="window.print()"', html)
        self.assertIn("인쇄 / PDF로 저장", html)
        self.assertIn("@media print", html)

        # Summary and metrics
        self.assertIn("테스트를 완료했습니다. 확인된 결함 1건과 검토가 필요한 결함 1건이 보고되었습니다.", html)
        self.assertIn("1 / 4", html)
        self.assertIn("2 / 3", html)
        self.assertIn("67% 확인", html)
        self.assertIn("방문 화면 2개", html)
        self.assertIn("평균 1.1초", html)
        self.assertIn("48.0초", html)
        self.assertIn("신뢰도 높음", html)
        self.assertIn("검토 결과 확인", html)
        self.assertIn("심각도 높음", html)

        # Findings: escaped title, embedded evidence, overlay, crash log, reproduction
        self.assertIn("F-01", html)
        self.assertIn("F-02", html)
        self.assertIn("검토할 결함", html)
        self.assertIn("확인된 결함", html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("data:image/", html)
        self.assertIn('class="focus" aria-hidden="true" style="left:10.00%;top:20.00%;width:40.00%;height:40.00%"', html)
        self.assertIn("이전 화면", html)
        self.assertIn('id="finding-1"', html)
        self.assertIn("로그 발췌 · crash.log", html)
        self.assertIn("FATAL EXCEPTION: main", html)
        self.assertIn("검색어 입력 · ‘검색창’ · 입력 “회의”", html)
        self.assertIn("발생 시점 · 단계 1 이후", html)

        # Checkpoints and timeline
        self.assertIn("검색어 입력 반영", html)
        self.assertIn("단계 1 판단 후", html)
        self.assertIn("확인되지 않음", html)
        self.assertIn("시작 화면 점검", html)
        self.assertIn("단계 01 · 검색어 입력", html)
        self.assertIn('href="#finding-1"', html)
        self.assertIn("체크포인트 확인 · 검색 결과·빈 상태 확인", html)
        self.assertIn("판단 1.2초", html)
        self.assertIn("선택 이유", html)

        # Notes, regression and environment
        self.assertIn("환경 적용 · 오프라인", html)
        self.assertIn("PSS 메모리 200.0 MB", html)
        self.assertIn("로딩 표시 해제 · 대기 1.2초", html)
        self.assertIn("같은 결함이 다시 관찰됨 · 기록된 행동 1/1회 재실행", html)
        self.assertIn("검색어 입력을 다시 시도합니다.", html)
        self.assertIn("기준 빌드 비교", html)
        self.assertIn("같은 조건 · 비교 가능", html)
        self.assertIn("25.0% 단축", html)
        self.assertIn("이전 결함", html)
        self.assertIn("같은 빌드의 반복 실행입니다.", html)
        self.assertIn("판정·심각도 변경 1건", html)
        self.assertIn("실행 구성", html)
        self.assertIn("Gemini AI", html)
        self.assertIn("Pixel 7", html)
        self.assertIn("abc123def456", html)
        self.assertIn(RUN_ID, html)

    def test_reports_without_evidence_or_baseline_still_render(self):
        report = {
            "status": "failed",
            "config": {"package": "com.example.app", "mode": "local"},
            "events": [
                {"type": "error", "message": "장치 연결이 <b>끊겼습니다</b>"},
                {"type": "finding", "status": "suspected", "category": "functional", "title": "결함",
                 "expected": "A", "actual": "B", "step": 0, "screenshot": "../report.json", "bounds": "bad"},
            ],
        }
        html = html_report(report).decode("utf-8")

        self.assertIn("테스트가 실패했습니다.", html)
        self.assertIn("장치 연결이 &lt;b&gt;끊겼습니다&lt;/b&gt;", html)
        self.assertNotIn("<b>끊겼습니다</b>", html)
        self.assertNotIn("data:image/", html)
        self.assertIn("발생 시점 · 시작 화면", html)
        self.assertIn("기록 없음", html)
        self.assertNotIn("기준 빌드 비교", html)
        self.assertIn("탐색 방식", html)
        self.assertIn("로컬 규칙", html)

    def test_no_findings_and_missing_baseline_are_stated_explicitly(self):
        report = {
            "status": "completed",
            "config": {"package": "com.example.app", "mode": "local", "max_steps": 2, "scenario": "general"},
            "events": [{"type": "step", "number": 1, "kind": "tap", "screen": "home",
                        "target": {"label": "열기", "x": 10, "y": 10}, "expected": "화면이 열린다"}],
            "regression": {"base_id": None, "warnings": ["같은 조건의 이전 완료 테스트가 없습니다."]},
        }
        html = html_report(report).decode("utf-8")

        self.assertIn("테스트를 완료했습니다. 보고된 결함은 없습니다.", html)
        self.assertIn("탐색하지 않은 화면은 확인되지 않았습니다.", html)
        self.assertIn("보고된 결함이 없습니다.", html)
        self.assertIn("비교할 이전 완료 테스트가 없어 기준 빌드 비교를 생략합니다.", html)
        self.assertIn("같은 조건의 이전 완료 테스트가 없습니다.", html)
        self.assertIn("단계 01 · 탭", html)


if __name__ == "__main__":
    unittest.main()
