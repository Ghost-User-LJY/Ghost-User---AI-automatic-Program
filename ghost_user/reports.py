"""Run reports, comparison and issue drafts shared by the server and CLI."""
from __future__ import annotations

import json
import re
import hashlib
from html import escape
from pathlib import Path


RUN_ID = re.compile(r"[a-f0-9]{32}")


def read_report(root: Path, run_id: str) -> dict:
    if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id):
        raise ValueError("올바르지 않은 실행 ID입니다.")
    path = root / run_id / "report.json"
    if not path.is_file():
        raise ValueError("실행 보고서를 찾을 수 없습니다.")
    report = validate_report(json.loads(path.read_text()))
    if report.get("id") != run_id:
        raise ValueError("보고서 실행 ID가 올바르지 않습니다.")
    return report


def validate_report(report):
    """Reject corrupt report structures before storing or displaying them."""
    if (not isinstance(report, dict) or not isinstance(report.get("config"), dict)
            or not isinstance(report.get("events"), list)
            or any(not isinstance(event, dict) for event in report["events"])):
        raise ValueError("보고서 JSON 구조가 올바르지 않습니다.")
    if report.get("status") not in ("running", "completed", "failed", "stopped", "interrupted", "inconclusive"):
        raise ValueError("보고서 상태가 올바르지 않습니다.")
    for key in ("started_at", "finished_at"):
        if report.get(key) is not None and not isinstance(report[key], str):
            raise ValueError("보고서 날짜가 올바르지 않습니다.")
    for key in ("checkpoints", "build", "device", "regression"):
        if report.get(key) is not None and not isinstance(report[key], dict):
            raise ValueError("보고서 정보가 올바르지 않습니다.")
    try:
        summary(report)
        finding_refs(report)
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
        raise ValueError("보고서 이벤트 구조가 올바르지 않습니다.") from None
    return report


def finding_key(finding: dict) -> str:
    category = finding.get("category", "crash")
    title = re.sub(r"[^\w]+", " ", str(finding.get("title", "")).casefold()).strip()
    # Native crash titles are generic. Include the exception summary when available.
    detail = finding.get("signature", "")
    if category == "crash" and detail:
        return f"crash:{detail}"
    return f"{category}:{title}:{detail}"


def crash_signature(evidence):
    """Ignore logcat timestamps/PIDs but distinguish exception and top frames."""
    lines = []
    for line in evidence.splitlines():
        message = re.sub(r"^\d{2}-\d{2}\s+\d\d:\d\d:\d\d\.\d+\s+\d+\s+\d+\s+[A-Z]\s+[^:]+:\s*", "", line).strip()
        if re.search(r"(?:Exception|Error)(?::|$)|^at\s+|^Caused by:", message) and "FATAL EXCEPTION" not in message:
            lines.append(re.sub(r"\b0x[0-9a-f]+\b", "0x", message, flags=re.I))
    if not lines:
        return ""
    return hashlib.sha256("\n".join(lines[:8]).encode()).hexdigest()[:24]


COMPARE_FIELDS = {"package": "", "scenario": "general", "profile": "normal", "goal": "",
                  "mode": "local", "quality": "fast", "persona": "curious", "max_steps": 10,
                  "mask_regions": [], "privacy_mode": "automatic", "platform": "android"}


def build_identity(report):
    build = report.get("build") or {}
    label = report.get("config", {}).get("build_label") or build.get("label") or ""
    return (str(build.get("versionName") or ""), str(build.get("versionCode") or ""),
            str(build.get("apkDigest") or build.get("lastUpdateTime") or ""), str(label))


def _device_identity(device):
    # Reports created before platform-aware drivers have no device.platform field.
    identity = dict(device)
    identity.setdefault("platform", "android")
    return identity


def condition_differences(base, current, *, replay=False):
    left, right = base.get("config") or {}, current.get("config") or {}
    differences = [key for key, default in COMPARE_FIELDS.items()
                   if (not replay or key != "max_steps") and json.dumps(left.get(key, default), sort_keys=True) != json.dumps(right.get(key, default), sort_keys=True)]
    if base.get("device") and current.get("device"):
        if _device_identity(base["device"]) != _device_identity(current["device"]):
            differences.append("device")
    elif left.get("serial") and right.get("serial") and left["serial"] != right["serial"]:
        differences.append("serial")
    if left.get("privacy_mode") == right.get("privacy_mode") == "approval":
        def additional_masks(report):
            return {tuple(region) for event in report.get("events", []) if event.get("type") == "privacy_approved"
                    for region in event.get("mask_regions", [])}
        if additional_masks(base) != additional_masks(current):
            differences.append("additional_masks")
    return differences


def select_baseline(current, reports):
    candidates = [report for report in reports
                  if report.get("status") == "completed" and report.get("id") != current.get("id")
                  and not report.get("replay_of")
                  and not (current.get("batch_id") and current.get("batch_id") == report.get("batch_id"))
                  and not condition_differences(report, current)]
    candidates.sort(key=lambda item: item.get("finished_at") or item.get("started_at") or "", reverse=True)
    current_identity = build_identity(current)
    return next((item for item in candidates if build_identity(item)[:3] != current_identity[:3]),
                next((item for item in candidates if build_identity(item) != current_identity),
                     candidates[0] if candidates else None))


