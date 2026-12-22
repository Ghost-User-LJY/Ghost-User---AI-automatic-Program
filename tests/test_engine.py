import io
import json
import os
import struct
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch

from ghost_user.engine import (Action, Android, Config, Decision, Observation, SCENARIOS, adb_path,
                               checkpoints_for, choose_gemini, choose_local, explore, parse_screen,
                               permitted_actions, report_failures, loading_finding)

PACKAGE = "dev.ghostuser.ghost_user"
PNG = b"\x89PNG\r\n\x1a\n" + bytes(8) + struct.pack(">II", 100, 200)


def screen(label):
    return parse_screen(PNG, f'<hierarchy><node package="{PACKAGE}" enabled="true" '
                        f'clickable="true" bounds="[10,20][90,80]" text="{label}"/>'
                        '<node package="other.app" enabled="true" clickable="true" '
                        'bounds="[10,80][90,100]"/></hierarchy>'.encode(), PACKAGE)


class FakeAndroid:
    def __init__(self):
        self.index = 0

    def launch(self):
        pass

    def foreground(self):
        return True

    def crashes(self):
        return {"old": "historical crash"} if self.index < 2 else {
            "old": "historical crash", "new": "FATAL EXCEPTION from demo"
        }

    def capture(self):
        return screen(["Details", "Expand"][self.index])

    def act(self, _screen, _action):
        self.index += 1


