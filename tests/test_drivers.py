import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ghost_user.drivers import Android, AndroidDriver, DriverCapabilities, android_sdk_root, create_driver
from ghost_user.drivers.android import adb_path
from ghost_user.engine import Android as EngineAndroid, Config
from ghost_user.product import emulator_path
from ghost_user.reports import compare_reports, condition_differences

PACKAGE = "com.example.ghostuser"
RAW_CONFIG = {"serial": "emulator-5554", "package": PACKAGE, "mode": "local",
              "persona": "curious", "max_steps": 3}
BASE_CONFIG = {**RAW_CONFIG, "scenario": "general", "profile": "normal", "quality": "fast",
               "build_label": "", "goal": "", "project": "", "mask_regions": []}
BASE_DEVICE = {"model": "Pixel 8", "android": "15", "size": "Physical size: 1080x2400",
               "density": "Physical density: 420"}


class DriverTests(unittest.TestCase):
    def test_factory_and_legacy_defaults_select_android_driver(self):
        legacy = Config.parse(RAW_CONFIG)
        self.assertEqual((legacy.platform, legacy.device_id), ("android", "emulator-5554"))
        self.assertEqual(Config.parse({**RAW_CONFIG, "platform": "android"}).platform, "android")
        driver = create_driver(legacy)
        self.assertIs(EngineAndroid, AndroidDriver)
        self.assertIs(Android, AndroidDriver)
        self.assertIsInstance(driver, AndroidDriver)
        self.assertEqual((driver.platform, driver.device_id), ("android", "emulator-5554"))
        self.assertEqual(driver.capabilities, DriverCapabilities(
            profiles=frozenset({"normal", "compact", "large_text", "offline"}),
            install=True, offline=True, resize=True, anr=True, crashes=True, memory=True))
        with self.assertRaisesRegex(ValueError, "지원하지 않는 기기 플랫폼"):
            Config.parse({**RAW_CONFIG, "platform": "ios"})
        with self.assertRaisesRegex(ValueError, "지원하지 않는 기기 플랫폼"):
            create_driver(Config("emulator-5554", PACKAGE, "local", "curious", 1, platform="ios"))

    def test_android_metadata_and_reset_keep_existing_command_behaviour(self):
        driver = AndroidDriver(Config.parse(RAW_CONFIG))
        apk_hash = "a" * 64
        outputs = {
            ("shell", "dumpsys", "package", PACKAGE): b"versionName=1.2.3\nversionCode=42\nlastUpdateTime=2026-01-01\n",
            ("shell", "pm", "path", PACKAGE): b"package:/data/app/base.apk\n",
            ("shell", "sha256sum", "/data/app/base.apk"): f"{apk_hash}  /data/app/base.apk\n".encode(),
            ("shell", "getprop", "ro.product.model"): b"Pixel 8\n",
            ("shell", "getprop", "ro.build.version.release"): b"15\n",
            ("shell", "wm", "size"): b"Physical size: 1080x2400\n",
            ("shell", "wm", "density"): b"Physical density: 420\n",
            ("shell", "dumpsys", "meminfo", PACKAGE): b"TOTAL PSS: 12345\n",
            ("shell", "am", "force-stop", PACKAGE): b"",
        }
        with patch.object(driver, "call", side_effect=lambda *args, **kwargs: outputs[args]) as call:
            build = driver.build_info()
            device = driver.device_info()
            memory = driver.memory_usage()
            driver.reset_app()
        self.assertEqual(build, {
            "versionName": "1.2.3", "versionCode": "42", "lastUpdateTime": "2026-01-01",
            "apkDigest": hashlib.sha256(apk_hash.encode()).hexdigest(),
        })
        self.assertEqual(device, {**BASE_DEVICE, "platform": "android"})
        self.assertEqual(memory, 12345)
        self.assertIn(("shell", "am", "force-stop", PACKAGE), [item.args for item in call.call_args_list])

    def test_legacy_android_report_compares_with_platform_aware_android_report(self):
        base = {"id": "a" * 32, "status": "completed", "config": BASE_CONFIG,
                "device": BASE_DEVICE, "build": {}, "events": []}
        current = {"id": "b" * 32, "status": "completed",
                   "config": {**BASE_CONFIG, "platform": "android"},
                   "device": {**BASE_DEVICE, "platform": "android"}, "build": {}, "events": []}
        self.assertEqual(condition_differences(base, current), [])
        comparison = compare_reports(base, current)
        self.assertTrue(comparison["comparable"])
        self.assertNotIn("비교 조건 불일치", " ".join(comparison["warnings"]))
        replay = {"id": "c" * 32, "status": "completed",
                  "config": {**BASE_CONFIG, "platform": "android", "max_steps": 1},
                  "device": {**BASE_DEVICE, "platform": "android"}, "events": []}
        self.assertEqual(condition_differences(current, replay, replay=True), [])

    def test_sdk_root_is_discovered_independently_from_adb(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sdk = root / "android-sdk"
            (sdk / "emulator").mkdir(parents=True)
            (sdk / "emulator" / "emulator").write_text("")
            homebrew = root / "homebrew" / "bin"
            homebrew.mkdir(parents=True)
            adb = homebrew / "adb"
            adb.write_text("")
            adb.chmod(0o755)
            env = {"ANDROID_SDK_ROOT": str(sdk), "ADB_PATH": str(adb), "HOME": str(root / "home")}
            with patch.dict(os.environ, env, clear=True), \
                    patch("ghost_user.drivers.android.shutil.which", return_value=None):
                self.assertEqual(android_sdk_root(), sdk)
                self.assertEqual(adb_path(), str(adb))
                self.assertEqual(emulator_path(), sdk / "emulator" / "emulator")

    def test_sdk_and_emulator_missing_errors_are_clear(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sdk = root / "sdk"
            (sdk / "platform-tools").mkdir(parents=True)
            env = {"ANDROID_SDK_ROOT": str(sdk), "HOME": str(root / "home")}
            with patch.dict(os.environ, env, clear=True), \
                    patch("ghost_user.drivers.android.shutil.which", return_value=None):
                self.assertEqual(android_sdk_root(), sdk)
                with self.assertRaisesRegex(ValueError, "Android Emulator를 설치"):
                    emulator_path()
            with patch.dict(os.environ, {"HOME": str(root / "home")}, clear=True), \
                    patch("ghost_user.drivers.android.shutil.which", return_value=None):
                with self.assertRaisesRegex(RuntimeError, "Android SDK를 찾을 수 없습니다"):
                    emulator_path()

    def test_other_platform_report_is_not_comparable(self):
        base = {"id": "a" * 32, "status": "completed", "config": BASE_CONFIG,
                "device": BASE_DEVICE, "build": {}, "events": []}
        ios = {"id": "d" * 32, "status": "completed",
               "config": {**BASE_CONFIG, "platform": "ios"},
               "device": {**BASE_DEVICE, "platform": "ios"}, "build": {}, "events": []}
        differences = condition_differences(base, ios)
        self.assertIn("platform", differences)
        self.assertIn("device", differences)
        self.assertFalse(compare_reports(base, ios)["comparable"])


if __name__ == "__main__":
    unittest.main()
