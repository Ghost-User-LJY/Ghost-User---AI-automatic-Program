"""Local installation, diagnostic and export operations."""
import json
import re
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import uuid
import urllib.error
import urllib.request
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from .drivers import adb, android_sdk_root, devices
from .engine import PACKAGE
from .reports import validate_report

BOOT_TIMEOUT_SECONDS = 180
BOOT_POLL_SECONDS = 1.0


def emulator_path():
    path = android_sdk_root() / "emulator" / "emulator"
    if not path.is_file():
        raise ValueError("Android SDK Manager에서 Android Emulator를 설치하세요.")
    return path


def available_avds():
    try:
        result = subprocess.run([str(emulator_path()), "-list-avds"], capture_output=True, text=True, timeout=15, check=True)
    except (OSError, subprocess.SubprocessError) as error:
        raise RuntimeError("Android 가상 기기 목록을 불러오지 못했습니다.") from error
    return [line.strip() for line in result.stdout.splitlines() if re.fullmatch(r"[A-Za-z0-9_.-]+", line.strip())]


def _port_is_free(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            return False
        return True


def _free_emulator_port():
    used = {int(match[1]) for serial in devices()
            if (match := re.fullmatch(r"emulator-(\d+)", serial))}
    for port in range(5554, 5684, 2):
        if port not in used and _port_is_free(port) and _port_is_free(port + 1):
            return port
    raise RuntimeError("사용 가능한 Android 에뮬레이터 포트가 없습니다. 실행 중인 가상 기기를 닫으세요.")


def wait_for_boot(serial, process, timeout=BOOT_TIMEOUT_SECONDS):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("Android 가상 기기 프로세스가 종료되었습니다. AVD 설정을 확인하세요.")
        if serial in devices():
            try:
                completed = adb("shell", "getprop", "sys.boot_completed", serial=serial, timeout=10).decode(errors="replace").strip()
            except (RuntimeError, OSError):
                completed = ""
            if completed == "1":
                return serial
        time.sleep(BOOT_POLL_SECONDS)
    raise RuntimeError(f"가상 기기 부팅 완료 대기 시간이 초과되었습니다. 연결을 새로고침해 {serial}을 확인하세요.")


def start_avd(name):
    if not isinstance(name, str) or name not in available_avds():
        raise ValueError("설치된 Android 가상 기기를 선택하세요.")
    executable = emulator_path()
    port = _free_emulator_port()
    serial = f"emulator-{port}"
    try:
        process = subprocess.Popen([str(executable), "-avd", name, "-port", str(port), "-no-snapshot-save"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError as error:
        raise RuntimeError("Android 에뮬레이터를 실행하지 못했습니다. AVD 설정을 확인하세요.") from error
    wait_for_boot(serial, process)
    return {"started": True, "name": name, "serial": serial, "booted": True}


def package_installed(serial, package):
    if serial not in devices() or not PACKAGE.fullmatch(package):
        raise ValueError("에뮬레이터와 패키지 이름을 확인하세요.")
    installed = adb("shell", "pm", "list", "packages", package, serial=serial).decode(errors="replace")
    return f"package:{package}" in installed.splitlines()


def inspect_apk(path):
    sdk = android_sdk_root()
    candidates = sorted((sdk / "build-tools").glob("*/aapt"), reverse=True)
    if not candidates:
        raise ValueError("Android SDK Manager에서 Build-Tools를 설치하세요.")
    result = subprocess.run([str(candidates[0]), "dump", "badging", str(path)],
                            capture_output=True, timeout=30, check=False)
    match = re.search(r"^package: name='([^']+)'", result.stdout.decode(errors="replace"), re.M)
    if result.returncode or not match or not PACKAGE.fullmatch(match[1]):
        raise ValueError("유효한 Android APK를 선택하세요.")
    return match[1]


def test_gemini(key, model):
    if not key or not re.fullmatch(r"[A-Za-z0-9._-]+", model):
        raise ValueError("Gemini API 키와 모델을 설정하세요.")
    request = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=json.dumps({"contents": [{"parts": [{"text": "Reply OK."}]}],
                         "generationConfig": {"maxOutputTokens": 32}}).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
    )
    context = None
    if getattr(sys, "frozen", False):
        import certifi
        context = ssl.create_default_context(cafile=certifi.where())
    try:
        with urllib.request.urlopen(request, timeout=30, context=context) as response:
            data = json.load(response)
        if not data.get("candidates"):
            raise RuntimeError("모델 응답이 비어 있습니다.")
        return {"ok": True, "model": model}
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"Gemini 연결 실패 (HTTP {error.code})") from None
    except (OSError, ValueError) as error:
        raise RuntimeError("Gemini 네트워크 또는 응답 오류") from error


def suggest_goals(key, model, description):
    if not key or not re.fullmatch(r"[A-Za-z0-9._-]+", model):
        raise ValueError("Gemini API 키와 모델을 설정하세요.")
    if not isinstance(description, str) or not 1 <= len(description.strip()) <= 1000:
        raise ValueError("앱 또는 테스트 목표를 1~1000자로 설명하세요.")
    prompt = ("모바일 앱 QA 테스트 목표를 한국어로 3개 제안하세요. 게스트 환경에서 안전한 화면 탐색과 "
              "입력 검증만 제안하고 구매, 계정 변경, 데이터 삭제는 금지합니다. "
              "각 목표는 관찰 가능한 결과를 포함하는 한 문장입니다. 앱 설명: " + description)
    request = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=json.dumps({"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {
            "responseMimeType": "application/json", "responseJsonSchema": {"type": "array", "items": {"type": "string"}}}}).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": key})
    context = None
    if getattr(sys, "frozen", False):
        import certifi
        context = ssl.create_default_context(cafile=certifi.where())
    try:
        with urllib.request.urlopen(request, timeout=45, context=context) as response:
            result = json.load(response)
        parts = result["candidates"][0]["content"]["parts"]
        goals = json.loads("".join(part.get("text", "") for part in parts if not part.get("thought")))
        if not isinstance(goals, list) or not all(isinstance(goal, str) for goal in goals):
            raise ValueError("Invalid suggestions")
        return [goal[:2000] for goal in goals[:5] if goal.strip()]
    except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
        raise RuntimeError("Gemini 시나리오 제안 오류") from error