class EngineTests(unittest.TestCase):
    def test_anr_detection_ignores_other_packages_and_old_records(self):
        android = Android(Config("emulator-5554", PACKAGE, "local", "curious", 1))
        event = f"12-21 02:00:00.000 123 456 I am_anr: [0,123,{PACKAGE},0,Input dispatching timed out]"
        other = "12-21 02:00:01.000 123 456 I am_anr: [0,123,other.app,0,timeout]"
        with patch.object(android, "call", side_effect=[b"", (event + "\n" + other).encode()] * 2):
            detected = android.crashes()
            self.assertEqual(len(detected), 1)
            with tempfile.TemporaryDirectory() as folder:
                events = []
                self.assertEqual(report_failures(android, set(detected), Path(folder), events.append, [], 0), [])
                self.assertEqual(events, [])
        with tempfile.TemporaryDirectory() as folder, patch.object(android, "crashes", return_value=detected):
            findings = report_failures(android, set(), Path(folder), lambda _: None, [], 0)
            self.assertEqual((findings[0]["category"], findings[0]["status"]), ("anr", "confirmed"))

    def test_loading_and_delayed_response_are_suspected(self):
        loading = parse_screen(PNG, f'<hierarchy><node package="{PACKAGE}" class="android.widget.ProgressBar" bounds="[0,0][100,100]"/></hierarchy>'.encode(), PACKAGE)
        self.assertTrue(loading.loading)
        self.assertIsNone(loading_finding(loading, 1000, [], None))
        self.assertEqual(loading_finding(loading, 15000, [], None)["title"], "로딩 지속 의심")
        self.assertEqual(loading_finding(screen("Details"), 6000, [], None)["title"], "화면 응답 지연 의심")

    def test_adb_is_discovered_in_sdk_root(self):
        with tempfile.TemporaryDirectory() as directory:
            adb = Path(directory) / "platform-tools" / "adb"
            adb.parent.mkdir()
            adb.touch(mode=0o755)
            with patch.dict(os.environ, {"ANDROID_SDK_ROOT": directory}, clear=True), \
                    patch("ghost_user.engine.shutil.which", return_value=None):
                self.assertEqual(adb_path(), str(adb))

    def test_screen_ignores_other_packages(self):
        value = screen("Details")
        self.assertEqual(len(value.elements), 1)
        self.assertEqual((value.elements[0].x, value.elements[0].y), (50, 50))

    def test_loop_avoidance(self):
        value = screen("Details")
        action = choose_local(value, "curious", set())
        self.assertEqual(action, Action("tap", 0, "Details"))
        self.assertEqual(choose_local(value, "curious", {(value.signature, "tap", 0)}).kind, "back")

    def test_local_explores_content_before_back(self):
        value = parse_screen(PNG, (
            f'<hierarchy><node package="{PACKAGE}" enabled="true" clickable="true" '
            'bounds="[0,0][10,10]" text="Back"/>'
            f'<node package="{PACKAGE}" enabled="true" clickable="true" '
            'bounds="[10,20][90,80]" text="Expand"/></hierarchy>'
        ).encode(), PACKAGE)
        self.assertEqual(choose_local(value, "curious", set()).reason, "Expand")

    def test_persona_double_tap(self):
        self.assertEqual(choose_local(screen("Details"), "impatient", set()).kind, "double_tap")

    def test_gemini_response_selects_only_known_actions(self):
        value = screen("Details")
        config = Config("emulator-5554", PACKAGE, "gemini", "curious", 3)
        def response(choice):
            return io.BytesIO(json.dumps({"candidates": [{"content": {"parts": [{
                "text": json.dumps({"choice": choice, "reason": "Explore details",
                                    "expected": "Details opens", "outcome": "Visible details button",
                                    "observations": []})
            }]}}]}).encode())
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key",
                                       "GEMINI_MODEL": "test-model"}):
            with patch("urllib.request.urlopen", return_value=response(0)) as request:
                decision = choose_gemini(value, config, set(), [])
                self.assertEqual((decision.action.kind, decision.action.element), ("tap", 0))
                self.assertEqual(decision.action.expected, "Details opens")
                body = json.loads(request.call_args.args[0].data)
                self.assertEqual(body["contents"][0]["parts"][1]["inlineData"]["mimeType"], "image/png")
            with patch("urllib.request.urlopen", return_value=response(99)):
                with self.assertRaises(RuntimeError):
                    choose_gemini(value, config, set(), [])

    def test_model_defect_bounds_are_validated(self):
        config = Config("emulator-5554", PACKAGE, "gemini", "curious", 1)
        def reply(bounds):
            item = {"category": "ui", "title": "Overlap", "expected": "Visible",
                    "actual": "Two controls overlap", "confidence": "high", "bounds": bounds}
            data = {"choice": -1, "reason": "Finish", "expected": "", "outcome": "Overlap",
                    "completed_checks": [], "observations": [item]}
            return io.BytesIO(json.dumps({"candidates": [{"content": {"parts": [{"text": json.dumps(data)}]}}]}).encode())
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key", "GEMINI_MODEL": "test-model"}):
            with patch("urllib.request.urlopen", return_value=reply([100, 200, 300, 400])):
                result = choose_gemini(screen("Details"), config, set(), [], audit_only=True)
                self.assertEqual(result.observations[0].bounds, (100, 200, 300, 400))
            with patch("urllib.request.urlopen", return_value=reply([300, 200, 100, 450])):
                result = choose_gemini(screen("Details"), config, set(), [], audit_only=True)
                self.assertIsNone(result.observations[0].bounds)

    def test_search_actions_only_use_known_queries_and_search_fields(self):
        value = parse_screen(PNG, (
            f'<hierarchy><node package="{PACKAGE}" enabled="true" clickable="true" '
            'class="android.widget.EditText" text="검색어를 입력하세요" bounds="[0,0][100,50]"/>'
            f'<node package="{PACKAGE}" enabled="true" clickable="true" '
            'class="android.widget.EditText" text="Password" password="true" '
            'bounds="[0,50][100,100]"/></hierarchy>'
        ).encode(), PACKAGE)
        actions = permitted_actions(value, "curious", "search")
        self.assertEqual([(a.kind, a.text) for a in actions],
                         [("search", "ghostuser"), ("search", "ghostuser-no-match"), ("search", "")])

    def test_search_replaces_existing_text(self):
        value = parse_screen(PNG, (
            f'<hierarchy><node package="{PACKAGE}" enabled="true" clickable="true" '
            'class="android.widget.EditText" text="ghostuser" bounds="[0,0][100,50]"/></hierarchy>'
        ).encode(), PACKAGE)
        android = Android(Config("emulator-5554", PACKAGE, "gemini", "curious", 3, "search"))
        with patch.object(android, "foreground", return_value=True), patch.object(android, "call") as call:
            android.act(value, Action("search", 0, text="ghostuser-no-match"))
        self.assertIn((("shell", "input", "keyevent", "123"),), [c for c in call.call_args_list])
        self.assertIn((("shell", "input", "keyevent", "67", "67", "67", "67", "67", "67", "67", "67", "67"),),
                      [c for c in call.call_args_list])
        self.assertIn((("shell", "input", "text", "ghostuser-no-match"),), [c for c in call.call_args_list])

    def test_scenario_registry_drives_probes_and_checkpoints(self):
        config = Config("emulator-5554", PACKAGE, "gemini", "curious", 3, "search")
        self.assertEqual(checkpoints_for(config), SCENARIOS["search"].checkpoints)
        self.assertEqual(SCENARIOS["search"].search_probes, ("ghostuser", "ghostuser-no-match", ""))
        self.assertTrue(SCENARIOS["search"].auto_search_checks)
        self.assertEqual(SCENARIOS["general"].search_probes, ())

    def test_review_after_final_action_records_evidence(self):
        class ReviewAndroid(FakeAndroid):
            def crashes(self):
                return {}
        events = []
        decisions = [
            Decision(Action("tap", 0, "Open details", expected="Details opens"), "Button visible"),
            Decision(Action("stop"), "An unexpected view appeared", (
                Observation("functional", "Wrong screen", "Details", "Other screen", "high"),
            )),
        ]
        with tempfile.TemporaryDirectory() as directory:
            config = Config("emulator-5554", PACKAGE, "gemini", "curious", 1)
            with patch("ghost_user.engine.choose_gemini", side_effect=decisions) as gemini:
                explore(config, Path(directory), Event(), events.append, android=ReviewAndroid())
            self.assertEqual([e["type"] for e in events], ["review", "step", "review", "finding"])
            self.assertEqual(events[-1]["status"], "suspected")
            self.assertEqual(events[-1]["before_screenshot"], "step-001.png")
            self.assertEqual(events[-1]["screenshot"], "step-002.png")
            self.assertEqual(events[-1]["reproduction"][0]["expected"], "Details opens")
            self.assertTrue(gemini.call_args.args[5])
            self.assertTrue((Path(directory) / "step-002.png").exists())

    def test_report_captures_new_crash_and_reproduction(self):
        events = []
        with tempfile.TemporaryDirectory() as directory:
            config = Config("emulator-5554", PACKAGE, "local", "curious", 5)
            explore(config, Path(directory), Event(), events.append, android=FakeAndroid())
            self.assertEqual([event["type"] for event in events], ["step", "step", "finding"])
            self.assertEqual(len(events[-1]["reproduction"]), 2)
            self.assertEqual((Path(directory) / "crash.log").read_text(), "FATAL EXCEPTION from demo")
            self.assertTrue((Path(directory) / "step-002.png").exists())


if __name__ == "__main__":
    unittest.main()
