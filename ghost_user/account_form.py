"""Local PickWise account-form test using synthetic credentials and a Mailpit inbox.

The runner is deliberately scoped to PickWise and a loopback test mail server.
No password, verification code or authentication token is written to a report.
"""
from __future__ import annotations

import argparse
import json
import re
import secrets
import time
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from .credentials import load_credentials
from .device_lease import DeviceLease
from .engine import Android, Config, SERIAL, choose_gemini, devices, parse_screen
from threading import Event

PACKAGE = "kr.appsolute.pickwise"
MAIL = "http://127.0.0.1:18025"
BACKEND = "http://127.0.0.1:8080"
SAFE_TEXT = re.compile(r"[A-Za-z0-9@._-]{1,100}")


def get_json(url):
    with urllib.request.urlopen(url, timeout=5) as response:
        return json.load(response)


class FormTest:
    def __init__(self, serial, output):
        self.config = Config(serial, PACKAGE, "gemini", "curious", 1, "form")
        self.android = Android(self.config)
        self.output = output
        self.results = []
        self.email = "ghostqa" + secrets.token_hex(3) + "@example.test"
        self.password = "Qa" + secrets.token_hex(5)
        self.nickname = "GhostQA"
        self.started = time.monotonic()
        output.mkdir(parents=True, exist_ok=True)

    def xml(self):
        path = "/sdcard/ghost-auth-form.xml"
        for attempt in range(3):
            try:
                data = self.android.call("exec-out", f"rm -f {path} && uiautomator dump {path} >/dev/null && cat {path}", timeout=25)
                if not data.lstrip().startswith(b"<?xml"):
                    raise ValueError("invalid xml")
                root = ET.fromstring(data)
                nodes = [node.attrib for node in root.iter("node") if node.attrib.get("package") == PACKAGE]
                if nodes:
                    return data, nodes
            except (ValueError, ET.ParseError, RuntimeError):
                time.sleep(0.8 * (attempt + 1))
        raise RuntimeError("대상 앱의 폼 UI 트리를 수집하지 못했습니다.")

    @staticmethod
    def labels(nodes):
        return [str(node.get("text") or node.get("content-desc") or node.get("hint") or "")
                for node in nodes if node.get("password") != "true"]

    @staticmethod
    def center(node):
        numbers = list(map(int, re.findall(r"\d+", node.get("bounds", ""))))
        if len(numbers) != 4:
            raise RuntimeError("입력 요소 위치를 찾지 못했습니다.")
        return str((numbers[0] + numbers[2])//2), str((numbers[1] + numbers[3])//2)

    def fields(self, nodes):
        return sorted([node for node in nodes if "EditText" in node.get("class", "")],
                      key=lambda node: int(self.center(node)[1]))

    def tap(self, label, scroll=False):
        for _ in range(4 if scroll else 1):
            _, nodes = self.xml()
            match = next((node for node in nodes if node.get("clickable") == "true"
                          and label == (node.get("text") or node.get("content-desc") or "")), None)
            if match:
                self.android.call("shell", "input", "tap", *self.center(match))
                time.sleep(0.6)
                return
            if scroll:
                self.android.call("shell", "input", "swipe", "540", "1750", "540", "700", "350")
                time.sleep(0.5)
        raise RuntimeError(f"버튼을 찾지 못했습니다: {label}")

    def hide_keyboard(self):
        info = self.android.call("shell", "dumpsys", "input_method").decode(errors="replace")
        if re.search(r"mInputShown=true|mIsInputViewShown=true", info):
            self.android.call("shell", "input", "keyevent", "4")
            time.sleep(0.45)

    def fill(self, index, value, previous=""):
        if not SAFE_TEXT.fullmatch(value):
            raise ValueError("합성 테스트 문자열 형식 오류")
        _, nodes = self.xml()
        fields = self.fields(nodes)
        if index >= len(fields):
            raise RuntimeError(f"입력 필드를 찾지 못했습니다: {index+1}")
        field = fields[index]
        self.android.call("shell", "input", "tap", *self.center(field))
        time.sleep(0.65)
        if previous:
            self.android.call("shell", "input", "keyevent", "123")
            self.android.call("shell", "input", "keyevent", *("67" for _ in previous))
        for offset in range(0, len(value), 8):
            self.android.call("shell", "input", "text", value[offset:offset+8])
            time.sleep(0.2)
        self.hide_keyboard()
        time.sleep(0.4)

    def wait_for(self, *texts, timeout=28):
        until = time.monotonic() + timeout
        while time.monotonic() < until:
            xml, nodes = self.xml()
            combined = "\n".join(self.labels(nodes))
            if all(text in combined for text in texts):
                return xml
            time.sleep(0.8)
        raise RuntimeError("기대한 화면 상태가 표시되지 않았습니다: " + ", ".join(texts))

    def wait_for_auth_rejected(self, timeout=28):
        until = time.monotonic() + timeout
        while time.monotonic() < until:
            _, nodes = self.xml()
            combined = "\n".join(self.labels(nodes))
            if ("이메일 또는 비밀번호를 확인해주세요." in combined
                    or "로그인 정보가 올바르지 않거나 만료됐어요." in combined):
                return
            time.sleep(0.8)
        raise RuntimeError("미등록 계정의 인증 거부 메시지를 확인하지 못했습니다.")

    def record(self, name, expected, xml=None, ai=False):
        number = len(self.results)+1
        png = self.android.call("exec-out", "screencap", "-p")
        filename = f"case-{number:02}.png"
        (self.output/filename).write_bytes(png)
        result = {"name": name, "expected": expected, "passed": True, "screenshot": filename}
        if ai and xml is not None:
            try:
                decision = choose_gemini(parse_screen(png, xml, PACKAGE, scan_pixels=True), self.config, set(), [], audit_only=True, stop=Event())
                result["ai_review"] = decision.outcome
                result["ai_suspicions"] = [observation.title for observation in decision.observations]
            except RuntimeError:
                result["ai_review"] = "Gemini 검토 호출 실패"
        self.results.append(result)
        self.save("running")
        print("PASS:", name, flush=True)

    def save(self, status, error=None):
        contents = {"status": status, "package": PACKAGE, "serial": self.config.serial,
                    "duration_seconds": round(time.monotonic() - self.started, 2),
                    "cases": self.results}
        if error: contents["error"] = error
        (self.output/"auth-form-report.json").write_text(json.dumps(contents, ensure_ascii=False, indent=2))

    def mail_code(self, timeout=35):
        until = time.monotonic() + timeout
        while time.monotonic() < until:
            messages = get_json(MAIL+"/api/v1/messages").get("messages", [])
            for message in messages:
                recipients = message.get("To", [])
                if not any(recipient.get("Address", "").lower() == self.email.lower() for recipient in recipients):
                    continue
                full = get_json(MAIL+"/api/v1/message/"+message["ID"])
                content = full.get("Text", "") or full.get("HTML", "")
                match = re.search(r"(?<![A-Za-z0-9_-])([A-Za-z0-9_-]{43})(?![A-Za-z0-9_-])", content)
                if match: return match.group(1)
            time.sleep(1)
        raise RuntimeError("로컬 Mailpit에서 가입 확인 코드를 받지 못했습니다.")

    def run(self, resume_signup=False):
        if resume_signup:
            existing = json.loads((self.output/"auth-form-report.json").read_text())
            self.results = existing["cases"]
            self.started -= existing.get("duration_seconds", 0)
            self.wait_for_auth_rejected()
            self.record("존재하지 않는 계정 로그인", "인증 실패 메시지 표시")
        else:
            _, nodes = self.xml()
            if len(self.fields(nodes)) != 2 or not any("로그인" == value for value in self.labels(nodes)):
                raise RuntimeError("테스트 기기를 빈 로그인 화면으로 이동해주세요.")
            self.tap("로그인")
            xml = self.wait_for("이메일 주소를 확인해주세요.", "비밀번호를 8자 이상 입력해주세요.")
            self.record("빈 로그인 제출", "이메일·비밀번호 필수 검증 메시지", xml, ai=True)
            self.fill(0, "invalid")
            self.fill(1, "abc")
            self.tap("로그인")
            self.wait_for("이메일 주소를 확인해주세요.", "비밀번호를 8자 이상 입력해주세요.")
            self.record("잘못된 이메일·짧은 비밀번호", "폼 입력 검증")
            self.fill(0, self.email, previous="invalid")
            self.fill(1, self.password, previous="abc")
            self.tap("로그인")
            self.wait_for_auth_rejected()
            self.record("존재하지 않는 계정 로그인", "인증 실패 메시지 표시")
        self.tap("회원가입", scroll=True)
        self.wait_for("회원가입")
        self.fill(0, self.nickname)
        self.fill(1, self.email)
        self.fill(2, self.password)
        self.fill(3, "Mismatch123")
        self.tap("이메일 확인 코드 받기", scroll=True)
        self.wait_for("비밀번호가 일치하지 않아요.")
        self.record("비밀번호 확인 불일치", "비밀번호 불일치 검증")

        # Return to top so each input field is discovered again, rather than reusing moved coordinates.
        self.android.call("shell", "input", "swipe", "540", "750", "540", "1750", "400")
        time.sleep(0.5)
        self.fill(3, self.password, previous="Mismatch123")
        self.tap("이메일 확인 코드 받기", scroll=True)
        self.wait_for("가입하기")
        code = self.mail_code()
        self.record("가입 확인 메일", "로컬 Mailpit에 확인 메일 수신")
        self.fill(4, code)
        self.tap("가입하기", scroll=True)
        self.wait_for("홈", "마이", timeout=40)
        self.tap("마이\nTab 4 of 4")
        self.wait_for(self.nickname, timeout=30)
        self.record("실제 회원가입 및 인증", "합성 계정으로 회원가입하고 마이페이지에서 이름 확인")
        self.logout()
        self.record("가입 계정 로그아웃", "게스트 또는 로그인 화면으로 복귀")
        _, nodes = self.xml()
        if len(self.fields(nodes)) != 2:
            self.tap("로그인 · 회원가입")
        self.fill(0, self.email)
        self.fill(1, self.password)
        self.tap("로그인")
        self.wait_for("홈", "마이", timeout=40)
        self.tap("마이\nTab 4 of 4")
        self.wait_for(self.nickname, timeout=30)
        self.record("가입 계정 정상 재로그인", "합성 계정으로 로그인 성공")
        self.logout()
        self.record("테스트 세션 정리", "합성 계정 로그아웃 완료")
        self.save("completed")

    def logout(self):
        self.tap("계정 설정", scroll=True)
        self.tap("로그아웃", scroll=True)
        self.tap("로그아웃")
        # A successful logout returns to the guest profile or login page.
        until = time.monotonic() + 25
        while time.monotonic() < until:
            _, nodes = self.xml()
            labels = "\n".join(self.labels(nodes))
            if "게스트" in labels or len(self.fields(nodes)) == 2:
                return
            time.sleep(1)
        raise RuntimeError("로그아웃 뒤 게스트 화면을 확인하지 못했습니다.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--serial", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--resume-signup", action="store_true")
    args = parser.parse_args()
    if not SERIAL.fullmatch(args.serial) or args.serial not in devices():
        parser.error("연결된 테스트 Android 에뮬레이터만 지원합니다.")
    if get_json(BACKEND+"/health").get("status") != "UP":
        raise RuntimeError("로컬 테스트 백엔드가 실행 중이지 않습니다.")
    get_json(MAIL+"/api/v1/messages")
    import os
    if not os.getenv("GEMINI_API_KEY"):
        credential = load_credentials()
        if credential:
            os.environ["GEMINI_API_KEY"], os.environ["GEMINI_MODEL"] = credential
    lease = DeviceLease(args.serial)
    runner = FormTest(args.serial, args.output)
    try:
        runner.run(args.resume_signup)
    except Exception as error:
        runner.save("failed", str(error))
        print("FAIL:", str(error), flush=True)
        return 1
    finally:
        lease.release()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