def finding_refs(report):
    result = {}
    for index, event in enumerate(item for item in report.get("events", []) if item.get("type") == "finding"):
        key = finding_key(event)
        if key not in result or (event.get("status") == "confirmed" and result[key].get("status") != "confirmed"):
            result[key] = {**event, "key": key, "run_id": report.get("id"), "finding_index": index}
    return result


def aggregate_findings(reports):
    grouped = {}
    for report in reports:
        package = report.get("config", {}).get("package", "")
        for index, finding in enumerate(event for event in report.get("events", []) if event.get("type") == "finding"):
            key = (package, finding_key(finding))
            row = grouped.setdefault(key, {"package": package, "title": finding.get("title", "결함"),
                                          "category": finding.get("category"), "status": "suspected", "occurrences": []})
            if finding.get("status") == "confirmed":
                row["status"] = "confirmed"
            row["occurrences"].append({"run_id": report.get("id"), "finding_index": index,
                                       "started_at": report.get("started_at"), "screenshot": finding.get("screenshot"),
                                       "triage": finding.get("triage", {})})
    return sorted(grouped.values(), key=lambda row: (row["status"] != "confirmed", -len(row["occurrences"])))


def html_report(report):
    metrics = summary(report)
    rows = ["<button onclick='window.print()'>인쇄 / PDF 저장</button><h1>Ghost User 테스트 보고서</h1>",
            f"<p>앱: {escape(str(report.get('config', {}).get('package', '')))}</p>",
            f"<p>상태: {escape(str(metrics['status']))} · 행동 {metrics['actions']} · 방문 화면 {metrics['visited_screens']} · 확인 결함 {metrics['confirmed']}</p>"]
    for event in report.get("events", []):
        if event.get("type") not in {"step", "review", "finding"}:
            continue
        title = escape(str(event.get("title") or event.get("kind") or event.get("type")))
        message = escape(str(event.get("actual") or event.get("outcome") or event.get("reason") or event.get("message") or ""))
        rows.append(f"<section><h2>{title}</h2><p>{message}</p></section>")
    return ("<!doctype html><html lang='ko'><meta charset='utf-8'><title>Ghost User Report</title>"
            "<style>body{font:15px system-ui;max-width:800px;margin:32px auto;padding:16px;color:#22242a}"
            "section{border-top:1px solid #e0e0e2;padding:12px 0}h2{font-size:16px}@media print{button{display:none}}</style>"
            + "".join(rows) + "</html>").encode()


def summary(report: dict) -> dict:
    events = report.get("events", [])
    reviews = [event for event in events if event.get("type") == "review"]
    findings = [event for event in events if event.get("type") == "finding"]
    adjudicated = [event.get("triage", {}).get("verdict") for event in findings if event.get("status") == "suspected"]
    adjudicated = [value for value in adjudicated if value in {"confirmed", "false_positive"}]
    targets = {(event.get("screen"), target.get("id")) for event in reviews
               for target in event.get("available_targets", [])}
    attempted = {(event.get("screen"), event["target"].get("id")) for event in events
                 if event.get("type") == "step" and isinstance(event.get("target"), dict)}
    visited_screens = {event.get("screen") for event in events
                      if event.get("type") in {"step", "review"}}
    return {
        **{key: report.get(key) for key in ("id", "status", "config", "started_at", "finished_at",
                                           "duration_ms", "build", "batch_id", "replay_of")},
        "actions": sum(event.get("type") == "step" for event in events),
        "reviews": len(reviews), "findings": len(findings),
        "confirmed": sum(event.get("status", "confirmed") == "confirmed" for event in findings),
        "checks": sorted({check for event in reviews for check in event.get("completed_checks", [])}),
        "checkpoint_count": len(report.get("checkpoints", {})),
        "visited_screens": len({screen for screen in visited_screens
                                if isinstance(screen, str) and screen}),
        "decision_ms": sum(event.get("decision_ms", 0) or 0 for event in reviews),
        "capture_ms": sum(event.get("capture_ms", 0) or 0 for event in reviews),
        "input_tokens": sum(event.get("input_tokens", 0) or 0 for event in reviews),
        "output_tokens": sum(event.get("output_tokens", 0) or 0 for event in reviews),
        "reviewed_elements": sum(event.get("available_elements", 0) or 0 for event in reviews),
        "human_reviewed": len(adjudicated),
        "human_confirmed": adjudicated.count("confirmed"),
        "discovered_targets": len(targets),
        "attempted_targets": len(targets & attempted),
        "regression": ({key: report["regression"].get(key) for key in ("base_id", "counts", "comparable", "warnings")}
                       if isinstance(report.get("regression"), dict) else None),
    }


