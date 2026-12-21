import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

from ghost_user.engine import Android, Config, Observation, contradicts_search_check, describes_success, parse_screen, search_checks
from ghost_user.environments import environment
from ghost_user.replay import ReplayMismatch, recorded_actions, resolve_action
from ghost_user.reports import compare_reports, issue_draft, summary
from ghost_user.server import Session

PNG = b"\x89PNG\r\n\x1a\n" + bytes(8) + struct.pack(">II", 100, 200)
PACKAGE = "dev.ghostuser.ghost_user"


def screen(query, count, selected=False):
    xml = (f'<hierarchy><node package="{PACKAGE}" enabled="true" class="android.widget.EditText" '
           f'text="{query}" bounds="[0,0][90,30]"/>'
           f'<node package="{PACKAGE}" text="{count} results" bounds="[0,35][100,70]"/>'
           f'<node package="{PACKAGE}" enabled="true" clickable="true" selected="{str(selected).lower()}" '
           'text="Category A" bounds="[0,70][100,90]"/></hierarchy>')
    return parse_screen(PNG, xml.encode(), PACKAGE)


class WorkflowTests(unittest.TestCase):
    def test_search_checkpoints_are_based_on_real_ui_text(self):
        before = screen("검색어", 20)
        current = screen("ghostuser", 5)
        self.assertEqual(search_checks(current, before, [{"kind": "search", "text": "ghostuser"}]),
                         {"input", "results"})
        empty = screen("ghostuser-no-match", 0)
        self.assertEqual(search_checks(empty, current, [{"kind": "search", "text": "ghostuser-no-match"}]),
                         {"input", "results"})
        self.assertEqual(search_checks(screen("검색어", 20), empty, [{"kind": "search", "text": ""}]), {"clear"})
        self.assertEqual(search_checks(screen("검색어", 14, selected=True), before,
                                         [{"kind": "tap", "target": {"label": "Category A"}}]), {"filter"})

    def test_success_is_not_a_defect(self):
        self.assertTrue(describes_success(Observation("functional", "Search", "Results", "검색 결과가 정상적으로 표시됨", "high")))
        self.assertFalse(describes_success(Observation("functional", "Search", "Results", "검색 결과가 정상적으로 표시되지 않음", "high")))

    def test_confirmed_clear_does_not_generate_false_positive(self):
        observation = Observation("functional", "검색 초기화 실패", "빈 필드", "검색어가 남아 있음", "high")
        self.assertTrue(contradicts_search_check(observation, {"clear"}))
        self.assertFalse(contradicts_search_check(observation, set()))
        self.assertFalse(contradicts_search_check(Observation("ui", "검색 영역 잘림", "정상 레이아웃", "검색창 일부 잘림", "high"), {"clear"}))

    def test_replay_resolves_semantic_target(self):
        current = screen("ghostuser", 5)
        action = resolve_action(current, {"kind": "tap", "target": {"label": "Category A"}})
        self.assertEqual(current.elements[action.element].label, "Category A")
        with self.assertRaises(ReplayMismatch):
            resolve_action(current, {"kind": "tap", "target": {"label": "missing"}})

    def test_environment_restores_even_when_run_raises(self):
        android = Mock()
        android.call.side_effect = [b"1.0", b"", b""]
        events = []
        with patch("ghost_user.environments.time.sleep"), self.assertRaises(RuntimeError):
            with environment(android, "large_text", events.append):
                raise RuntimeError("test failure")
        self.assertEqual(android.call.call_args.args, ("shell", "settings", "put", "system", "font_scale", "1.0"))
        self.assertTrue(events[-1]["restored"])

    def test_capture_retries_invalid_tree(self):
        config = Config("emulator-5556", PACKAGE, "local", "curious", 2)
        android = Android(config)
        xml = (f'<?xml version="1.0" encoding="UTF-8"?><hierarchy>'
               f'<node package="{PACKAGE}" enabled="true" clickable="true" text="Open" bounds="[0,0][100,80]"/>'
               '</hierarchy>').encode()
        with patch.object(android, "call", side_effect=[b"ERROR: could not get idle state", xml, PNG]) as call, \
                patch("ghost_user.engine.time.sleep"):
            result = android.capture()
        self.assertEqual(result.elements[0].label, "Open")
        self.assertEqual(call.call_count, 3)

    def test_replay_selects_finding_trace_instead_of_whole_run(self):
        trace = {"kind": "tap", "target": {"label": "Confirm"}}
        report = {"events": [{"type": "step", "kind": "back"},
                             {"type": "finding", "reproduction": [trace]}]}
        self.assertEqual(recorded_actions(report, 0), [trace])

    def test_offline_restores_original_wifi_and_data(self):
        android = Mock()
        android.call.side_effect = [b"1", b"0", b"", b"", b"", b""]
        events = []
        with patch("ghost_user.environments.time.sleep"):
            with environment(android, "offline", events.append):
                pass
        calls = [call.args for call in android.call.call_args_list]
        self.assertIn(("shell", "svc", "wifi", "enable"), calls)
        self.assertIn(("shell", "svc", "data", "disable"), calls)
        self.assertTrue(events[-1]["restored"])

    def test_summary_counts_visited_screens_from_local_step_events(self):
        report = {"status": "completed", "events": [
            {"type": "step", "screen": "home"},
            {"type": "step", "screen": "detail"},
            {"type": "step", "screen": "detail"},
            {"type": "performance", "screen": "ignored"},
        ]}
        self.assertEqual(summary(report)["visited_screens"], 2)

    def test_regression_comparison_and_issue_draft(self):
        finding = {"type": "finding", "category": "ui", "title": "Overlap", "status": "suspected", "reproduction": []}
        config = {"package": PACKAGE, "scenario": "detail", "profile": "normal"}
        first = {"id": "a", "status": "completed", "config": config, "duration_ms": 2000, "events": [finding]}
        second = {"id": "b", "status": "completed", "config": config, "duration_ms": 1000, "events": []}
        result = compare_reports(first, second)
        self.assertEqual(result["duration_reduction_percent"], 50)
        self.assertEqual(len(result["not_observed"]), 1)
        self.assertIn("Overlap", issue_draft(first, 0))

    def test_batch_reserves_devices_and_rejects_duplicates(self):
        with tempfile.TemporaryDirectory() as path:
            session = Session(Path(path))
            a = Config("emulator-5964", PACKAGE, "local", "curious", 2)
            b = Config("emulator-5966", PACKAGE, "local", "curious", 2)
            with patch("ghost_user.server.devices", return_value=[a.serial, b.serial]), patch("ghost_user.server.threading.Thread"):
                created = session.start_many([a, b])
                self.assertEqual(len(created), 2)
                self.assertEqual(created[0]["batch_id"], created[1]["batch_id"])
                self.assertEqual(len(session.active), 2)
                with self.assertRaises(ValueError):
                    session.start(a)
                for _, _, lease in session.active.values():
                    lease.release()

if __name__ == "__main__":
    unittest.main()
