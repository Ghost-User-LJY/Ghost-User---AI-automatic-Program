"""Android emulator driver built on ADB, UIAutomator and logcat."""
from __future__ import annotations

import hashlib
import os
import re
import shlex
import shutil
import subprocess
import time
import xml.etree.ElementTree as ET
from contextlib import AbstractContextManager
from pathlib import Path
from typing import TYPE_CHECKING, Callable

from ..environments import environment as apply_environment
from ..privacy import redact_text
from .base import DriverCapabilities

if TYPE_CHECKING:
    from ..engine import Action, Config, Screen

SERIAL = re.compile(r"emulator-\d+")
SDK_MARKERS = ("platform-tools", "emulator", "build-tools", "platforms", "cmdline-tools")


def _sdk_roots() -> list[Path]:
    values = (
        os.environ.get("ANDROID_HOME"),
        os.environ.get("ANDROID_SDK_ROOT"),
        str(Path.home() / "Library/Android/sdk"),
        str(Path.home() / "Android/Sdk"),
    )
    return [Path(value).expanduser() for value in values if value]


def android_sdk_root() -> Path:
    for root in _sdk_roots():
        if root.is_dir() and any((root / marker).is_dir() for marker in SDK_MARKERS):
            return root
    raise RuntimeError("Android SDK를 찾을 수 없습니다. Android Studio SDK Manager에서 Android SDK를 설치하세요.")


def adb_path() -> str:
    candidates = [
        os.environ.get("ADB_PATH"),
        shutil.which("adb"),
        *(str(root / "platform-tools" / "adb") for root in _sdk_roots()),
        "/opt/homebrew/bin/adb",
        "/usr/local/bin/adb",
    ]
    for candidate in candidates:
        if candidate:
            path = Path(candidate).expanduser()
            if path.is_file() and os.access(path, os.X_OK):
                return str(path)
    raise RuntimeError("ADB를 찾을 수 없습니다. Android Studio SDK Manager에서 Platform-Tools를 설치하세요.")


def adb(*args: str, serial: str | None = None, timeout: int = 30) -> bytes:
    command = [adb_path()]
    if serial:
        command += ["-s", serial]
    try:
        result = subprocess.run(
            command + list(args), capture_output=True, timeout=timeout, check=False
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"ADB 명령 제한 시간 초과 ({timeout}초)") from None
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace").strip() or "ADB 명령 실패")
    return result.stdout


def devices() -> list[str]:
    return [
        fields[0]
        for line in adb("devices").decode().splitlines()
        if len(fields := line.split()) >= 2
        and SERIAL.fullmatch(fields[0])
        and fields[1] == "device"
    ]


