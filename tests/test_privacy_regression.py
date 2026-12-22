import os
import importlib.util
import unittest
from unittest.mock import patch

from ghost_user.engine import Android, Config, Action, Element, Screen, parse_screen, permitted_actions
from ghost_user.privacy import blank_png, normalized_regions
from ghost_user.reports import compare_reports, condition_differences, crash_signature, finding_key, select_baseline


PACKAGE = "com.example.app"
XML = (f'<?xml version="1.0"?><hierarchy><node package="{PACKAGE}" text="Secret label" '
       'enabled="true" clickable="true" bounds="[0,0][50,50]"/>'
       f'<node package="{PACKAGE}" text="Open" enabled="true" clickable="true" bounds="[50,100][100,150]"/></hierarchy>').encode()


class PrivacyRegressionTests(unittest.TestCase):
    def test_manual_region_hides_text_and_action_candidate(self):
        screen = parse_screen(blank_png(100, 200), XML, PACKAGE, ((0, 0, 500, 250),))
        self.assertEqual([item.label for item in screen.elements], ["Open"])
        self.assertNotIn("Secret label", screen.texts)
        with self.assertRaises(ValueError):
            normalized_regions([[0, 0, 1001, 500]])

    def test_dangerous_actions_are_excluded_and_rejected(self):
        xml = (f'<hierarchy><node package="{PACKAGE}" enabled="true" clickable="true" '
               'text="결제하기" bounds="[0,0][50,50]"/>'
               f'<node package="{PACKAGE}" enabled="true" clickable="true" '
               'text="Continue" resource-id="app:id/deleteAccount" bounds="[50,0][100,50]"/>'
               f'<node package="{PACKAGE}" enabled="true" clickable="true" '
               'text="로그인 없이 둘러보기" bounds="[0,100][100,150]"/></hierarchy>').encode()
        screen = parse_screen(blank_png(100, 200), xml, PACKAGE)
        self.assertEqual([action.reason for action in permitted_actions(screen, "curious")], ["로그인 없이 둘러보기"])
        unsafe = Screen(screen.png, 100, 200, [Element(0, "Delete account", 10, 10, "tap")], "")
        android = Android(Config("emulator-5554", PACKAGE, "gemini", "curious", 1))
        with patch.object(android, "foreground", return_value=True), patch.object(android, "call") as call:
            with self.assertRaises(ValueError):
                android.act(unsafe, Action("tap", 0))
            call.assert_not_called()

    @unittest.skipUnless(importlib.util.find_spec("PIL"), "Pillow not installed")
    def test_image_only_personal_data_is_masked(self):
        from PIL import Image
        import io
        source = io.BytesIO()
        Image.new("RGB", (100, 200), "white").save(source, format="PNG")
        with patch("ghost_user.engine.text_regions", return_value=[("qa@example.test", (10, 10, 40, 40))]):
            screen = parse_screen(source.getvalue(), XML, PACKAGE, scan_pixels=True)
        image = Image.open(io.BytesIO(screen.png))
        self.assertEqual(image.getpixel((20, 20)), (53, 56, 62))
        self.assertEqual(image.getpixel((90, 190)), (255, 255, 255))
        with patch("ghost_user.engine.text_regions", return_value=None):
            screen = parse_screen(source.getvalue(), XML, PACKAGE, scan_pixels=True)
        self.assertEqual(Image.open(io.BytesIO(screen.png)).getpixel((90, 190)), (53, 56, 62))

    def test_capture_applies_fixed_mask_to_every_screen(self):
        config = Config("emulator-5554", PACKAGE, "gemini", "curious", 2,
                        mask_regions=((0, 0, 500, 250),))
        android = Android(config)
        with patch.object(android, "call", side_effect=[XML, blank_png(100, 200)] * 2) as call:
            for _ in range(2):
                screen = android.capture()
                self.assertNotIn("Secret label", screen.texts)
                self.assertEqual([item.label for item in screen.elements], ["Open"])
            self.assertEqual(call.call_count, 4)

    def test_legacy_approval_configuration_runs_automatically(self):
        raw = {"serial": "emulator-5554", "package": PACKAGE, "mode": "gemini",
               "persona": "curious", "max_steps": 1, "privacy_mode": "approval",
               "mask_regions": [[0, 0, 500, 250]]}
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}):
            config = Config.parse(raw)
        self.assertNotIn("privacy_mode", config.__dict__)
        android = Android(config)
        with patch.object(android, "call", side_effect=[XML, blank_png(100, 200)]):
            screen = android.capture()
        self.assertNotIn("Secret label", screen.texts)
        # Legacy configuration parsing preserves fixed masks without an approval setting.
        self.assertEqual(config.mask_regions, ((0, 0, 500, 250),))

    def test_historical_approval_report_remains_distinct(self):
        config = {"package": PACKAGE, "mode": "gemini"}
        previous = {"config": {**config, "privacy_mode": "approval"}}
        current = {"config": config}
        self.assertIn("privacy_mode", condition_differences(previous, current))

    def test_baseline_prioritizes_distinct_build_and_excludes_batch(self):
        config = {"package": PACKAGE, "scenario": "detail", "mode": "gemini"}
        def run(id, label, finished, **extra):
            return {"id": id, "status": "completed", "config": {**config, "build_label": label}, "finished_at": finished, "events": [], **extra}
        current = run("current", "v2", "4", batch_id="batch")
        old = run("old", "v1", "1")
        same = run("same", "v2", "3")
        sibling = run("sibling", "v0", "3", batch_id="batch")
        self.assertEqual(select_baseline(current, [same, old, sibling, current])["id"], "old")

    def test_regression_resolution_requires_targeted_complete_replay(self):
        config = {"package": PACKAGE, "scenario": "detail", "mode": "gemini"}
        finding = {"type": "finding", "category": "ui", "title": "Overlap", "status": "suspected"}
        before = {"id": "old", "status": "completed", "config": config, "events": [finding, {"type": "review", "completed_checks": ["open"]}]}
        after = {"id": "new", "status": "completed", "config": config, "events": []}
        result = compare_reports(before, after)
        self.assertEqual(result["checkpoint_changes"]["lost"], ["open"])
        self.assertEqual(result["resolved_verified"], [])
        replay = {"id": "replay", "status": "completed", "config": config, "replay_of": "old", "replayed_finding_index": 0,
                  "regression_current_id": "new", "events": [{"type": "review"}, {"type": "replay_result", "status": "not_observed",
                  "actions_replayed": 1, "requested": 1, "not_observed": [finding_key(finding)]}]}
        self.assertEqual(len(compare_reports(before, after, [replay])["resolved_verified"]), 1)
        replay["events"][-1]["requested"] = 2
        self.assertEqual(compare_reports(before, after, [replay])["resolved_verified"], [])
        after["config"] = {**config, "quality": "full"}
        self.assertFalse(compare_reports(before, after)["comparable"])

    def test_crash_signature_ignores_timestamp_and_distinguishes_exception(self):
        first = "12-01 10:10:10.100 123 123 E AndroidRuntime: java.lang.IllegalStateException: invalid\n12-01 10:10:10.101 123 123 E AndroidRuntime: at com.example.Main.run(Main.java:10)"
        later = first.replace("10:10:10", "11:11:11").replace("123 123", "456 456")
        self.assertEqual(crash_signature(first), crash_signature(later))
        self.assertNotEqual(crash_signature(first), crash_signature(later.replace("IllegalStateException", "NullPointerException")))
