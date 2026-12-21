"""Run reports, comparison and issue drafts shared by the server and CLI."""
from __future__ import annotations

import json
import re
from html import escape
from pathlib import Path


RUN_ID = re.compile(r"[a-f0-9]{32}")


def read_report(root: Path, run_id: str) -> dict:
    if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id):
        raise ValueError("올바르지 않은 실행 ID입니다.")
    path = root / run_id / "report.json"
    if not path.is_file():
        raise ValueError("실행 보고서를 찾을 수 없습니다.")
    return json.loads(path.read_text())


def finding_key(finding: dict) -> str:
    category = finding.get("category", "crash")
    title = re.sub(r"[^\w]+", " ", str(finding.get("title", "")).casefold()).strip()
    # Native crash titles are generic. Include the exception summary when available.
    detail = finding.get("signature", "")
    return f"{category}:{title}:{detail}"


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
    }


def compare_reports(base: dict, current: dict) -> dict:
    def findings(report):
        return {finding_key(event): event for event in report.get("events", []) if event.get("type") == "finding"}
    old, new = findings(base), findings(current)
    before, after = summary(base), summary(current)
    comparable = all(
        base.get("config", {}).get(key, default) == current.get("config", {}).get(key, default)
        for key, default in (("package", ""), ("scenario", "general"), ("profile", "normal"), ("goal", ""))
    )
    elapsed = None
    if before["duration_ms"] and after["duration_ms"]:
        elapsed = round((before["duration_ms"] - after["duration_ms"]) / before["duration_ms"] * 100, 2)
    return {"base": before, "current": after, "comparable": comparable,
            "new": [new[key] for key in sorted(new.keys() - old.keys())],
            "repeated": [new[key] for key in sorted(new.keys() & old.keys())],
            "not_observed": [old[key] for key in sorted(old.keys() - new.keys())],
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