class AndroidDriver:
    platform = "android"
    capabilities = DriverCapabilities(
        profiles=frozenset({"normal", "compact", "large_text", "offline"}),
        install=True,
        offline=True,
        resize=True,
        anr=True,
        crashes=True,
        memory=True,
    )

    def __init__(self, config: Config):
        self.config = config

    @property
    def device_id(self) -> str:
        return self.config.device_id

    def call(self, *args: str, timeout: int = 30) -> bytes:
        return adb(*args, serial=self.config.serial, timeout=timeout)

    def launch(self) -> None:
        if self.config.serial not in devices():
            raise RuntimeError("에뮬레이터 연결이 끊겼습니다.")
        if not self.call("shell", "pm", "path", self.config.package).strip():
            raise RuntimeError("대상 앱이 설치되어 있지 않습니다.")
        try:
            response = self.call("shell", "monkey", "-p", self.config.package,
                                 "-c", "android.intent.category.LAUNCHER", "1").decode()
        except RuntimeError:
            response = ""
        if "Events injected: 1" not in response:
            # New AVDs may reject Monkey when they expose no physical system keys.
            resolved = self.call("shell", "cmd", "package", "resolve-activity", "--brief",
                                 "-a", "android.intent.action.MAIN", "-c",
                                 "android.intent.category.LAUNCHER", self.config.package).decode().splitlines()
            component = next((line.strip() for line in reversed(resolved)
                              if line.strip().startswith(self.config.package + "/")), None)
            if not component:
                raise RuntimeError("대상 앱의 런처 Activity를 찾을 수 없습니다.")
            self.call("shell", "am", "start", "-W", "-n", component)
        time.sleep(1.5)

    def foreground(self) -> bool:
        info = self.call("shell", "dumpsys", "activity", "activities").decode(errors="replace")
        for line in info.splitlines():
            if re.search(r"(?:topResumedActivity|mResumedActivity)[:=]", line):
                if re.search(r"\b" + re.escape(self.config.package) + r"/", line):
                    return True
        return False

    def capture(self, *, scan_pixels: bool = True) -> Screen:
        from ..engine import parse_screen

        path = "/sdcard/ghost-user-window.xml"
        last_error = None
        for attempt in range(3):
            try:
                xml = self.call("exec-out", f"rm -f {path} && uiautomator dump {path} >/dev/null && cat {path}; result=$?; rm -f {path}; exit $result", timeout=25)
                if not xml.lstrip().startswith(b"<?xml"):
                    raise RuntimeError("UI Automator가 유효한 XML을 반환하지 않았습니다.")
                png = self.call("exec-out", "screencap", "-p")
                screen = parse_screen(png, xml, self.config.package, self.config.mask_regions, scan_pixels=scan_pixels)
                break
            except (RuntimeError, ET.ParseError) as error:
                last_error = error
                if attempt < 2:
                    time.sleep(1.2 * (attempt + 1))
        else:
            raise RuntimeError(f"UI 트리 수집 실패 (3회 재시도): {last_error}")
        return screen

    def act(self, screen: Screen, action: Action) -> None:
        from ..engine import SEARCH_CLEAR_PATTERN, SEARCH_HINT_PATTERN, SEARCH_INPUTS, dangerous_action

        if not self.foreground():
            raise RuntimeError("대상 앱이 포그라운드에 있지 않습니다.")
        if action.kind == "back":
            self.call("shell", "input", "keyevent", "4")
            return
        element = next((item for item in screen.elements if item.id == action.element), None)
        if element is None:
            raise ValueError("존재하지 않는 UI 요소입니다.")
        if element.kind != "scroll" and dangerous_action(element.label):
            raise ValueError("위험한 행동은 자동 실행하지 않습니다.")
        if action.kind in {"scroll", "scroll_up"} and element.kind == "scroll":
            offset = screen.height // 4
            end_y = min(screen.height - 1, element.y + offset) if action.kind == "scroll_up" else max(0, element.y - offset)
            self.call("shell", "input", "swipe", str(element.x), str(element.y),
                      str(element.x), str(end_y), "400")
        elif action.kind == "search" and element.kind == "search" and action.text in SEARCH_INPUTS:
            clear = next((item for item in screen.elements if item.kind == "tap"
                          and SEARCH_CLEAR_PATTERN.search(item.label)), None)
            if clear is not None and element.label in SEARCH_INPUTS and element.label:
                self.call("shell", "input", "tap", str(clear.x), str(clear.y))
                if not action.text:
                    return
            self.call("shell", "input", "tap", str(element.x), str(element.y))
            if not self.foreground():
                raise RuntimeError("검색 입력 대상 앱이 포그라운드를 벗어났습니다.")
            time.sleep(0.35)
            # Flutter text fields may ignore an injected Ctrl+A. Move to the end
            # and delete the visible field contents before typing the next query.
            if clear is None and not SEARCH_HINT_PATTERN.search(element.label):
                self.call("shell", "input", "keyevent", "123")
                self.call("shell", "input", "keyevent", *("67" for _ in element.label))
            if len(action.text) > 24:
                # Slow emulators may lose rapidly injected keystrokes during rebuilds.
                for offset in range(0, len(action.text), 6):
                    self.call("shell", "input", "text", action.text[offset:offset + 6])
                    time.sleep(0.18)
            elif action.text:
                self.call("shell", "input", "text", action.text)
            self.call("shell", "input", "keyevent", "66")
        elif action.kind in {"tap", "double_tap"} and element.kind == "tap":
            self.call("shell", "input", "tap", str(element.x), str(element.y))
            if action.kind == "double_tap" and self.foreground():
                current = self.capture()
                if any(item.kind == "tap" and item.label == element.label
                       and (item.x, item.y) == (element.x, element.y) for item in current.elements):
                    self.call("shell", "input", "tap", str(element.x), str(element.y))
        else:
            raise ValueError("UI 요소와 행동이 일치하지 않습니다.")

    def crashes(self) -> dict[str, str]:
        output = self.call("logcat", "-b", "crash", "-d", "-v", "threadtime").decode(errors="replace")
        events = {}
        for block in re.split(r"(?=^.*FATAL EXCEPTION:)", output, flags=re.MULTILINE):
            if "FATAL EXCEPTION:" in block and re.search(
                r"Process:\s*" + re.escape(self.config.package) + r"(?=,|:)", block
            ):
                fingerprint = hashlib.sha256(block.splitlines()[0].encode()).hexdigest()
                events[fingerprint] = redact_text(block[:10000])
        # Android activity manager emits confirmed ANRs in the events buffer.
        try:
            anrs = self.call("logcat", "-b", "events", "-d", "-v", "threadtime", "-s", "am_anr:I").decode(errors="replace")
        except (RuntimeError, OSError):
            anrs = ""
        for line in anrs.splitlines():
            if re.search(r"am_anr\s*:\s*\[\d+,\d+," + re.escape(self.config.package) + r"(?:,|\])", line):
                events[hashlib.sha256(line.encode()).hexdigest()] = "ANR: " + redact_text(line)
        return events

    def environment(self, profile: str, publish: Callable[[dict], None]) -> AbstractContextManager[None]:
        return apply_environment(self, profile, publish)

    def build_info(self) -> dict:
        metadata = self.call("shell", "dumpsys", "package", self.config.package).decode(errors="replace")
        build = {}
        for key in ("versionName", "versionCode", "lastUpdateTime"):
            match = re.search(r"\b" + key + r"=([^\n]+)", metadata)
            if match:
                build[key] = match[1].strip()
        try:
            paths = [line.removeprefix("package:") for line in self.call("shell", "pm", "path", self.config.package).decode().splitlines()
                     if line.startswith("package:")]
            if paths:
                output = self.call("shell", "sha256sum", *(shlex.quote(path) for path in paths), timeout=60).decode()
                hashes = re.findall(r"^([a-fA-F0-9]{64})\s", output, re.MULTILINE)
                if len(hashes) == len(paths):
                    build["apkDigest"] = hashlib.sha256("".join(sorted(hashes)).encode()).hexdigest()
        except (RuntimeError, OSError, UnicodeError):
            pass
        return build

    def device_info(self) -> dict:
        return {
            "model": self.call("shell", "getprop", "ro.product.model").decode().strip(),
            "android": self.call("shell", "getprop", "ro.build.version.release").decode().strip(),
            "size": self.call("shell", "wm", "size").decode().strip(),
            "density": self.call("shell", "wm", "density").decode().strip(),
            "platform": self.platform,
        }

    def memory_usage(self) -> int | None:
        try:
            memory = self.call("shell", "dumpsys", "meminfo", self.config.package).decode(errors="replace")
        except (RuntimeError, OSError):
            return None
        match = re.search(r"TOTAL PSS:\s*(\d+)", memory)
        return int(match[1]) if match else None

    def reset_app(self) -> None:
        self.call("shell", "am", "force-stop", self.config.package)
