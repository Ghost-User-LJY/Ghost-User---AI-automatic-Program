import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from zipfile import ZipFile

from ghost_user.engine import parse_screen
from ghost_user.privacy import blank_png, redact_text
from ghost_user.product import (_free_emulator_port, available_avds, export_run, import_run,
                                package_installed, start_avd, wait_for_boot, test_gemini as check_gemini)
from ghost_user.reports import aggregate_findings, summary


class ProductTests(unittest.TestCase):
    def test_sensitive_screen_removes_private_text_and_masks_image(self):
        package = "com.example.app"
        png = blank_png(100, 200) + b"original-payload"
        xml = (f'<hierarchy><node package="{package}" class="android.widget.EditText" '
               'password="true" focused="true" text="test-secret" bounds="[0,0][100,50]"/>'
               f'<node package="{package}" text="tester@example.com" bounds="[0,50][100,100]"/>'
               '</hierarchy>').encode()
        parsed = parse_screen(png, xml, package)
        self.assertNotIn("test-secret", str(parsed.texts))
        self.assertNotIn("tester@example.com", str(parsed.texts))
        self.assertEqual(parsed.png, blank_png(100, 200))
        self.assertNotEqual(parsed.png, png)
        self.assertNotIn("tester@example.com", redact_text("user=tester@example.com"))

    def test_export_contains_only_report_and_known_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            (directory / "step-001.png").write_bytes(b"png")
            (directory / "crash.log").write_text("crash")
            (directory / "credentials.txt").write_text("private")
            buffer = io.BytesIO()
            export_run(directory, {"status": "completed", "events": []}, buffer)
            with ZipFile(buffer) as archive:
                self.assertEqual(set(archive.namelist()), {"report.json", "step-001.png", "crash.log"})
                self.assertEqual(json.loads(archive.read("report.json"))["status"], "completed")
            with self.assertRaises(ValueError):
                export_run(directory, {"status": "running"}, io.BytesIO())

    def test_available_avds_filters_and_reports_emulator_errors(self):
        emulator = Path("/android-sdk/emulator/emulator")
        listing = Mock(stdout="Pixel_8\nBad Name!\nTablet-2\n")
        with patch("ghost_user.product.emulator_path", return_value=emulator), \
                patch("ghost_user.product.subprocess.run", return_value=listing) as run:
            self.assertEqual(available_avds(), ["Pixel_8", "Tablet-2"])
        self.assertEqual(run.call_args.args[0], [str(emulator), "-list-avds"])
        self.assertEqual(run.call_args.kwargs, {"capture_output": True, "text": True, "timeout": 15, "check": True})
        with patch("ghost_user.product.emulator_path", return_value=emulator), \
                patch("ghost_user.product.subprocess.run", side_effect=subprocess.CalledProcessError(1, "emulator")):
            with self.assertRaisesRegex(RuntimeError, "가상 기기 목록을 불러오지 못했습니다"):
                available_avds()

    def test_start_avd_uses_free_port_and_waits_for_boot(self):
        emulator = Path("/android-sdk/emulator/emulator")
        process = Mock()
        with patch("ghost_user.product.available_avds", return_value=["Pixel_8"]), \
                patch("ghost_user.product.emulator_path", return_value=emulator), \
                patch("ghost_user.product._free_emulator_port", return_value=5556), \
                patch("ghost_user.product.subprocess.Popen", return_value=process) as popen, \
                patch("ghost_user.product.wait_for_boot", return_value="emulator-5556") as wait:
            result = start_avd("Pixel_8")
        self.assertEqual(result, {"started": True, "name": "Pixel_8", "serial": "emulator-5556", "booted": True})
        self.assertEqual(popen.call_args.args[0], [str(emulator), "-avd", "Pixel_8", "-port", "5556", "-no-snapshot-save"])
        self.assertEqual(popen.call_args.kwargs, {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "start_new_session": True})
        wait.assert_called_once_with("emulator-5556", process)
        with patch("ghost_user.product.available_avds", return_value=["Pixel_8"]):
            with self.assertRaisesRegex(ValueError, "설치된 Android 가상 기기를 선택하세요"):
                start_avd("Missing")

    def test_free_emulator_port_skips_connected_and_busy_ports(self):
        with patch("ghost_user.product.devices", return_value=["emulator-5554"]), \
                patch("ghost_user.product._port_is_free", side_effect=lambda port: port != 5556):
            self.assertEqual(_free_emulator_port(), 5558)

    def test_wait_for_boot_polls_until_boot_completed(self):
        process = Mock()
        process.poll.return_value = None
        with patch("ghost_user.product.devices", side_effect=[[], ["emulator-5554"], ["emulator-5554"]]), \
                patch("ghost_user.product.adb", side_effect=[b"", b"1\n"]) as adb, \
                patch("ghost_user.product.time.sleep") as sleep:
            self.assertEqual(wait_for_boot("emulator-5554", process), "emulator-5554")
        self.assertEqual(sleep.call_count, 2)
        self.assertEqual(adb.call_args.args, ("shell", "getprop", "sys.boot_completed"))
        self.assertEqual(adb.call_args.kwargs, {"serial": "emulator-5554", "timeout": 10})

    def test_wait_for_boot_detects_process_exit_and_timeout(self):
        process = Mock()
        process.poll.return_value = 1
        with self.assertRaisesRegex(RuntimeError, "프로세스가 종료"):
            wait_for_boot("emulator-5554", process, timeout=10)
        alive = Mock()
        alive.poll.return_value = None
        with self.assertRaisesRegex(RuntimeError, "시간이 초과"):
            wait_for_boot("emulator-5554", alive, timeout=0)

    def test_package_check_exact_match(self):
        with patch("ghost_user.product.devices", return_value=["emulator-5554"]), \
                patch("ghost_user.product.adb", return_value=b"package:com.example.app2\n"):
            self.assertFalse(package_installed("emulator-5554", "com.example.app"))

    def test_import_export_roundtrip_without_overwriting_original(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            original = root / "original"
            original.mkdir()
            (original / "step-001.png").write_bytes(blank_png(10, 10))
            buffer = io.BytesIO()
            export_run(original, {"id": "old", "status": "completed", "config": {}, "events": []}, buffer)
            result = import_run(root, buffer)
            self.assertNotEqual(result["id"], "old")
            self.assertEqual(result["imported_from"], "old")
            self.assertEqual((root / result["id"] / "step-001.png").read_bytes(), blank_png(10, 10))
            bad = io.BytesIO()
            with ZipFile(bad, "w") as archive:
                archive.writestr("../escape", "bad")
            with self.assertRaises(ValueError):
                import_run(root, bad)

    def test_corrupt_import_is_rejected_and_existing_history_recovers(self):
        from ghost_user.server import Session
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            report = {"status": "completed", "config": {},
                      "events": [{"type": "review", "available_targets": [None]}]}
            buffer = io.BytesIO()
            with ZipFile(buffer, "w") as archive:
                archive.writestr("report.json", json.dumps(report))
            with self.assertRaises(ValueError):
                import_run(root, buffer)
            self.assertEqual(list(root.iterdir()), [])
            broken = root / ("a" * 32)
            broken.mkdir()
            (broken / "report.json").write_text(json.dumps(report))
            self.assertEqual(Session(root).history(), [])
            self.assertTrue(broken.exists())

    def test_duplicate_findings_preserve_each_review_and_accuracy(self):
        first = {"id": "first", "config": {"package": "com.example.app"}, "events": [{
            "type": "finding", "status": "suspected", "category": "ui", "title": "Text clipped",
            "triage": {"verdict": "false_positive", "severity": "low"}}]}
        second = {"id": "second", "config": {"package": "com.example.app"}, "events": [{
            "type": "finding", "status": "confirmed", "category": "ui", "title": "Text clipped"}]}
        rows = aggregate_findings([first, second])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], "confirmed")
        self.assertEqual(len(rows[0]["occurrences"]), 2)
        self.assertEqual(rows[0]["occurrences"][0]["triage"]["verdict"], "false_positive")
        self.assertEqual(summary(first)["human_reviewed"], 1)
        self.assertEqual(summary(first)["human_confirmed"], 0)

    def test_gemini_connection_uses_only_synthetic_prompt(self):
        with patch("urllib.request.urlopen", return_value=io.BytesIO(b'{"candidates":[{}]}')) as urlopen:
            self.assertTrue(check_gemini("fake-key", "test-model")["ok"])
            body = json.loads(urlopen.call_args.args[0].data)
            self.assertEqual(body["contents"][0]["parts"], [{"text": "Reply OK."}])
