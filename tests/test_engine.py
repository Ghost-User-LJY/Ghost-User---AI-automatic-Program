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
                               permitted_actions)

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
        return screen(["Checkout", "Confirm"][self.index])

    def act(self, _screen, _action):
        self.index += 1


class EngineTests(unittest.TestCase):
    def test_adb_is_discovered_in_sdk_root(self):
        with tempfile.TemporaryDirectory() as directory:
            adb = Path(directory) / "platform-tools" / "adb"
            adb.parent.mkdir()
            adb.touch(mode=0o755)
            with patch.dict(os.environ, {"ANDROID_SDK_ROOT": directory}, clear=True), \
                    patch("ghost_user.engine.shutil.which", return_value=None):
                self.assertEqual(adb_path(), str(adb))

    def test_screen_ignores_other_packages(self):
        value = screen("Checkout")
        self.assertEqual(len(value.elements), 1)
        self.assertEqual((value.elements[0].x, value.elements[0].y), (50, 50))

    def test_loop_avoidance(self):
        value = screen("Checkout")
        action = choose_local(value, "curious", set())
        self.assertEqual(action, Action("tap", 0, "Checkout"))
        self.assertEqual(choose_local(value, "curious", {(value.signature, "tap", 0)}).kind, "back")

    def test_local_explores_content_before_back(self):
        value = parse_screen(PNG, (
            f'<hierarchy><node package="{PACKAGE}" enabled="true" clickable="true" '
            'bounds="[0,0][10,10]" text="Back"/>'
            f'<node package="{PACKAGE}" enabled="true" clickable="true" '
            'bounds="[10,20][90,80]" text="Confirm"/></hierarchy>'
        ).encode(), PACKAGE)
        self.assertEqual(choose_local(value, "curious", set()).reason, "Confirm")

    def test_persona_double_tap(self):
        self.assertEqual(choose_local(screen("Checkout"), "impatient", set()).kind, "double_tap")

    def test_gemini_response_selects_only_known_actions(self):
        value = screen("Checkout")
        config = Config("emulator-5554", PACKAGE, "gemini", "curious", 3)
        def response(choice):
            return io.BytesIO(json.dumps({"candidates": [{"content": {"parts": [{
                "text": json.dumps({"choice": choice, "reason": "Explore checkout",
                                    "expected": "Checkout opens", "outcome": "Visible checkout button",
                                    "observations": []})
            }]}}]}).encode())
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key",
                                       "GEMINI_MODEL": "test-model"}):
            with patch("urllib.request.urlopen", return_value=response(0)) as request:
                decision = choose_gemini(value, config, set(), [])
                self.assertEqual((decision.action.kind, decision.action.element), ("tap", 0))
                self.assertEqual(decision.action.expected, "Checkout opens")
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
                result = choose_gemini(screen("Checkout"), config, set(), [], audit_only=True)
                self.assertEqual(result.observations[0].bounds, (100, 200, 300, 400))
            with patch("urllib.request.urlopen", return_value=reply([300, 200, 100, 450])):
                result = choose_gemini(screen("Checkout"), config, set(), [], audit_only=True)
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
            Decision(Action("tap", 0, "Open checkout", expected="Checkout opens"), "Button visible"),
            Decision(Action("stop"), "An unexpected view appeared", (
                Observation("functional", "Wrong screen", "Checkout", "Other screen", "high"),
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
            self.assertEqual(events[-1]["reproduction"][0]["expected"], "Checkout opens")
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
