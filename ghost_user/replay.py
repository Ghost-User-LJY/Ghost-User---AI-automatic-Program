"""Replay recorded semantic actions and verify each resulting screen."""
from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from threading import Event
from typing import Callable

from .engine import Action, Android, Config, SCENARIOS, Screen, choose_gemini, describes_success, search_checks
from .reports import finding_key


class ReplayMismatch(RuntimeError):
    pass


def recorded_actions(report: dict, finding_index: int | None = None) -> list[dict]:
    events = report.get("events", [])
    if finding_index is not None:
        findings = [event for event in events if event.get("type") == "finding"]
        if type(finding_index) is not int or not 0 <= finding_index < len(findings):
            raise ValueError("재현할 결함이 올바르지 않습니다.")
        actions = findings[finding_index].get("reproduction", [])
    else:
        actions = [event for event in events if event.get("type") == "step" and event.get("kind") != "stop"]
    if not actions:
        raise ValueError("재현할 행동 기록이 없습니다.")
    return actions


def resolve_action(screen: Screen, recorded: dict) -> Action:
    kind = recorded.get("kind")
    if kind == "back":
        return Action("back", expected=recorded.get("expected", ""))
    if kind not in {"tap", "double_tap", "scroll", "scroll_up", "search"}:
        raise ReplayMismatch("지원하지 않는 기록 행동입니다.")
    target = recorded.get("target")
    if not isinstance(target, dict):
        raise ReplayMismatch("기록된 UI 요소 정보가 없습니다.")
    element_kind = "scroll" if kind == "scroll_up" else "tap" if kind == "double_tap" else kind
    label = target.get("label")
    matches = [element for element in screen.elements if element.kind == element_kind and element.label == label]
    if not matches:
        raise ReplayMismatch(f"기록된 UI 요소를 찾지 못했습니다: {label}")
    if len(matches) == 1:
        chosen = matches[0]
    elif recorded.get("screen") == screen.signature:
        chosen = next((element for element in matches if element.id == target.get("id")), None)
        if chosen is None:
            raise ReplayMismatch(f"기록된 UI 요소를 구별할 수 없습니다: {label}")
    else:
        # Generic labels often belong to several products. Never guess when the recorded screen differs.
        raise ReplayMismatch(f"동일한 레이블이 여러 개입니다: {label}")
    return Action(kind, chosen.id, str(recorded.get("reason", "")),
                  str(recorded.get("text", "")), str(recorded.get("expected", "")))


def replay(config: Config, directory: Path, stop: Event, publish: Callable[[dict], None],
           source: dict, finding_index: int | None = None, android: Android | None = None):
    android = android or Android(config)
    actions = recorded_actions(source, finding_index)
    baseline = set(android.crashes())
    source_findings = [event for event in source.get("events", []) if event.get("type") == "finding"]
    expected_findings = ([source_findings[finding_index]] if finding_index is not None else source_findings)
    expected_keys = {finding_key(event) for event in expected_findings}
    repeated = set()
    repeated_behaviors = set()
    history = []
    android.launch()
    if not android.foreground():
        raise ReplayMismatch("대상 앱이 열리지 않았습니다.")
    screen = android.capture()
    (directory / "step-001.png").write_bytes(screen.png)
    attempted = set()
    completed_checks = set()
    for number, recorded in enumerate(actions, 1):
        if stop.is_set():
            break
        if not android.foreground():
            raise ReplayMismatch("재현 도중 대상 앱을 벗어났습니다.")
        action = resolve_action(screen, recorded)
        target = next((element for element in screen.elements if element.id == action.element), None)
        event = {"type": "step", "number": number, "screenshot": f"step-{number:03}.png",
                 "screen": screen.signature, "width": screen.width, "height": screen.height,
                 "target": asdict(target) if target else None,
                 **asdict(action)}
        publish(event)
        history.append(event)
        android.act(screen, action)
        stop.wait(0.65 if config.quality == "fast" else 1.5)
        crashes = {key: value for key, value in android.crashes().items() if key not in baseline}
        if crashes:
            evidence = "\n".join(crashes.values())
            (directory / "crash.log").write_text(evidence)
            finding = {"type": "finding", "status": "confirmed", "category": "crash",
                       "title": "Android 앱 충돌", "message": "재현 중 새로운 FATAL EXCEPTION",
                       "step": number, "screenshot": event["screenshot"], "log": "crash.log",
                       "reproduction": history.copy()}
            publish(finding)
            repeated.add(finding_key(finding))
            break
        if not android.foreground():
            raise ReplayMismatch("재현 도중 대상 앱을 벗어났습니다.")
        after = android.capture()
        filename = f"step-{number+1:03}.png"
        (directory / filename).write_bytes(after.png)
        if config.mode == "gemini":
            decision = choose_gemini(after, config, attempted, history, screen, True, stop,
                                     reference_findings=expected_findings)
            completed_checks.update(decision.completed_checks)
            if SCENARIOS[config.scenario].auto_search_checks:
                completed_checks.update(search_checks(after, screen, history, config.scenario))
            publish({"type": "review", "number": number + 1, "after_step": number,
                     "screenshot": filename, "before_screenshot": event["screenshot"],
                     "screen": after.signature, "outcome": decision.outcome,
                     "message": decision.outcome, "completed_checks": sorted(completed_checks)})
            for observation in decision.observations:
                if describes_success(observation):
                    continue
                finding = {"type": "finding", "status": "suspected", **asdict(observation),
                           "step": number, "message": observation.actual, "screenshot": filename,
                           "before_screenshot": event["screenshot"], "width": after.width,
                           "height": after.height, "reproduction": history.copy()}
                key = finding_key(finding)
                if key not in repeated:
                    publish(finding)
                    repeated.add(key)
        for finding in expected_findings:
            if finding.get("category") != "functional" or finding.get("step") != number:
                continue
            original_after = next((event for event in source.get("events", [])
                                   if event.get("type") == "review" and event.get("after_step") == number), None)
            if (original_after and original_after.get("screen") == recorded.get("screen")
                    and after.signature == screen.signature):
                repeated_behaviors.add(finding_key(finding))
        screen = after
    publish({"type": "replay_result", "source": source.get("id"), "actions_replayed": len(history),
             "requested": len(actions), "observed_again": sorted(repeated & expected_keys),
             "same_unchanged_screen": sorted(repeated_behaviors),
             "not_observed": sorted(expected_keys - repeated - repeated_behaviors),
             "status": "matched" if repeated & expected_keys else "behavior_repeated" if repeated_behaviors else "not_observed" if expected_keys else "completed",
             "message": "기록된 동작을 재실행했습니다."})
