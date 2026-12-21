"""Scoped emulator configuration. Every setting is restored before a run ends."""
from contextlib import contextmanager
import re
import time


def read_setting(android, namespace, key):
    return android.call("shell", "settings", "get", namespace, key).decode().strip()


@contextmanager
def environment(android, profile, publish):
    if profile == "normal":
        yield
        return
    restore = []
    original = {}
    try:
        if profile == "compact":
            size = android.call("shell", "wm", "size").decode()
            physical = re.search(r"Physical size: (\d+)x(\d+)", size)
            override = re.search(r"Override size: (\d+x\d+)", size)
            if not physical:
                raise RuntimeError("에뮬레이터 화면 크기를 확인할 수 없습니다.")
            original["size"] = override.group(1) if override else "reset"
            width, height = map(int, physical.groups())
            target = f"{round(width * 0.70)}x{round(height * 0.70)}"
            restore.append(("shell", "wm", "size", original["size"]))
            android.call("shell", "wm", "size", target)
        elif profile == "large_text":
            original["font_scale"] = read_setting(android, "system", "font_scale")
            if original["font_scale"] == "null":
                restore.append(("shell", "settings", "delete", "system", "font_scale"))
            else:
                if not re.fullmatch(r"\d+(?:\.\d+)?", original["font_scale"]):
                    raise RuntimeError("기존 글자 크기 설정을 확인할 수 없습니다.")
                restore.append(("shell", "settings", "put", "system", "font_scale", original["font_scale"]))
            android.call("shell", "settings", "put", "system", "font_scale", "1.35")
        elif profile == "offline":
            original["wifi"] = read_setting(android, "global", "wifi_on")
            original["mobile"] = read_setting(android, "global", "mobile_data")
            if any(value not in {"0", "1"} for value in original.values()):
                raise RuntimeError("기존 네트워크 설정을 확인할 수 없습니다.")
            for service, setting in (("wifi", "wifi"), ("data", "mobile")):
                restore.append(("shell", "svc", service, "enable" if original[setting] == "1" else "disable"))
                android.call("shell", "svc", service, "disable")
        else:
            raise ValueError("지원하지 않는 에뮬레이터 환경입니다.")
        publish({"type": "environment", "phase": "applied", "profile": profile,
                 "message": f"{profile} 테스트 환경 적용", "original": original})
        time.sleep(1)
        yield
    finally:
        outcomes = []
        for command in reversed(restore):
            try:
                android.call(*command)
                outcomes.append(True)
            except Exception:
                outcomes.append(False)
        if restore:
            publish({"type": "environment", "phase": "restored", "profile": profile,
                     "restored": all(outcomes), "message": "에뮬레이터 환경 복원 " + ("완료" if all(outcomes) else "실패")})
            if not all(outcomes):
                raise RuntimeError("에뮬레이터 환경 복원에 실패했습니다.")
