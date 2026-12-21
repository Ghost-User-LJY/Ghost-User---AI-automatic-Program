"""Local installation, diagnostic and export operations."""
import json
import re
import ssl
import subprocess
import sys
import tempfile
import uuid
import urllib.error
import urllib.request
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from .engine import PACKAGE, adb, adb_path, devices


def emulator_path():
    path = Path(adb_path()).resolve().parent.parent / "emulator" / "emulator"
    if not path.is_file():
        raise ValueError("Android SDK Manager에서 Android Emulator를 설치하세요.")
    return path


def available_avds():
    result = subprocess.run([str(emulator_path()), "-list-avds"], capture_output=True, text=True, timeout=15, check=True)
    return [line.strip() for line in result.stdout.splitlines() if re.fullmatch(r"[A-Za-z0-9_.-]+", line.strip())]


def start_avd(name):
    if name not in available_avds():
        raise ValueError("설치된 Android 가상 기기를 선택하세요.")
    subprocess.Popen([str(emulator_path()), "-avd", name, "-no-snapshot-save"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def package_installed(serial, package):
    if serial not in devices() or not PACKAGE.fullmatch(package):
        raise ValueError("에뮬레이터와 패키지 이름을 확인하세요.")
    installed = adb("shell", "pm", "list", "packages", package, serial=serial).decode(errors="replace")
    return f"package:{package}" in installed.splitlines()


def inspect_apk(path):
    sdk = Path(adb_path()).resolve().parent.parent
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
        report = json.loads(archive.read("report.json"))
        if not isinstance(report, dict) or report.get("status") not in {"completed", "failed", "stopped", "interrupted", "inconclusive"} or not isinstance(report.get("events"), list) or not isinstance(report.get("config"), dict) or any(not isinstance(event, dict) for event in report["events"]):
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