def compare_reports(base: dict, current: dict, replays=()) -> dict:
    old, new = finding_refs(base), finding_refs(current)
    before, after = summary(base), summary(current)
    differences = condition_differences(base, current)
    comparable = not differences and base.get("status") == current.get("status") == "completed"
    warnings = []
    if differences:
        warnings.append("비교 조건 불일치: " + ", ".join(differences))
    if base.get("status") != "completed" or current.get("status") != "completed":
        warnings.append("완료된 테스트끼리만 신뢰할 수 있는 비교가 가능합니다.")
    if build_identity(base) == build_identity(current):
        warnings.append("같은 빌드의 반복 실행입니다.")
    elif build_identity(base)[:3] == build_identity(current)[:3]:
        warnings.append("빌드 라벨은 다르지만 설치된 앱의 식별 정보는 같습니다.")
    if (current.get("config") or {}).get("privacy_mode") == "approval":
        warnings.append("테스트 시간에 화면 승인 대기 시간이 포함됩니다.")
    if not base.get("device") or not current.get("device"):
        warnings.append("기존 실행의 기기 상세 정보가 없어 기기 식별자만 비교합니다.")
    missing, added = set(old) - set(new), set(new) - set(old)
    repeated = set(old) & set(new)
    lost, gained = set(before["checks"]) - set(after["checks"]), set(after["checks"]) - set(before["checks"])
    verified = set()
    if comparable:
        for replay in replays:
            if (replay.get("status") != "completed" or replay.get("replay_of") != base.get("id")
                    or replay.get("regression_current_id") != current.get("id")
                    or build_identity(replay) != build_identity(current) or condition_differences(current, replay, replay=True)):
                continue
            result = next((item for item in replay.get("events", []) if item.get("type") == "replay_result"), {})
            if result.get("status") != "not_observed" or result.get("actions_replayed") != result.get("requested"):
                continue
            for key in missing & set(result.get("not_observed", [])):
                if old[key]["finding_index"] == replay.get("replayed_finding_index"):
                    if old[key].get("category") in {"crash", "anr"}:
                        if any(event.get("type") == "finding" and event.get("category") in {"crash", "anr"} for event in replay.get("events", [])):
                            continue
                        verified.add(key)
                    elif old[key].get("category") == "performance":
                        if any(event.get("type") == "performance_check" and event.get("step") == old[key].get("step")
                               and not event.get("loading") and event.get("wait_ms", 0) < 5000
                               for event in replay.get("events", [])):
                            verified.add(key)
                    elif any(event.get("type") == "review" for event in replay.get("events", [])):
                        verified.add(key)
    elapsed = None
    if comparable and before["duration_ms"] and after["duration_ms"]:
        elapsed = round((before["duration_ms"] - after["duration_ms"]) / before["duration_ms"] * 100, 2)
    return {"base_id": base.get("id"), "base": before, "current": after, "comparable": comparable, "warnings": warnings,
            "new": [new[key] for key in sorted(added)],
            "repeated": [new[key] for key in sorted(repeated)],
            "not_observed": [old[key] for key in sorted(missing)],
            "resolved_verified": [old[key] for key in sorted(verified)],
            "checkpoint_changes": {"lost": sorted(lost), "gained": sorted(gained)},
            "counts": {"new": len(added), "repeated": len(repeated), "not_observed": len(missing), "resolved_verified": len(verified), "lost_checks": len(lost)},
            "triage_changes": [{"key": key, "before": old[key].get("triage", {}), "after": new[key].get("triage", {}),
                                "before_status": old[key].get("status"), "after_status": new[key].get("status")}
                               for key in sorted(repeated) if old[key].get("triage") != new[key].get("triage") or old[key].get("status") != new[key].get("status")],
            "duration_reduction_percent": elapsed}


def issue_draft(report: dict, index: int) -> str:
    findings = [event for event in report.get("events", []) if event.get("type") == "finding"]
    if type(index) is not int or not 0 <= index < len(findings):
        raise ValueError("결함을 선택하세요.")
    finding = findings[index]
    parts = [f"# {finding.get('title', '앱 결함')}", "",
             f"- 앱: {report.get('config', {}).get('package')}",
             f"- 빌드: {report.get('build', {})}",
             f"- 분류: {finding.get('category', 'crash')}",
             f"- 상태: {finding.get('status', 'confirmed')}", "",
             "## 기대 결과", str(finding.get("expected", "정상 실행")), "",
             "## 실제 결과", str(finding.get("actual", finding.get("message", ""))), "",
             "## 재현 단계"]
    for number, action in enumerate(finding.get("reproduction", []), 1):
        target = action.get("target") or {}
        parts.append(f"{number}. {action.get('kind')} {target.get('label', '')} {action.get('text', '')}".strip())
    parts.extend(["", "## 로컬 증거", f"실행 ID: {report.get('id')}",
                  f"스크린샷: {finding.get('screenshot', '')}",
                  f"이전 화면: {finding.get('before_screenshot', '')}",
                  f"로그: {finding.get('log', '')}"])
    return "\n".join(parts)
