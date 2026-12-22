from __future__ import annotations

import argparse
import json
import hashlib
import shlex
import mimetypes
import os
import re
import signal
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from dataclasses import replace
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit, unquote
from zipfile import BadZipFile

from .device_lease import DeviceLease
from .credentials import KeychainError, forget_credentials, load_credentials, save_credentials
from .engine import Android, DEFAULT_GEMINI_MODEL, Config, adb, adb_path, checkpoints_for, devices, explore
from .environments import environment
from .replay import ReplayMismatch, recorded_actions, replay
from .reports import aggregate_findings, compare_reports, html_report, issue_draft, read_report, select_baseline, summary
from .product import available_avds, export_run, import_run, inspect_apk, package_installed, start_avd, suggest_goals, test_gemini

ROOT = Path(__file__).resolve().parent.parent
DATA = (Path(os.environ.get("GHOST_USER_DATA_DIR", Path.home() / "Library/Application Support/Ghost User"))
        if getattr(sys, "frozen", False) else ROOT)
RUNS = DATA / "runs"
WEB = ROOT / "dashboard/build/web"


class Session:
    def __init__(self, runs: Path = RUNS):
        self.runs = runs
        self.lock = threading.RLock()
        self.report = {"status": "idle", "events": []}
        self.active = {}
        self.reports = {}
        self.previews = {}
        self.credentials_persisted = False
        self.credentials_error = None
        previous = self.history()
        if previous:
            self.report = self.get(previous[0]["id"])

    def restore_credentials(self):
        if os.getenv("GEMINI_API_KEY"):
            return
        try:
            credential = load_credentials()
            if credential is not None:
                os.environ["GEMINI_API_KEY"], os.environ["GEMINI_MODEL"] = credential
                self.credentials_persisted = True
        except KeychainError as error:
            self.credentials_error = str(error)

    def credential_status(self):
        with self.lock:
            return {"configured": bool(os.getenv("GEMINI_API_KEY")),
                    "model": os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL),
                    "persisted": self.credentials_persisted,
                    "storage_error": self.credentials_error}

    def snapshot(self):
        with self.lock:
            return json.loads(json.dumps(self.report))

    def get(self, run_id):
        if not isinstance(run_id, str) or not re.fullmatch(r"[a-f0-9]{32}", run_id):
            raise ValueError("올바르지 않은 실행 ID입니다.")
        with self.lock:
            if run_id in self.reports:
                return json.loads(json.dumps(self.reports[run_id]))
            report = read_report(self.runs, run_id)
            if report.get("status") == "running":
                report["status"] = "interrupted"
            return report

    def history(self):
        with self.lock:
            rows = []
            for directory in self.runs.glob("*"):
                if not re.fullmatch(r"[a-f0-9]{32}", directory.name):
                    continue
                try:
                    rows.append(summary(self.get(directory.name)))
                except (ValueError, OSError):
                    continue
            return sorted(rows, key=lambda row: row.get("started_at") or "", reverse=True)

    def projects(self):
        path = self.runs.parent / "projects.json"
        with self.lock:
            return json.loads(path.read_text()) if path.is_file() else []

    def save_project(self, config):
        if not config.project:
            raise ValueError("프로젝트 이름을 입력하세요.")
        with self.lock:
            entries = self.projects()
            entry = {key: value for key, value in config.__dict__.items() if key != "serial"}
            entries = [item for item in entries if item["project"] != config.project]
            entries.append(entry)
            path = self.runs.parent / "projects.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(".tmp")
            temporary.write_text(json.dumps(entries, ensure_ascii=False, indent=2))
            temporary.replace(path)
            return entries

    def triage(self, run_id, index, verdict, severity):
        if verdict not in {"confirmed", "false_positive", "unreviewed"} or severity not in {"low", "medium", "high", "critical"}:
            raise ValueError("판정과 심각도를 확인하세요.")
        with self.lock:
            report = self.get(run_id)
            if report.get("status") == "running":
                raise ValueError("테스트 종료 후 결함을 검토하세요.")
            findings = [event for event in report.get("events", []) if event.get("type") == "finding"]
            if type(index) is not int or not 0 <= index < len(findings):
                raise ValueError("결함을 선택하세요.")
            findings[index]["triage"] = {"verdict": verdict, "severity": severity}
            self.save(self.runs / run_id, report)
            self.reports[run_id] = report
            if self.report.get("id") == run_id:
                self.report = report
            return report

    def start(self, config: Config):
        return self.start_many([config])[0]

    def _all_reports(self):
        return [self.get(item["id"]) for item in self.history()]

    def compare(self, base_id, current_id):
        return compare_reports(self.get(base_id), self.get(current_id), self._all_reports())

    def set_baseline(self, run_id, base_id):
        with self.lock:
            current, base = self.get(run_id), self.get(base_id)
            if run_id == base_id or current.get("status") != "completed" or base.get("status") != "completed":
                raise ValueError("서로 다른 완료 테스트를 선택하세요.")
            current["regression"] = compare_reports(base, current, self._all_reports())
            self.save(self.runs / run_id, current)
            self.reports[run_id] = current
            if self.report.get("id") == run_id:
                self.report = current
            return current["regression"]

    def start_many(self, configs, source=None, finding_index=None, regression_current_id=None):
        if not configs or len(configs) > 4:
            raise ValueError("한 번에 최대 4개 에뮬레이터를 선택하세요.")
        with self.lock:
            serials = [config.serial for config in configs]
            if len(serials) != len(set(serials)):
                raise ValueError("같은 에뮬레이터를 중복 선택할 수 없습니다.")
            connected = devices()
            if any(serial not in connected for serial in serials):
                raise ValueError("연결된 에뮬레이터를 선택하세요.")
            if any(serial in self.active for serial in serials):
                raise ValueError("선택한 에뮬레이터에서 이미 테스트가 실행 중입니다.")
            batch = uuid.uuid4().hex if len(configs) > 1 else None
            leases = []
            try:
                for serial in serials:
                    leases.append(DeviceLease(serial))
            except Exception:
                for lease in leases:
                    lease.release()
                raise
            created = []
            for config, lease in zip(configs, leases):
                run_id = uuid.uuid4().hex
                directory = self.runs / run_id
                directory.mkdir(parents=True)
                stop = threading.Event()
                report = {"id": run_id, "status": "running", "config": config.__dict__,
                          "batch_id": batch, "replay_of": source.get("id") if source else None,
                          "replayed_finding_index": finding_index, "regression_current_id": regression_current_id,
                          "checkpoints": checkpoints_for(config),
                          "started_at": datetime.now(timezone.utc).isoformat(), "events": []}
                self.report = self.reports[run_id] = report
                self.active[config.serial] = (run_id, stop, lease)
                self.save(directory, report)
                created.append((config, directory, report, stop, lease))
            for config, directory, report, stop, lease in created:
                threading.Thread(target=self.run,
                                 args=(config, directory, report, stop, source, finding_index, lease),
                                 daemon=True).start()
            return json.loads(json.dumps([item[2] for item in created]))

    def stop_run(self, run_id=None):
        with self.lock:
            for active_id, stop, _ in self.active.values():
                if run_id is None or run_id == active_id:
                    stop.set()

    def _store_preview(self, screen):
        token = uuid.uuid4().hex
        with self.lock:
            now = time.monotonic()
            self.previews = {key: value for key, value in self.previews.items() if value[0] > now}
            if len(self.previews) >= 16:
                raise ValueError("미리보기 요청이 너무 많습니다. 잠시 후 다시 시도하세요.")
            self.previews[token] = (now + 180, screen.png)
        return {"id": token, "url": f"/api/privacy/preview/{token}.png", "width": screen.width, "height": screen.height}

    def preview(self, payload):
        config = Config.parse({**payload, "mode": "local", "scenario": "general",
                               "persona": "curious", "max_steps": 1})
        lease = DeviceLease(config.serial)
        try:
            android = Android(config)
            with environment(android, config.profile, lambda _: None):
                android.launch()
                return self._store_preview(android.capture())
        finally:
            lease.release()

    def preview_image(self, token):
        with self.lock:
            value = self.previews.get(token)
            if value is None or value[0] <= time.monotonic():
                raise ValueError("미리보기가 만료되었습니다.")
            return value[1]

    @staticmethod
    def save(directory, report):
        temporary = directory / "report.tmp"
        temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2))
        temporary.replace(directory / "report.json")

    def run(self, config, directory, report, stop, source, finding_index, lease):
        began = time.monotonic()

        def publish(event):
            with self.lock:
                report["events"].append(event)
                self.save(directory, report)

        android = Android(config)
        try:
            metadata = android.call("shell", "dumpsys", "package", config.package).decode(errors="replace")
            build = {}
            for key in ("versionName", "versionCode", "lastUpdateTime"):
                match = re.search(r"\b" + key + r"=([^\n]+)", metadata)
                if match:
                    build[key] = match[1].strip()
            try:
                paths = [line.removeprefix("package:") for line in android.call("shell", "pm", "path", config.package).decode().splitlines()
                         if line.startswith("package:")]
                if paths:
                    output = android.call("shell", "sha256sum", *(shlex.quote(path) for path in paths), timeout=60).decode()
                    hashes = re.findall(r"^([a-fA-F0-9]{64})\s", output, re.MULTILINE)
                    if len(hashes) == len(paths):
                        build["apkDigest"] = hashlib.sha256("".join(sorted(hashes)).encode()).hexdigest()
            except (RuntimeError, OSError, UnicodeError):
                pass
            if config.build_label:
                build["label"] = config.build_label
            with self.lock:
                report["build"] = build
                self.save(directory, report)
            try:
                report["device"] = {"model": android.call("shell", "getprop", "ro.product.model").decode().strip(),
                                    "android": android.call("shell", "getprop", "ro.build.version.release").decode().strip(),
                                    "size": android.call("shell", "wm", "size").decode().strip(),
                                    "density": android.call("shell", "wm", "density").decode().strip()}
            except (RuntimeError, OSError, UnicodeError):
                pass
            with environment(android, config.profile, publish):
                if source:
                    replay(config, directory, stop, publish, source, finding_index, android)
                else:
                    explore(config, directory, stop, publish, android)
            status = "stopped" if stop.is_set() else "completed"
            if not stop.is_set():
                try:
                    memory = android.call("shell", "dumpsys", "meminfo", config.package).decode(errors="replace")
                    match = re.search(r"TOTAL PSS:\s*(\d+)", memory)
                    if match:
                        publish({"type": "performance", "pss_kb": int(match[1]), "message": "테스트 종료 시점 앱 PSS 메모리"})
                except (RuntimeError, OSError):
                    pass
        except ReplayMismatch as error:
            publish({"type": "notice", "message": str(error)})
            status = "inconclusive"
        except Exception as error:
            publish({"type": "error", "message": str(error)})
            status = "failed"
        finally:
            with self.lock:
                report["status"] = status
                report["finished_at"] = datetime.now(timezone.utc).isoformat()
                report["duration_ms"] = round((time.monotonic() - began) * 1000)
                self.active.pop(config.serial, None)
                lease.release()
                self.save(directory, report)
                if status == "completed" and not report.get("replay_of"):
                    try:
                        reports = self._all_reports()
                        base = select_baseline(report, reports)
                        report["regression"] = compare_reports(base, report, reports) if base else {
                            "base_id": None, "comparable": False, "warnings": ["같은 조건의 이전 완료 테스트가 없습니다."], "counts": {}}
                        self.save(directory, report)
                    except (ValueError, OSError, TypeError) as error:
                        report["regression"] = {"base_id": None, "comparable": False, "warnings": ["자동 비교를 완료하지 못했습니다."], "counts": {}}
                        self.save(directory, report)
                if status == "completed" and report.get("regression_current_id"):
                    try:
                        current = self.get(report["regression_current_id"])
                        if current.get("regression", {}).get("base_id") == report.get("replay_of"):
                            self.set_baseline(current["id"], report["replay_of"])
                    except (ValueError, OSError, TypeError):
                        pass