def export_run(directory, report, output):
    if report.get("status") in {"running", "idle"}:
        raise ValueError("실행 완료 후 내보낼 수 있습니다.")
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("report.json", json.dumps(report, ensure_ascii=False, indent=2))
        for path in sorted(directory.iterdir()):
            if path.is_file() and not path.is_symlink() and re.fullmatch(r"crash\.log|step-\d{3}(?:-retry)?\.png", path.name):
                archive.write(path, path.name)


def import_run(root, source):
    """Import an exported, completed local run without overwriting existing data."""
    root.mkdir(parents=True, exist_ok=True)
    with ZipFile(source) as archive:
        entries = archive.infolist()
        if len(entries) > 202 or sum(entry.file_size for entry in entries) > 256 * 1024 * 1024:
            raise ValueError("보고서 ZIP이 너무 큽니다.")
        names = [entry.filename for entry in entries]
        if len(names) != len(set(names)) or any(not re.fullmatch(r"report\.json|crash\.log|step-\d{3}(?:-retry)?\.png", name) for name in names):
            raise ValueError("Ghost User 결과 ZIP 형식이 아닙니다.")
        if "report.json" not in names:
            raise ValueError("보고서 JSON이 없습니다.")
        report = validate_report(json.loads(archive.read("report.json")))
        if report["status"] == "running":
            raise ValueError("완료된 Ghost User 보고서를 선택하세요.")
        run_id = uuid.uuid4().hex
        report["imported_from"] = report.get("id")
        report["id"] = run_id
        with tempfile.TemporaryDirectory(dir=root) as temporary:
            directory = Path(temporary)
            for name in names:
                if name != "report.json":
                    (directory / name).write_bytes(archive.read(name))
            (directory / "report.json").write_text(json.dumps(report, ensure_ascii=False))
            directory.rename(root / run_id)
        return report