SESSION = Session()


class Handler(BaseHTTPRequestHandler):
    def send_data(self, raw: bytes, content_type: str, status=200, attachment=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if attachment:
            self.send_header("Content-Disposition", f'attachment; filename="{attachment}"')
        self.end_headers()
        self.wfile.write(raw)

    def json(self, data, status=200):
        self.send_data(json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8", status)

    def do_GET(self):
        parsed = urlsplit(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        try:
            if path == "/api/health":
                try:
                    adb_path()
                    adb_available = True
                except RuntimeError:
                    adb_available = False
                with SESSION.lock:
                    return self.json({"service": "ghost-user", "active_runs": len(SESSION.active),
                                      "adb_available": adb_available})
            if path == "/api/status":
                return self.json(SESSION.snapshot())
            if path == "/api/devices":
                return self.json({"devices": devices()})
            if path == "/api/runs":
                return self.json({"runs": SESSION.history()})
            if path == "/api/projects":
                return self.json({"projects": SESSION.projects()})
            if path == "/api/findings":
                return self.json({"findings": aggregate_findings(SESSION.get(row["id"]) for row in SESSION.history())})
            if path == "/api/avds":
                return self.json({"avds": available_avds()})
            if match := re.fullmatch(r"/api/privacy/preview/([a-f0-9]{32})\.png", path):
                return self.send_data(SESSION.preview_image(match[1]), "image/png")
            if path == "/api/report/html":
                return self.send_data(html_report(SESSION.get(query.get("id", [""])[0])), "text/html; charset=utf-8", attachment="ghost-user-report.html")
            if path == "/api/state":
                run_id = query.get("id", [None])[0]
                report = SESSION.get(run_id) if run_id else SESSION.snapshot()
                return self.json({"report": report, "runs": SESSION.history(),
                                  "gemini": SESSION.credential_status()})
            if path == "/api/compare":
                return self.json(SESSION.compare(query.get("base", [""])[0], query.get("current", [""])[0]))
            if path == "/api/issue":
                run = SESSION.get(query.get("run", [""])[0])
                return self.json({"markdown": issue_draft(run, int(query.get("finding", ["-1"])[0]))})
            if path == "/api/gemini":
                return self.json(SESSION.credential_status())
            if path == "/api/package":
                return self.json({"installed": package_installed(query.get("serial", [""])[0],
                                                                 query.get("package", [""])[0])})
            if path == "/api/export":
                run_id = query.get("id", [""])[0]
                report = SESSION.get(run_id)
                with tempfile.TemporaryFile() as archive:
                    export_run(SESSION.runs / run_id, report, archive)
                    size = archive.tell()
                    archive.seek(0)
                    self.send_response(200)
                    self.send_header("Content-Type", "application/zip")
                    self.send_header("Content-Disposition", f'attachment; filename="ghost-user-{run_id}.zip"')
                    self.send_header("Content-Length", str(size))
                    self.end_headers()
                    shutil.copyfileobj(archive, self.wfile)
                return
            if path == "/gemini":
                return self.send_data((ROOT / "ghost_user/gemini_setup.html").read_bytes(),
                                      "text/html; charset=utf-8")
            if match := re.fullmatch(r"/runs/([a-f0-9]{32})/(report\.json|crash\.log|step-\d{3}(?:-retry)?\.png)", path):
                file = RUNS / match[1] / match[2]
            elif path.startswith("/api/") or path.startswith("/runs/"):
                return self.json({"error": "Not found"}, 404)
            else:
                file = (WEB / path.lstrip("/")).resolve()
                if not file.is_relative_to(WEB.resolve()):
                    return self.json({"error": "Not found"}, 404)
                if file.is_dir():
                    file /= "index.html"
            if file.is_file():
                if path.startswith("/runs/") and file.suffix == ".png" and query.get("download") == ["1"]:
                    return self.send_data(file.read_bytes(), "image/png", attachment=file.name)
                return self.send_data(file.read_bytes(), mimetypes.guess_type(file)[0] or "application/octet-stream")
            return self.json({"error": "파일을 찾을 수 없습니다. Flutter web 빌드를 확인하세요."}, 404)
        except ValueError as error:
            self.json({"error": str(error)}, 400)
        except (RuntimeError, OSError) as error:
            self.json({"error": str(error)}, 503)

    def do_POST(self):
        # Same-origin JSON requests only. The server is bound to loopback.
        origin = self.headers.get("Origin")
        if origin and urlsplit(origin).netloc != self.headers.get("Host"):
            return self.json({"error": "Invalid origin"}, 403)
        parsed = urlsplit(self.path)
        if parsed.path == "/api/import":
            try:
                length = int(self.headers.get("Content-Length", 0))
                if self.headers.get_content_type() != "application/zip" or not 0 < length <= 128 * 1024 * 1024:
                    raise ValueError("128MB 이하의 결과 ZIP을 선택하세요.")
                with tempfile.TemporaryFile() as archive:
                    remaining = length
                    while remaining:
                        chunk = self.rfile.read(min(remaining, 1024 * 1024))
                        if not chunk:
                            raise ValueError("ZIP 업로드가 중단되었습니다.")
                        archive.write(chunk)
                        remaining -= len(chunk)
                    archive.seek(0)
                    report = import_run(SESSION.runs, archive)
                return self.json(report, 201)
            except (ValueError, OSError, RuntimeError, BadZipFile) as error:
                return self.json({"error": str(error)}, 400)
        if parsed.path == "/api/apk/install":
            try:
                if self.headers.get_content_type() != "application/vnd.android.package-archive":
                    raise ValueError("APK 파일을 선택하세요.")
                serial = parse_qs(parsed.query).get("serial", [""])[0]
                if serial not in devices():
                    raise ValueError("연결된 에뮬레이터를 선택하세요.")
                length = int(self.headers.get("Content-Length", 0))
                if not 0 < length <= 512 * 1024 * 1024:
                    raise ValueError("APK 파일은 512MB 이하여야 합니다.")
                with tempfile.TemporaryDirectory() as folder:
                    apk = Path(folder) / "upload.apk"
                    with apk.open("wb") as output:
                        while length:
                            chunk = self.rfile.read(min(length, 1024 * 1024))
                            if not chunk:
                                raise ValueError("APK 전송이 중단되었습니다.")
                            output.write(chunk)
                            length -= len(chunk)
                    package = inspect_apk(apk)
                    lease = DeviceLease(serial)
                    try:
                        adb("install", "-r", str(apk), serial=serial, timeout=180)
                        if not package_installed(serial, package):
                            raise RuntimeError("APK 설치를 확인하지 못했습니다.")
                    finally:
                        lease.release()
                return self.json({"package": package, "installed": True})
            except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as error:
                return self.json({"error": str(error)}, 400)
        if self.headers.get_content_type() != "application/json":
            return self.json({"error": "Content-Type must be application/json"}, 415)
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 <= length <= 65536:
                raise ValueError("요청 크기가 너무 큽니다.")
            payload = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(payload, dict):
                raise ValueError("잘못된 요청입니다.")
            if self.path == "/api/gemini":
                key, model = payload.get("key"), payload.get("model")
                # API credentials are opaque and may contain punctuation (e.g. AQ. keys).
                # Validate only that the value can safely be sent as an HTTP header.
                if (not isinstance(key, str) or not 1 <= len(key) <= 2048
                        or not all(33 <= ord(character) <= 126 for character in key)):
                    raise ValueError("키 앞뒤 공백을 제거하고 API 키만 입력하세요.")
                if not isinstance(model, str) or not re.fullmatch(r"[a-zA-Z0-9._-]+", model):
                    raise ValueError("모델 이름을 확인하세요.")
                with SESSION.lock:
                    if SESSION.active:
                        raise ValueError("탐색이 끝난 후 키를 변경하세요.")
                    save_credentials(key, model)
                    os.environ["GEMINI_API_KEY"] = key
                    os.environ["GEMINI_MODEL"] = model
                    SESSION.credentials_persisted = True
                    SESSION.credentials_error = None
                return self.json(SESSION.credential_status())
            if self.path == "/api/gemini/forget":
                with SESSION.lock:
                    if SESSION.active:
                        raise ValueError("탐색이 끝난 후 키를 삭제하세요.")
                    forget_credentials()
                    os.environ.pop("GEMINI_API_KEY", None)
                    os.environ.pop("GEMINI_MODEL", None)
                    SESSION.credentials_persisted = False
                    SESSION.credentials_error = None
                return self.json(SESSION.credential_status())
            if self.path == "/api/gemini/test":
                return self.json(test_gemini(os.getenv("GEMINI_API_KEY"), os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)))
            if self.path == "/api/start":
                return self.json(SESSION.start(Config.parse(payload)), 202)
            if self.path == "/api/privacy/preview":
                return self.json(SESSION.preview(payload))
            if self.path == "/api/regression/baseline":
                return self.json(SESSION.set_baseline(payload.get("run_id"), payload.get("base_id")))
            if self.path == "/api/projects":
                return self.json({"projects": SESSION.save_project(Config.parse(payload))})
            if self.path == "/api/avds/start":
                start_avd(payload.get("name"))
                return self.json({"started": True}, 202)
            if self.path == "/api/suggestions":
                return self.json({"goals": suggest_goals(os.getenv("GEMINI_API_KEY"), os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL), payload.get("description"))})
            if self.path == "/api/findings/triage":
                return self.json(SESSION.triage(payload.get("run_id"), payload.get("index"), payload.get("verdict"), payload.get("severity")))
            if self.path == "/api/batch":
                configs = payload.get("configs")
                if not isinstance(configs, list) or any(not isinstance(item, dict) for item in configs):
                    raise ValueError("테스트 설정 목록을 확인하세요.")
                return self.json({"runs": SESSION.start_many([Config.parse(item) for item in configs])}, 202)
            if self.path == "/api/replay":
                source = SESSION.get(payload.get("run_id", ""))
                if source.get("status") in {"running", "idle"}:
                    raise ValueError("완료된 기록을 선택하세요.")
                finding_index = payload.get("finding_index")
                actions = recorded_actions(source, finding_index)
                original = source["config"]
                regression_current_id = payload.get("regression_current_id")
                if regression_current_id is not None:
                    current = SESSION.get(regression_current_id)
                    comparison = SESSION.compare(source["id"], current["id"])
                    if (not comparison["comparable"] or current.get("regression", {}).get("base_id") != source["id"]
                            or not any(item["finding_index"] == finding_index for item in comparison["not_observed"])):
                        raise ValueError("현재 빌드의 해결 후보 결함을 선택하세요.")
                    original = current["config"]
                raw = {**original, "serial": payload.get("serial", original.get("serial")),
                       "max_steps": len(actions), "profile": payload.get("profile", "normal"),
                       "build_label": original.get("build_label", "") if regression_current_id else payload.get("build_label", "")}
                if regression_current_id:
                    raw["profile"] = original.get("profile", "normal")
                config = Config.parse(raw)
                return self.json(SESSION.start_many([config], source, finding_index, regression_current_id)[0], 202)
            if self.path == "/api/stop":
                SESSION.stop_run(payload.get("id"))
                return self.json({"ok": True})
            return self.json({"error": "Not found"}, 404)
        except (ValueError, RuntimeError, OSError) as error:
            self.json({"error": str(error)}, 400)


def main():
    parser = argparse.ArgumentParser(description="Ghost User local server")
    parser.add_argument("--port", default=8765, type=int)
    options = parser.parse_args()
    SESSION.restore_credentials()
    server = ThreadingHTTPServer(("127.0.0.1", options.port), Handler)
    print(f"Ghost User: http://127.0.0.1:{options.port}", flush=True)

    def shutdown(_signal, _frame):
        SESSION.stop_run()
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, shutdown)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        SESSION.stop_run()
    finally:
        server.server_close()
        # Let running profiles restore their emulator settings before exiting.
        while True:
            with SESSION.lock:
                if not SESSION.active:
                    break
            time.sleep(0.2)


if __name__ == "__main__":
    main()
