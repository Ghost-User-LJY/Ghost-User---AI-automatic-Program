"""Run reports, comparison and issue drafts shared by the server and CLI."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import re
from datetime import datetime, timezone
from html import escape
from pathlib import Path


RUN_ID = re.compile(r"[a-f0-9]{32}")
_IMAGE_NAME = re.compile(r"step-\d{3}(?:-retry)?\.png")

_STATUS_LABELS = {"completed": "완료", "failed": "실패", "stopped": "중지", "inconclusive": "재현 불가",
                  "interrupted": "중단됨", "running": "진행 중", "idle": "대기"}
_ACTION_LABELS = {"tap": "탭", "double_tap": "두 번 탭", "search": "검색어 입력", "text": "텍스트 입력",
                  "scroll": "스크롤", "scroll_down": "아래로 스크롤", "scroll_up": "위로 스크롤",
                  "back": "뒤로 가기", "wait": "대기", "stop": "탐색 종료"}
_CATEGORY_LABELS = {"crash": "앱 충돌", "anr": "응답 없음(ANR)", "performance": "성능·지연",
                    "functional": "기능", "ui": "UI·레이아웃", "content": "콘텐츠"}
_CONFIDENCE_LABELS = {"high": "높음", "medium": "보통", "low": "낮음"}
_SCENARIO_LABELS = {"custom": "사용자 지정 시나리오", "general": "일반 탐색", "search": "검색 · 필터",
                    "detail": "상세 화면", "comparison": "비교 · 제한", "search_edge": "검색 경계 입력",
                    "form": "폼 · 입력 검증", "accessibility": "접근성 · 레이아웃", "offline": "오프라인 동작"}
_PERSONA_LABELS = {"curious": "탐색형", "impatient": "빠른 조작형", "beginner": "초보 사용자형"}
_PROFILE_LABELS = {"normal": "기본 화면", "compact": "작은 화면", "large_text": "큰 글자", "offline": "오프라인"}
_QUALITY_LABELS = {"fast": "빠른 캡처", "full": "고해상도"}
_MODE_LABELS = {"gemini": "Gemini AI", "local": "로컬 규칙"}
_VERDICT_LABELS = {"confirmed": "확인", "false_positive": "오탐", "unreviewed": "미검토"}
_SEVERITY_LABELS = {"low": "낮음", "medium": "보통", "high": "높음", "critical": "치명적"}
_REPLAY_LABELS = {"matched": "같은 결함이 다시 관찰됨", "behavior_repeated": "같은 화면 상태가 반복됨",
                  "not_observed": "재현되지 않음", "completed": "재현 실행 완료"}

_GHOST_MARK = ('<svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
               '<path fill="currentColor" d="M12 2a8 8 0 0 0-8 8v11l3-2.2L9.5 21l2.5-2.2L14.5 21 17 18.8 20 21V10a8 8 0 0 0-8-8Zm-3.2 9.6a1.4 1.4 0 1 1 0-2.8 1.4 1.4 0 0 1 0 2.8Zm6.4 0a1.4 1.4 0 1 1 0-2.8 1.4 1.4 0 0 1 0 2.8Z"/>'
               '</svg>')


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


_REPORT_CSS = """
:root{--ink:#17191d;--muted:#5b6068;--faint:#878c94;--line:#d9d7d1;--soft:#eceae4;--wash:#f6f5f1;--paper:#fff;--accent:#1e564b;--ok:#1e6b4f;--warn:#8a5210;--bad:#a3261b;--mono:"SFMono-Regular",ui-monospace,Menlo,Consolas,monospace}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:#e9e8e4;color:var(--ink);font-family:"Noto Sans KR","Apple SD Gothic Neo","Malgun Gothic",system-ui,sans-serif;font-size:14px;line-height:1.62;font-feature-settings:"tnum"}
.page{max-width:1020px;margin:0 auto;background:var(--paper);padding:28px 56px 48px;box-shadow:0 1px 3px rgba(0,0,0,.08)}
a{color:var(--accent);text-decoration:none}
code{font-family:var(--mono);font-size:.92em;word-break:break-all}
.toolbar{display:flex;justify-content:space-between;align-items:center;gap:16px;padding:11px 16px;margin:0 0 30px;background:var(--wash);border:1px solid var(--soft)}
.toolbar p{margin:0;color:var(--muted);font-size:12px;line-height:1.5}
.toolbar b{color:var(--ink);font-weight:700}
.btn{appearance:none;border:1px solid var(--ink);background:var(--ink);color:#fff;font:inherit;font-size:12.5px;font-weight:600;padding:8px 15px;border-radius:3px;cursor:pointer;white-space:nowrap}
.btn:hover{background:#000}
.brand-row{display:flex;justify-content:space-between;align-items:center;gap:16px;border-top:3px solid var(--ink);padding-top:12px}
.brand{display:flex;align-items:center;gap:8px;font-weight:800;letter-spacing:.14em;font-size:12.5px}
.brand svg{display:block}
.doc-kind{font-family:var(--mono);font-size:10.5px;letter-spacing:.08em;color:var(--muted)}
.title-row{display:flex;justify-content:space-between;gap:24px;align-items:flex-end;margin-top:28px;padding-bottom:20px;border-bottom:1px solid var(--ink)}
.eyebrow{font-family:var(--mono);font-size:10px;letter-spacing:.12em;color:var(--muted);margin:0 0 6px}
h1{font-size:34px;line-height:1.15;letter-spacing:-.02em;margin:0;font-weight:800;word-break:break-all}
.subtitle{margin:8px 0 0;font-size:14px;color:var(--muted)}
.stamp{flex:none;border:1px solid var(--line);padding:7px 13px;text-align:right}
.stamp strong{display:block;font-size:15px;letter-spacing:-.01em}
.stamp small{display:block;font-size:10.5px;color:var(--muted);font-family:var(--mono);margin-top:2px}
.stamp.completed strong{color:var(--ok)}
.stamp.failed strong{color:var(--bad)}
.stamp.stopped strong,.stamp.inconclusive strong,.stamp.interrupted strong{color:var(--warn)}
.meta-line{display:flex;flex-wrap:wrap;gap:5px 26px;margin:14px 0 0;font-size:12px;color:var(--muted)}
.meta-line b{font-weight:600;color:var(--ink);margin-right:7px}
.verdict{margin:26px 0 0;padding:2px 0 2px 16px;border-left:3px solid var(--ink);font-size:17px;font-weight:700;line-height:1.5;letter-spacing:-.01em}
.verdict-note{margin:8px 0 0 19px;font-size:12.5px;color:var(--muted)}
.alert{margin:12px 0 0 19px;border:1px solid #e6c9c5;background:#fbf3f2;color:#7c1f16;padding:9px 12px;font-size:13px}
.alert b{font-weight:700;margin-right:4px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(136px,1fr));border-top:1px solid var(--line);border-bottom:1px solid var(--line);margin:22px 0 0}
.kpi{padding:13px 14px 12px;border-left:1px solid var(--soft)}
.kpi:first-child{border-left:0;padding-left:0}
.kpi dt{font-size:11px;color:var(--muted);margin:0}
.kpi dd{margin:4px 0 0;font-size:21px;font-weight:800;letter-spacing:-.02em;line-height:1.2;font-variant-numeric:tabular-nums}
.kpi small{display:block;margin-top:4px;font-size:11px;color:var(--faint);line-height:1.4}
section{margin-top:38px}
.sec-head{display:flex;align-items:baseline;gap:12px;border-bottom:1px solid var(--ink);padding-bottom:8px;margin-bottom:18px}
.sec-no{font-family:var(--mono);font-size:12px;color:var(--accent);font-weight:700}
.sec-head h2{font-size:18px;font-weight:800;margin:0;letter-spacing:-.01em}
.sec-note{margin-left:auto;font-size:12px;color:var(--muted)}
.badge{display:inline-flex;align-items:center;gap:5px;font-size:11px;font-weight:700;padding:2px 7px;border:1px solid transparent;border-radius:2px;letter-spacing:.01em;white-space:nowrap;line-height:1.5}
.badge-confirmed{background:#fbeceb;border-color:#efc4c0;color:#8f1d14}
.badge-suspected{background:#fbf1e3;border-color:#ecd3ac;color:#84500f}
.badge-plain{background:var(--wash);border-color:var(--line);color:var(--muted);font-weight:600}
.finding{border:1px solid var(--line);border-left:3px solid var(--bad);padding:20px 22px;margin-bottom:16px;break-inside:avoid}
.finding.suspected{border-left-color:#b86a12}
.f-head{display:flex;flex-wrap:wrap;align-items:center;gap:7px;margin-bottom:9px}
.f-id{font-family:var(--mono);font-size:12px;font-weight:700;letter-spacing:.04em;color:var(--muted);margin-right:2px}
.f-when{margin-left:auto;font-size:11.5px;color:var(--faint)}
.finding h3{font-size:18px;line-height:1.4;margin:0 0 14px;font-weight:800;letter-spacing:-.01em;overflow-wrap:anywhere}
.f-body{display:grid;grid-template-columns:minmax(0,210px) minmax(0,1fr);gap:22px;align-items:start}
.f-body.no-media{grid-template-columns:1fr}
.f-media{display:flex;flex-direction:column;gap:10px}
.f-figure{margin:0}
.before-shot{margin:0;max-width:118px}
.shot{position:relative;border:1px solid var(--line);background:var(--wash);overflow:hidden;line-height:0}
.shot img{width:100%;height:auto;display:block}
.shot .focus{position:absolute;border:2px solid #d92d20;background:rgba(217,45,32,.14);box-shadow:0 0 0 1px rgba(255,255,255,.75)}
.shot .marker{position:absolute;width:11px;height:11px;margin:-5.5px 0 0 -5.5px;border-radius:50%;border:2px solid #fff;background:var(--accent)}
.figcap{font-size:11px;color:var(--faint);line-height:1.5;margin-top:5px}
.figcap b{color:var(--muted);font-weight:600}
.facts{margin:0 0 14px;border-top:1px solid var(--line)}
.facts>div{display:grid;grid-template-columns:76px minmax(0,1fr);gap:12px;padding:8px 0;border-bottom:1px solid var(--soft)}
.facts dt{font-size:11.5px;color:var(--muted);font-weight:600;padding-top:1px}
.facts dd{margin:0;font-size:13.5px;line-height:1.62;overflow-wrap:anywhere}
h4.sub{font-size:11.5px;letter-spacing:.04em;color:var(--muted);margin:14px 0 6px;font-weight:700}
.log{margin:0 0 14px;padding:11px 12px;background:#f5f4f0;border:1px solid var(--soft);font-family:var(--mono);font-size:11px;line-height:1.55;white-space:pre-wrap;word-break:break-word;max-height:220px;overflow:auto}
ol.repro{margin:0 0 6px;padding-left:19px;font-size:13px;line-height:1.7}
ol.repro li{margin-bottom:2px;overflow-wrap:anywhere}
.empty-note{margin:0;padding:15px 17px;border:1px dashed var(--line);color:var(--muted);font-size:13px}
.small-note{font-size:12px;color:var(--muted)}
.overview{display:grid;grid-template-columns:minmax(0,1.4fr) minmax(0,.6fr);gap:26px;align-items:start}
.ov-block h4{font-size:11.5px;letter-spacing:.04em;color:var(--muted);margin:0 0 8px;font-weight:700}
.ov-list{list-style:none;margin:0;padding:0;font-size:12.5px}
.ov-list li{display:flex;gap:7px;align-items:baseline;padding:5px 0;border-bottom:1px solid var(--soft);line-height:1.45}
.ov-list .when{margin-left:auto;color:var(--faint);font-size:11px;white-space:nowrap;padding-left:8px}
table.grid.compact td{padding:7px 10px 7px 0;font-size:12.5px}
a.f-link{color:var(--ink);font-weight:600;border-bottom:1px solid var(--line);font-family:var(--mono);font-size:11.5px;white-space:nowrap}
.split{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,.7fr);gap:28px;align-items:start}
table.grid{width:100%;border-collapse:collapse;font-size:13px}
table.grid th{font-size:11px;color:var(--muted);font-weight:600;text-align:left;padding:7px 10px 7px 0;border-bottom:1px solid var(--ink);letter-spacing:.02em}
table.grid td{padding:8px 10px 8px 0;border-bottom:1px solid var(--soft);vertical-align:top;line-height:1.5;overflow-wrap:anywhere}
table.grid td.num,table.grid th.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap;padding-right:0;padding-left:14px}
table.grid tr:last-child td{border-bottom:1px solid var(--line)}
table.grid tr.error-row td{color:var(--bad)}
.tick{color:var(--ok);font-weight:800;margin-right:3px}
.untick{color:var(--faint)}
.coverage{border:1px solid var(--line);padding:14px 16px}
.coverage h4{margin:0 0 9px;font-size:11.5px;letter-spacing:.04em;color:var(--muted)}
.coverage dl{margin:0;display:grid;grid-template-columns:1fr auto;gap:6px 12px;font-size:12.5px}
.coverage dt{color:var(--muted)}
.coverage dd{margin:0;font-weight:700;font-variant-numeric:tabular-nums}
.tl-item{display:grid;grid-template-columns:28px 66px minmax(0,1fr);gap:14px;padding:16px 0;border-top:1px solid var(--soft);break-inside:avoid}
.tl-item:first-child{border-top:1px solid var(--line)}
.tl-item.no-thumb{grid-template-columns:28px minmax(0,1fr)}
.tl-no{font-family:var(--mono);font-size:12px;font-weight:700;color:var(--accent);padding-top:2px}
.tl-thumb{width:66px}
.tl-thumb .shot{background:#101114}
.tl-body{min-width:0}
.tl-title{display:flex;flex-wrap:wrap;align-items:center;gap:7px;margin:0 0 2px}
.tl-title h3{font-size:15px;margin:0;font-weight:700;letter-spacing:-.01em}
.tl-action{font-size:13.5px;font-weight:600;margin:2px 0 0;overflow-wrap:anywhere}
.tl-line{margin:4px 0 0;font-size:13px;overflow-wrap:anywhere}
.tl-line span{display:inline-block;font-size:11px;color:var(--muted);min-width:56px;font-weight:600;margin-right:6px}
.tl-reason{color:var(--muted)}
.tl-outcome{margin:8px 0 0;padding:8px 10px;background:var(--wash);border-left:2px solid var(--line);font-size:13px;overflow-wrap:anywhere}
.tl-outcome span{display:block;font-size:10.5px;letter-spacing:.04em;color:var(--faint);font-weight:700;margin-bottom:2px}
.tl-meta{display:flex;flex-wrap:wrap;gap:3px 12px;margin:6px 0 0;font-size:11px;color:var(--faint);font-family:var(--mono)}
.reg-head{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:12px}
.reg-counts{display:grid;grid-template-columns:repeat(4,1fr);border:1px solid var(--line);margin:16px 0 0}
.reg-count{padding:12px 14px;border-left:1px solid var(--soft)}
.reg-count:first-child{border-left:0}
.reg-count b{display:block;font-size:20px;font-weight:800;line-height:1.2;font-variant-numeric:tabular-nums}
.reg-count span{font-size:11px;color:var(--muted)}
.lists{display:grid;grid-template-columns:1fr 1fr;gap:16px 32px;margin-top:18px}
.list-block h4{font-size:11.5px;color:var(--muted);margin:0 0 5px;font-weight:700;letter-spacing:.03em}
.list-block ul{margin:0;padding-left:17px;font-size:13px;line-height:1.65}
.warnings{margin:16px 0 0;padding:10px 12px;background:var(--wash);border-left:2px solid var(--warn);font-size:12.5px}
.warnings p{margin:0 0 3px;font-size:11px;font-weight:700;color:var(--warn);letter-spacing:.03em}
.warnings ul{margin:0;padding-left:17px}
.env-grid{display:grid;grid-template-columns:1fr 1fr;gap:4px 40px}
.env-title{font-size:12px;font-weight:800;letter-spacing:.05em;color:var(--ink);margin:20px 0 8px;padding-bottom:5px;border-bottom:1px solid var(--line)}
.env-col .env-title:first-child{margin-top:0}
dl.kv{margin:0}
dl.kv>div{display:grid;grid-template-columns:92px minmax(0,1fr);gap:12px;padding:5px 0;border-bottom:1px solid var(--soft);font-size:12.5px;line-height:1.55}
dl.kv dt{color:var(--muted)}
dl.kv dd{margin:0;overflow-wrap:anywhere}
.goal-text{margin:0 0 4px;padding:9px 12px;background:var(--wash);border-left:2px solid var(--line);font-size:12.5px;white-space:pre-wrap;overflow-wrap:anywhere}
.doc-foot{margin-top:42px;padding-top:12px;border-top:1px solid var(--ink);display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;font-size:11px;color:var(--faint);font-family:var(--mono);break-inside:avoid}
@page{size:A4;margin:14mm 12mm 14mm}
@media print{
body{background:#fff;font-size:10pt;line-height:1.55}
.page{max-width:none;margin:0;padding:0;box-shadow:none}
.toolbar{display:none!important}
a{color:inherit;text-decoration:none}
section{margin-top:24px}
section.findings,section.env{break-before:page}
.sec-head{break-after:avoid}
.tl-item,.kpi,tr,.reg-counts,.kpis,.f-head,.finding h3,.facts,.facts>div,ol.repro,.tl-outcome,.overview,.split,.coverage{break-inside:avoid}
.finding{break-inside:avoid;padding:12px 14px;border-left-width:2px;margin-bottom:12px}
.f-head,.finding h3{break-after:avoid}
.finding h3{margin-bottom:9px}
.f-body{display:block}
.f-media{display:flex;flex-direction:row;align-items:flex-start;gap:4mm;width:auto;max-width:none;margin:0 0 3mm}
.f-media .f-figure{width:39mm;flex:none}
.f-media .before-shot{width:23mm;flex:none;max-width:none;margin:0}
.f-copy{display:block;min-width:0}
.facts{margin-bottom:10px}
.facts>div{padding:5px 0}
.log{max-height:none}
.tl-thumb{width:56px}
.tl-item{grid-template-columns:22px 56px minmax(0,1fr);gap:10px;padding:12px 0}
.doc-foot{margin-top:20px}
*{-webkit-print-color-adjust:exact;print-color-adjust:exact}
}
@media screen and (max-width:760px){
.page{padding:20px 18px 30px}
.toolbar{margin:0 0 22px;flex-direction:column;align-items:stretch}
.title-row{flex-direction:column;align-items:flex-start}
.f-body,.split,.env-grid,.lists{grid-template-columns:1fr}
.f-media{max-width:220px}
.reg-counts{grid-template-columns:repeat(2,1fr)}
.reg-count:nth-child(3){border-left:0;border-top:1px solid var(--soft)}
.reg-count:nth-child(4){border-top:1px solid var(--soft)}
h1{font-size:25px}
}
"""


def _number(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _count(value):
    number = _number(value)
    return int(number) if number is not None and number == number else 0


def _clean(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _clip(value, limit):
    text = _clean(value)
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _when(value):
    if not value:
        return "—"
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone().strftime("%Y. %m. %d. %H:%M")
    except (ValueError, TypeError, OverflowError):
        return str(value)


def _android_time(value):
    text = str(value or "").strip()
    if text.isdigit() and len(text) >= 10:
        try:
            return datetime.fromtimestamp(int(text) / 1000, tz=timezone.utc).astimezone().strftime("%Y. %m. %d. %H:%M")
        except (ValueError, OSError, OverflowError):
            return text
    return text


def _duration(ms):
    value = _number(ms)
    if value is None:
        return "—"
    if value < 60000:
        return f"{value / 1000:.1f}초"
    minutes, seconds = divmod(round(value / 1000), 60)
    return f"{minutes}분 {seconds:02d}초"


def _step_label(step):
    number = _number(step)
    if number is None:
        return ""
    if number <= 0:
        return "시작 화면"
    return f"단계 {int(number)}"


def _when_step(step):
    number = _number(step)
    if number is None:
        return ""
    if number <= 0:
        return "시작 화면"
    return f"단계 {int(number)} 이후"


def _action_line(action):
    if not isinstance(action, dict):
        return ""
    kind = str(action.get("kind") or "")
    label = _ACTION_LABELS.get(kind, kind or "행동")
    target = action.get("target") if isinstance(action.get("target"), dict) else {}
    name = _clip(target.get("label"), 110)
    text = _clip(action.get("text"), 110)
    line = label
    if name:
        line += f" · ‘{name}’"
    if text:
        line += f" · 입력 “{text}”"
    elif kind == "search":
        line += " · 비우기"
    return line


def _encode_image(raw, max_width):
    try:
        from PIL import Image
        with Image.open(io.BytesIO(raw)) as image:
            width, height = image.size
            if width <= 0 or height <= 0:
                raise ValueError("empty image")
            picture = image.convert("RGB")
            if width > max_width:
                picture.thumbnail((max_width, max_width * 4), getattr(Image, "Resampling", Image).LANCZOS)
            buffer = io.BytesIO()
            picture.save(buffer, "JPEG", quality=84, optimize=True)
            return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")
    except Exception:
        if len(raw) > 8 * 1024 * 1024:
            return None
        return "data:image/png;base64," + base64.b64encode(raw).decode("ascii")


def _image_uri(directory, filename, max_width, cache):
    if directory is None or not isinstance(filename, str) or not _IMAGE_NAME.fullmatch(filename):
        return None
    key = (filename, max_width)
    if key in cache:
        return cache[key]
    uri = None
    try:
        base = Path(directory).resolve()
        path = (base / filename).resolve()
        if path.parent == base and path.is_file() and path.stat().st_size <= 24 * 1024 * 1024:
            raw = path.read_bytes()
            if raw.startswith(b"\x89PNG\r\n\x1a\n"):
                uri = _encode_image(raw, max_width)
    except (OSError, RuntimeError, ValueError):
        uri = None
    cache[key] = uri
    return uri


def _shot(uri, alt, *, focus=None, marker=None):
    overlays = ""
    if focus:
        overlays += (f'<span class="focus" style="left:{focus[0]:.2f}%;top:{focus[1]:.2f}%;'
                     f'width:{focus[2]:.2f}%;height:{focus[3]:.2f}%"></span>')
    if marker:
        overlays += f'<span class="marker" style="left:{marker[0]:.2f}%;top:{marker[1]:.2f}%"></span>'
    return f'<div class="shot"><img src="{uri}" alt="{escape(alt, quote=True)}">{overlays}</div>'


def _focus_bounds(bounds):
    if not isinstance(bounds, (list, tuple)) or len(bounds) != 4:
        return None
    values = [_number(value) for value in bounds]
    if any(value is None for value in values):
        return None
    left, top, right, bottom = [max(0.0, min(1000.0, value)) for value in values]
    if right <= left or bottom <= top:
        return None
    return (left / 10, top / 10, (right - left) / 10, (bottom - top) / 10)


def _target_marker(target, width, height):
    if not isinstance(target, dict):
        return None
    x, y = _number(target.get("x")), _number(target.get("y"))
    w, h = _number(width), _number(height)
    if x is None or y is None or not w or not h or w <= 0 or h <= 0:
        return None
    if not (0 <= x <= w and 0 <= y <= h):
        return None
    return (x / w * 100, y / h * 100)


def _verdict_text(report, metrics, findings, error_event):
    status = str(report.get("status") or "")
    confirmed = _count(metrics.get("confirmed"))
    suspected = max(0, len(findings) - confirmed)
    actions = _count(metrics.get("actions"))
    if status == "completed":
        if confirmed or suspected:
            parts = []
            if confirmed:
                parts.append(f"확인된 결함 {confirmed}건")
            if suspected:
                parts.append(f"검토가 필요한 결함 {suspected}건")
            return f"테스트를 완료했습니다. {'과 '.join(parts)}이 보고되었습니다.", ""
        return ("테스트를 완료했습니다. 보고된 결함은 없습니다.",
                "결함이 보고되지 않았더라도 앱에 결함이 없다는 뜻은 아닙니다. 탐색하지 않은 화면은 확인되지 않았습니다.")
    if status == "failed":
        return "테스트가 실패했습니다. 실행 중 오류가 발생해 탐색을 끝까지 마치지 못했습니다.", ""
    if status == "stopped":
        if findings:
            return (f"테스트가 중지되었습니다. 중지 전까지 행동 {actions}회와 결함 {len(findings)}건의 기록이 남아 있습니다.",
                    "중지된 실행이므로 탐색 범위가 완료된 테스트보다 좁습니다.")
        return f"테스트가 중지되었습니다. 중지 전까지 행동 {actions}회의 기록이 남아 있습니다.", ""
    if status == "inconclusive":
        return "재현 검증 결과가 원본 기록과 맞지 않아 결함 판정을 보류했습니다.", ""
    if status == "interrupted":
        return "테스트가 중간에 중단되었습니다. 저장된 기록만 정리했습니다.", ""
    if status == "running":
        return "테스트가 아직 진행 중입니다. 이 보고서는 현재까지의 기록입니다.", ""
    return "테스트 기록입니다.", ""


def _crash_excerpt(directory, finding):
    if directory is None or finding.get("log") != "crash.log":
        return ""
    try:
        base = Path(directory).resolve()
        path = (base / "crash.log").resolve()
        if path.parent != base or not path.is_file():
            return ""
        text = path.read_text(errors="replace")
    except OSError:
        return ""
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    relevant = [line for line in lines if re.search(r"FATAL EXCEPTION|ANR in|Caused by|Exception|Error|^\s*at\s", line)]
    picked = relevant[:16] or lines[:12]
    if not picked:
        return ""
    return '<h4 class="sub">로그 발췌 · crash.log</h4><pre class="log">' + escape("\n".join(picked)) + "</pre>"


def _finding_card(index, finding, directory, cache):
    status = str(finding.get("status") or "confirmed")
    confirmed = status == "confirmed"
    category = str(finding.get("category") or "functional")
    triage = finding.get("triage") if isinstance(finding.get("triage"), dict) else {}
    badges = [f'<span class="badge {"badge-confirmed" if confirmed else "badge-suspected"}">'
              f'{"확인된 결함" if confirmed else "검토할 결함"}</span>',
              f'<span class="badge badge-plain">{escape(_CATEGORY_LABELS.get(category, category or "기타"))}</span>']
    confidence = str(finding.get("confidence") or "")
    if confidence in _CONFIDENCE_LABELS:
        badges.append(f'<span class="badge badge-plain">신뢰도 {_CONFIDENCE_LABELS[confidence]}</span>')
    verdict, severity = triage.get("verdict"), triage.get("severity")
    if verdict in _VERDICT_LABELS:
        badges.append(f'<span class="badge badge-plain">검토 결과 {_VERDICT_LABELS[verdict]}</span>')
    if severity in _SEVERITY_LABELS:
        badges.append(f'<span class="badge badge-plain">심각도 {_SEVERITY_LABELS[severity]}</span>')

    screenshot = finding.get("screenshot")
    uri = _image_uri(directory, screenshot, 760, cache)
    media = ""
    if uri:
        focus = _focus_bounds(finding.get("bounds"))
        width, height = _number(finding.get("width")), _number(finding.get("height"))
        dims = f" · {int(width)}×{int(height)}px" if width and height else ""
        legend = " · 붉은 상자는 의심 영역" if focus else ""
        when = _when_step(finding.get("step"))
        caption = (f'<figcaption class="figcap"><b>증적 화면</b> · {escape(when or "기록 시점")}'
                   f'{escape(dims)}{legend}</figcaption>')
        before_html = ""
        before_name = finding.get("before_screenshot")
        before_uri = _image_uri(directory, before_name, 360, cache) if before_name and before_name != screenshot else None
        if before_uri:
            before_html = ('<figure class="before-shot"><div class="shot">'
                           f'<img src="{before_uri}" alt="이전 화면"></div>'
                           '<figcaption class="figcap"><b>이전 화면</b></figcaption></figure>')
        media = (f'<div class="f-media"><figure class="f-figure">{_shot(uri, "결함 증적 화면", focus=focus)}'
                 f'{caption}</figure>{before_html}</div>')

    expected = finding.get("expected")
    actual = finding.get("actual") or finding.get("message") or ""
    facts = ['<dl class="facts">']
    if expected:
        facts.append(f'<div><dt>기대 결과</dt><dd>{escape(str(expected))}</dd></div>')
    facts.append(f'<div><dt>실제 결과</dt><dd>{escape(str(actual or "기록되지 않음"))}</dd></div>')
    facts.append("</dl>")

    log_html = _crash_excerpt(directory, finding)
    reproduction = finding.get("reproduction") if isinstance(finding.get("reproduction"), list) else []
    repro_items = "".join(f'<li>{escape(_action_line(action))}</li>' for action in reproduction
                          if isinstance(action, dict) and _action_line(action))
    repro_html = f'<h4 class="sub">재현 단계</h4><ol class="repro">{repro_items}</ol>' if repro_items else ""
    when_html = f'<span class="f-when">발생 시점 · {escape(_when_step(finding.get("step")))}</span>' if _when_step(finding.get("step")) else ""
    title = _clean(finding.get("title")) or "제목 없는 결함"
    return (f'<article class="finding {"confirmed" if confirmed else "suspected"}" id="finding-{index}">'
            f'<div class="f-head"><span class="f-id">F-{index:02d}</span>{"".join(badges)}{when_html}</div>'
            f'<h3>{escape(title)}</h3>'
            f'<div class="f-body{"" if media else " no-media"}">{media}'
            f'<div class="f-copy">{"".join(facts)}{log_html}{repro_html}</div></div></article>')


def _overview_html(findings, labels, first_done):
    if findings:
        rows = []
        for index, finding in enumerate(findings, 1):
            status = str(finding.get("status") or "confirmed")
            confirmed = status == "confirmed"
            category = str(finding.get("category") or "functional")
            verdict_bits = [f'<span class="badge {"badge-confirmed" if confirmed else "badge-suspected"}">'
                            f'{"확인된 결함" if confirmed else "검토할 결함"}</span>']
            triage = finding.get("triage") if isinstance(finding.get("triage"), dict) else {}
            verdict, severity = triage.get("verdict"), triage.get("severity")
            tail = []
            if verdict in _VERDICT_LABELS:
                tail.append(f"검토 {_VERDICT_LABELS[verdict]}")
            if severity in _SEVERITY_LABELS:
                tail.append(f"심각도 {_SEVERITY_LABELS[severity]}")
            if tail:
                verdict_bits.append(f'<span class="small-note">{escape(" · ".join(tail))}</span>')
            rows.append(f'<tr><td><a class="f-link" href="#finding-{index}">F-{index:02d}</a></td>'
                        f'<td>{escape(_clean(finding.get("title")) or "제목 없는 결함")}</td>'
                        f'<td>{escape(_CATEGORY_LABELS.get(category, category or "기타"))}</td>'
                        f'<td>{" ".join(verdict_bits)}</td></tr>')
        table = ('<table class="grid compact"><thead><tr><th>ID</th><th>결함</th><th>분류</th><th>판정</th></tr></thead>'
                 f'<tbody>{"".join(rows)}</tbody></table>')
    else:
        table = '<p class="small-note" style="margin:0">보고된 결함이 없습니다. 탐색한 범위는 체크포인트와 탐색 기록에서 확인할 수 있습니다.</p>'
    if labels:
        items = []
        for key, label in labels.items():
            step = first_done.get(key)
            if step is not None:
                mark = '<span class="tick">✓</span>'
                when = f"{_step_label(step)} 판단 후"
            else:
                mark = '<span class="untick">—</span>'
                when = "미확인"
            items.append(f'<li>{mark}<span>{escape(_clean(label))}</span><span class="when">{escape(when)}</span></li>')
        checks_html = f'<ul class="ov-list">{"".join(items)}</ul>'
    else:
        checks_html = '<p class="small-note" style="margin:0">정의된 체크포인트가 없습니다.</p>'
    return (f'<div class="overview"><div class="ov-block"><h4>결함 목록</h4>{table}</div>'
            f'<div class="ov-block"><h4>체크포인트</h4>{checks_html}</div></div>')


def _findings_html(findings, directory, cache):
    if not findings:
        return ('<p class="empty-note">보고된 결함이 없습니다. 아래 체크포인트와 탐색 기록에서 실제로 확인한 범위를 볼 수 있습니다.</p>')
    return "".join(_finding_card(index, finding, directory, cache) for index, finding in enumerate(findings, 1))


def _checkpoint_progress(report, reviews):
    checkpoints = report.get("checkpoints") if isinstance(report.get("checkpoints"), dict) else {}
    first_done = {}
    ordered = sorted(reviews, key=lambda item: (_count(item.get("after_step")), _count(item.get("number"))))
    for review in ordered:
        for key in review.get("completed_checks") or []:
            if isinstance(key, str) and key not in first_done:
                first_done[key] = _count(review.get("after_step"))
    labels = dict(checkpoints)
    for key in first_done:
        if key not in labels:
            labels[key] = key
    return labels, first_done


def _checkpoints_section(labels, first_done, metrics):
    if not labels:
        return "", 0, 0
    rows = []
    done = 0
    for key, label in labels.items():
        step = first_done.get(key)
        if step is not None:
            done += 1
            mark = '<span class="tick">✓</span>'
            when = f"{_step_label(step)} 판단 후"
        else:
            mark = '<span class="untick">—</span>'
            when = "확인되지 않음"
        rows.append(f'<tr><td>{mark} {escape(_clean(label))}</td><td class="num">{escape(when)}</td></tr>')
    table = ('<table class="grid"><thead><tr><th>체크포인트</th><th class="num">확인 시점</th></tr></thead>'
             f'<tbody>{"".join(rows)}</tbody></table>')
    discovered, attempted = _count(metrics.get("discovered_targets")), _count(metrics.get("attempted_targets"))
    elements = _count(metrics.get("reviewed_elements"))
    human_reviewed, human_confirmed = _count(metrics.get("human_reviewed")), _count(metrics.get("human_confirmed"))
    stats = [("발견한 조작 대상", f"{discovered}개"), ("시도한 조작 대상", f"{attempted}개"),
             ("검토한 UI 요소", f"{elements}개")]
    if human_reviewed:
        stats.append(("사람 검토 결함", f"{human_reviewed}건 · 확인 {human_confirmed}건"))
    if discovered or elements or human_reviewed:
        aside = ('<aside class="coverage"><h4>탐색 커버리지</h4><dl>'
                 + "".join(f"<dt>{escape(name)}</dt><dd>{escape(value)}</dd>" for name, value in stats)
                 + "</dl></aside>")
        body = f'<div class="split">{table}{aside}</div>'
    else:
        body = table
    return body, done, len(labels)


def _timeline_html(report, findings, checkpoints, directory, cache):
    events = report.get("events") if isinstance(report.get("events"), list) else []
    steps, reviews = {}, {}
    for event in events:
        if not isinstance(event, dict):
            continue
        if event.get("type") == "step":
            steps.setdefault(_count(event.get("number")), event)
        elif event.get("type") == "review":
            reviews.setdefault(_count(event.get("after_step")), event)
    new_checks = {}
    seen = set()
    for key in sorted(reviews):
        added = [check for check in (reviews[key].get("completed_checks") or [])
                 if isinstance(check, str) and check not in seen]
        seen.update(added)
        new_checks[key] = added
    linked = {}
    for index, finding in enumerate(findings, 1):
        linked.setdefault(_count(finding.get("step")), []).append((index, finding))

    items = []
    for number in sorted(set(steps) | set(reviews)):
        step, review = steps.get(number), reviews.get(number)
        if number <= 0 and step is None:
            title = "시작 화면 점검"
        elif step is not None:
            kind = str(step.get("kind") or "")
            title = f"단계 {number:02d} · {_ACTION_LABELS.get(kind, kind or '행동')}"
        else:
            title = f"단계 {number:02d} · 결과 점검"
        filename = (review or {}).get("screenshot") or (step or {}).get("screenshot")
        uri = _image_uri(directory, filename, 360, cache)
        if uri:
            caption = "실행 후 화면" if review and review.get("screenshot") else "실행 전 화면"
            marker = None
            if step and not (review and review.get("screenshot")):
                marker = _target_marker(step.get("target"), step.get("width"), step.get("height"))
            thumb = f'<div class="tl-thumb">{_shot(uri, caption, marker=marker)}</div>'
        else:
            thumb = ""
        body = [f'<div class="tl-title"><h3>{escape(title)}</h3>']
        for index, finding in linked.get(number, []):
            confirmed = str(finding.get("status") or "confirmed") == "confirmed"
            body.append(f'<a class="badge {"badge-confirmed" if confirmed else "badge-suspected"}" href="#finding-{index}">F-{index:02d}</a>')
        body.append("</div>")
        if step:
            body.append(f'<p class="tl-action">{escape(_action_line(step))}</p>')
            expected = _clip(step.get("expected"), 360)
            if expected:
                body.append(f'<p class="tl-line"><span>기대 결과</span>{escape(expected)}</p>')
            reason = _clip(step.get("reason"), 320)
            if reason:
                body.append(f'<p class="tl-line tl-reason"><span>선택 이유</span>{escape(reason)}</p>')
        if review:
            outcome = _clip(review.get("outcome") or review.get("message"), 420)
            if outcome:
                body.append(f'<div class="tl-outcome"><span>화면 판단</span>{escape(outcome)}</div>')
            meta = []
            if _number(review.get("decision_ms")) is not None:
                meta.append(f"판단 {_duration(review.get('decision_ms'))}")
            if _number(review.get("capture_ms")) is not None:
                meta.append(f"캡처 {_duration(review.get('capture_ms'))}")
            if _number(review.get("visible_after_ms")) is not None:
                meta.append(f"행동 후 노출 {_duration(review.get('visible_after_ms'))}")
            for check in new_checks.get(number, []):
                meta.append(f"체크포인트 확인 · {_clean(checkpoints.get(check, check))}")
            if meta:
                body.append('<p class="tl-meta">' + "".join(f"<span>{escape(item)}</span>" for item in meta) + "</p>")
        items.append(f'<div class="tl-item{"" if thumb else " no-thumb"}">'
                     f'<div class="tl-no">{number:02d}</div>{thumb}<div class="tl-body">{"".join(body)}</div></div>')
    if not items:
        return '<p class="empty-note">기록된 탐색 이벤트가 없습니다.</p>'
    return "".join(items)


def _notes_section(report):
    events = report.get("events") if isinstance(report.get("events"), list) else []
    rows = []
    for event in events:
        if not isinstance(event, dict) or event.get("type") in {"step", "review", "finding"}:
            continue
        kind = str(event.get("type") or "")
        label = {"notice": "알림", "environment": "환경", "performance": "성능", "performance_check": "응답 시간",
                 "replay_result": "재현 검증", "error": "오류", "privacy_approved": "가리기 승인"}.get(kind, kind or "기록")
        step = _number(event.get("step"))
        when = _when_step(step) if step is not None else ""
        if kind == "environment":
            profile = _PROFILE_LABELS.get(str(event.get("profile") or ""), str(event.get("profile") or ""))
            phase = {"applied": "환경 적용", "restored": "환경 복원"}.get(str(event.get("phase") or ""), _clean(event.get("phase")))
            message = _clean(event.get("message"))
            detail = " · ".join(part for part in (phase, profile, message) if part)
        elif kind == "performance":
            kb = _number(event.get("pss_kb"))
            detail = f"PSS 메모리 {kb / 1024:.1f} MB" if kb is not None else _clean(event.get("message"))
        elif kind == "performance_check":
            state = "로딩 표시 지속" if event.get("loading") else "로딩 표시 해제"
            detail = f"{state} · 대기 {_duration(event.get('wait_ms'))}"
        elif kind == "replay_result":
            status = _REPLAY_LABELS.get(str(event.get("status") or ""), _clean(event.get("status")))
            detail = f"{status} · 기록된 행동 {_count(event.get('actions_replayed'))}/{_count(event.get('requested'))}회 재실행"
        elif kind == "privacy_approved":
            regions = event.get("mask_regions") if isinstance(event.get("mask_regions"), list) else []
            detail = f"추가 가리기 {len(regions)}개 영역 승인"
        else:
            detail = _clean(event.get("message") or event.get("outcome"))
        if not detail:
            continue
        css = ' class="error-row"' if kind == "error" else ""
        rows.append(f"<tr{css}><td>{escape(label)}</td><td>{escape(when or '—')}</td><td>{escape(detail)}</td></tr>")
    if not rows:
        return "", 0
    return ('<table class="grid"><thead><tr><th>구분</th><th>시점</th><th>내용</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>'), len(rows)


def _warnings_html(warnings):
    if not warnings:
        return ""
    return ('<div class="warnings"><p>참고</p><ul>'
            + "".join(f"<li>{escape(str(item))}</li>" for item in warnings) + "</ul></div>")


def _regression_section(report):
    regression = report.get("regression")
    if not isinstance(regression, dict):
        return None
    base_id = regression.get("base_id")
    warnings = [item for item in regression.get("warnings") or [] if item] if isinstance(regression.get("warnings"), list) else []
    if not base_id:
        return ("기준 빌드 비교", "", '<p class="empty-note">비교할 이전 완료 테스트가 없어 기준 빌드 비교를 생략합니다.</p>'
                + _warnings_html(warnings))
    base = regression.get("base") if isinstance(regression.get("base"), dict) else {}
    current = regression.get("current") if isinstance(regression.get("current"), dict) else {}
    comparable = bool(regression.get("comparable"))
    counts = regression.get("counts") if isinstance(regression.get("counts"), dict) else {}
    short = str(base_id)[:8]
    head = ('<div class="reg-head"><span class="badge badge-plain">'
            + ("같은 조건 · 비교 가능" if comparable else "조건 차이 있음 · 참고용")
            + f'</span><span class="small-note">기준 실행 <code title="{escape(str(base_id), quote=True)}">{escape(short)}</code> 대비</span></div>')

    def delta(before, after):
        old, new = _number(before), _number(after)
        if old is None or new is None:
            return "—"
        change = int(round(new - old))
        if change == 0:
            return "변동 없음"
        return f"+{change}" if change > 0 else f"−{abs(change)}"

    def suspected(summary_value):
        if not isinstance(summary_value, dict) or "findings" not in summary_value:
            return None
        return max(0, _count(summary_value.get("findings")) - _count(summary_value.get("confirmed")))

    def checks(summary_value):
        items = summary_value.get("checks") if isinstance(summary_value, dict) else None
        return len(items) if isinstance(items, list) else None

    reduction = _number(regression.get("duration_reduction_percent"))
    before_ms, after_ms = _number(base.get("duration_ms")), _number(current.get("duration_ms"))
    if reduction is None and before_ms and after_ms is not None:
        reduction = (before_ms - after_ms) / before_ms * 100
    if reduction is None:
        duration_change = "—"
    elif abs(reduction) < 0.05:
        duration_change = "변동 없음"
    elif reduction > 0:
        duration_change = f"{reduction:.1f}% 단축"
    else:
        duration_change = f"{abs(reduction):.1f}% 증가"
    rows = [
        ("경과 시간", _duration(base.get("duration_ms")), _duration(current.get("duration_ms")), duration_change),
        ("수행 행동", f"{_count(base.get('actions'))}회" if "actions" in base else "—",
         f"{_count(current.get('actions'))}회" if "actions" in current else "—", delta(base.get("actions"), current.get("actions"))),
        ("방문 화면", f"{_count(base.get('visited_screens'))}개" if "visited_screens" in base else "—",
         f"{_count(current.get('visited_screens'))}개" if "visited_screens" in current else "—",
         delta(base.get("visited_screens"), current.get("visited_screens"))),
        ("확인된 결함", f"{_count(base.get('confirmed'))}건" if "confirmed" in base else "—",
         f"{_count(current.get('confirmed'))}건" if "confirmed" in current else "—", delta(base.get("confirmed"), current.get("confirmed"))),
        ("검토할 결함", f"{suspected(base)}건" if suspected(base) is not None else "—",
         f"{suspected(current)}건" if suspected(current) is not None else "—", delta(suspected(base), suspected(current))),
        ("확인한 체크포인트", f"{checks(base)}개" if checks(base) is not None else "—",
         f"{checks(current)}개" if checks(current) is not None else "—", delta(checks(base), checks(current))),
        ("AI 판단", f"{_count(base.get('reviews'))}회" if "reviews" in base else "—",
         f"{_count(current.get('reviews'))}회" if "reviews" in current else "—", delta(base.get("reviews"), current.get("reviews"))),
    ]
    table = ('<table class="grid"><thead><tr><th>항목</th><th class="num">기준</th><th class="num">현재</th>'
             '<th class="num">변화</th></tr></thead><tbody>'
             + "".join(f'<tr><td>{escape(label)}</td><td class="num">{escape(before)}</td>'
                       f'<td class="num">{escape(after)}</td><td class="num">{escape(change)}</td></tr>'
                       for label, before, after, change in rows)
             + "</tbody></table>")
    count_cells = [("신규 결함", _count(counts.get("new"))), ("반복 결함", _count(counts.get("repeated"))),
                   ("관찰되지 않음", _count(counts.get("not_observed"))),
                   ("재현 검증으로 해결 확인", _count(counts.get("resolved_verified")))]
    count_html = ('<div class="reg-counts">' + "".join(
        f'<div class="reg-count"><b>{value}</b><span>{escape(label)}</span></div>' for label, value in count_cells) + '</div>')

    def list_block(title, key):
        entries = regression.get(key)
        if not isinstance(entries, list) or not entries:
            return ""
        items = []
        for item in entries[:30]:
            if isinstance(item, dict):
                name = _clean(item.get("title")) or "제목 없는 결함"
                status = "확인된 결함" if str(item.get("status") or "confirmed") == "confirmed" else "검토할 결함"
                items.append(f'<li>{escape(name)} <span class="small-note">· {status}</span></li>')
            else:
                items.append(f"<li>{escape(_clean(item))}</li>")
        if len(entries) > 30:
            items.append(f'<li class="small-note">외 {len(entries) - 30}건</li>')
        return f'<div class="list-block"><h4>{escape(title)}</h4><ul>{"".join(items)}</ul></div>'

    lists = "".join((list_block("신규 결함", "new"), list_block("반복 결함", "repeated"),
                     list_block("관찰되지 않은 결함", "not_observed"),
                     list_block("재현 검증으로 해결 확인", "resolved_verified")))
    lists_html = f'<div class="lists">{lists}</div>' if lists else ""
    triage_changes = regression.get("triage_changes") if isinstance(regression.get("triage_changes"), list) else []
    triage_html = (f'<p class="small-note" style="margin:12px 0 0">판정·심각도 변경 {len(triage_changes)}건</p>'
                   if triage_changes else "")
    return "기준 빌드 비교", "", head + table + count_html + triage_html + lists_html + _warnings_html(warnings)


def _environment_html(report):
    config = report.get("config") if isinstance(report.get("config"), dict) else {}
    build = report.get("build") if isinstance(report.get("build"), dict) else {}
    device = report.get("device") if isinstance(report.get("device"), dict) else {}
    missing = '<span class="untick">기록 없음</span>'

    def kv(label, value):
        return f"<div><dt>{escape(label)}</dt><dd>{value}</dd></div>"

    def text(mapping, key):
        value = mapping.get(key)
        return escape(str(value)) if value not in (None, "") else missing

    def code(mapping, key):
        value = mapping.get(key)
        return f"<code>{escape(str(value))}</code>" if value not in (None, "") else missing

    def mapped(mapping, key, labels):
        value = mapping.get(key)
        if value in (None, ""):
            return missing
        return escape(labels.get(str(value), str(value)))

    max_steps = config.get("max_steps")
    config_rows = [
        kv("앱 패키지", code(config, "package")),
        kv("시나리오", mapped(config, "scenario", _SCENARIO_LABELS)),
        kv("탐색 방식", mapped(config, "mode", _MODE_LABELS)),
        kv("페르소나", mapped(config, "persona", _PERSONA_LABELS)),
        kv("화면 환경", mapped(config, "profile", _PROFILE_LABELS)),
        kv("캡처 품질", mapped(config, "quality", _QUALITY_LABELS)),
        kv("탐색 횟수", f"최대 {_count(max_steps)}회" if max_steps not in (None, "") else missing),
        kv("빌드 라벨", escape(str(config.get("build_label") or build.get("label") or "")) if (config.get("build_label") or build.get("label")) else missing),
        kv("플랫폼", escape(str(config.get("platform") or "android"))),
    ]
    goal = str(config.get("goal") or "").strip()
    goal_html = f'<h4 class="sub">사용자 지정 목표</h4><p class="goal-text">{escape(goal)}</p>' if goal else ""
    build_rows = [
        kv("버전 이름", text(build, "versionName")),
        kv("버전 코드", text(build, "versionCode")),
        kv("설치·갱신 시각", escape(_android_time(build.get("lastUpdateTime"))) if build.get("lastUpdateTime") else missing),
        kv("APK 다이제스트", code(build, "apkDigest")),
        kv("빌드 라벨", text(build, "label")),
    ]
    device_rows = []
    if device:
        device_rows = [
            kv("기기명", text(device, "model")),
            kv("Android 버전", text(device, "android")),
            kv("화면 크기", text(device, "size")),
            kv("화면 밀도", text(device, "density")),
            kv("플랫폼", text(device, "platform")),
        ]
    else:
        device_rows = [kv("기기 상세", missing)]
    execution_rows = [
        kv("실행 ID", code(report, "id")),
        kv("시작", escape(_when(report.get("started_at")))),
        kv("종료", escape(_when(report.get("finished_at")))),
        kv("경과 시간", escape(_duration(report.get("duration_ms")))),
    ]
    if report.get("batch_id"):
        execution_rows.append(kv("배치 ID", code(report, "batch_id")))
    if report.get("replay_of"):
        execution_rows.append(kv("재현 대상", code(report, "replay_of")))
    if report.get("replayed_finding_index") is not None:
        execution_rows.append(kv("재현한 결함", f"{_count(report.get('replayed_finding_index')) + 1}번째 결함"))
    return ('<div class="env-grid"><div class="env-col">'
            f'<h3 class="env-title">실행 구성</h3><dl class="kv">{"".join(config_rows)}</dl>{goal_html}'
            f'<h3 class="env-title">빌드 정보</h3><dl class="kv">{"".join(build_rows)}</dl></div>'
            f'<div class="env-col"><h3 class="env-title">기기</h3><dl class="kv">{"".join(device_rows)}</dl>'
            f'<h3 class="env-title">실행 기록</h3><dl class="kv">{"".join(execution_rows)}</dl></div></div>')


def html_report(report, directory=None):
    report = report if isinstance(report, dict) else {}
    config = report.get("config") if isinstance(report.get("config"), dict) else {}
    events = report.get("events") if isinstance(report.get("events"), list) else []
    metrics = summary(report)
    reviews = [event for event in events if isinstance(event, dict) and event.get("type") == "review"]
    findings = [event for event in events if isinstance(event, dict) and event.get("type") == "finding"]
    cache = {}
    directory = Path(directory) if directory is not None else None
    status = str(report.get("status") or "idle")
    status_label = _STATUS_LABELS.get(status, status)
    status_css = status if status in {"completed", "failed", "stopped", "inconclusive", "interrupted"} else "other"
    report_id = str(report.get("id") or "기록 없음")
    package = str(config.get("package") or "앱 정보 없음")
    build = report.get("build") if isinstance(report.get("build"), dict) else {}

    labels, first_done = _checkpoint_progress(report, reviews)
    checkpoint_html, done, total = _checkpoints_section(labels, first_done, metrics)
    actions = _count(metrics.get("actions"))
    confirmed = _count(metrics.get("confirmed"))
    suspected = max(0, len(findings) - confirmed)
    review_count = len(reviews)
    limit = _count(config.get("max_steps"))

    kpis = [f'<div class="kpi"><dt>경과 시간</dt><dd>{escape(_duration(metrics.get("duration_ms")))}</dd>'
            + (f'<small>시작 {escape(_when(report.get("started_at")))}</small>' if report.get("started_at") else "")
            + '</div>',
            f'<div class="kpi"><dt>수행 행동</dt><dd>{actions} / {limit if limit else "—"}</dd>'
            f'<small>방문 화면 {_count(metrics.get("visited_screens"))}개</small></div>']
    if total:
        kpis.append(f'<div class="kpi"><dt>체크포인트</dt><dd>{done} / {total}</dd>'
                    f'<small>{round(done / total * 100)}% 확인</small></div>')
    kpi_note = f"확인 {confirmed} · 검토 필요 {suspected}" if (confirmed or suspected) else "보고된 결함 없음"
    kpis.append(f'<div class="kpi"><dt>결함</dt><dd>{len(findings)}건</dd><small>{escape(kpi_note)}</small></div>')
    if review_count or str(config.get("mode") or "") == "gemini":
        average = round(_count(metrics.get("decision_ms")) / review_count) if review_count else None
        kpis.append(f'<div class="kpi"><dt>AI 판단</dt><dd>{review_count}회</dd>'
                    f'<small>{escape(f"평균 {_duration(average)}" if average is not None else "판단 기록 없음")}</small></div>')
    else:
        mode_label = _MODE_LABELS.get(str(config.get("mode") or ""), str(config.get("mode") or "—"))
        kpis.append(f'<div class="kpi"><dt>탐색 방식</dt><dd>{escape(mode_label)}</dd><small>규칙 기반 행동 선택</small></div>')
    discovered = _count(metrics.get("discovered_targets"))
    if discovered:
        kpis.append(f'<div class="kpi"><dt>조작 대상</dt><dd>{_count(metrics.get("attempted_targets"))} / {discovered}</dd>'
                    f'<small>시도 / 발견</small></div>')

    error_event = next((event for event in events if isinstance(event, dict) and event.get("type") == "error"), None)
    verdict, verdict_note = _verdict_text(report, metrics, findings, error_event)
    verdict_html = f'<p class="verdict">{escape(verdict)}</p>'
    if verdict_note:
        verdict_html += f'<p class="verdict-note">{escape(verdict_note)}</p>'
    if status == "failed" and error_event and error_event.get("message"):
        verdict_html += f'<div class="alert"><b>오류</b>{escape(_clean(error_event.get("message")))}</div>'

    build_label = _clean(config.get("build_label") or build.get("label"))
    version = _clean(build.get("versionName"))
    if version and not version.lower().startswith("v"):
        version = f"v{version}"
    scenario = _SCENARIO_LABELS.get(str(config.get("scenario") or ""), _clean(config.get("scenario")))
    subtitle = " · ".join(dict.fromkeys(part for part in (scenario, version, build_label) if part))
    stamp_when = _when(report.get("finished_at") or report.get("started_at")) if (report.get("finished_at") or report.get("started_at")) else "기록 시각 없음"
    masthead = ('<header class="masthead"><div class="brand-row">'
                f'<div class="brand">{_GHOST_MARK}<span>GHOST USER</span></div>'
                '<div class="doc-kind">TEST REPORT · 자동 QA 테스트 보고서</div></div>'
                f'<div class="title-row"><div><p class="eyebrow">앱 패키지</p><h1>{escape(package)}</h1>'
                + (f'<p class="subtitle">{escape(subtitle)}</p>' if subtitle else "") +
                f'</div><div class="stamp {status_css}"><strong>{escape(status_label)}</strong>'
                f'<small>{escape(stamp_when)}</small></div></div>'
                f'<div class="meta-line"><span><b>실행 ID</b><code>{escape(report_id)}</code></span>'
                f'<span><b>시작</b>{escape(_when(report.get("started_at")))}</span>'
                f'<span><b>종료</b>{escape(_when(report.get("finished_at")))}</span>'
                f'<span><b>경과</b>{escape(_duration(metrics.get("duration_ms")))}</span></div></header>')

    sections = [("요약", "", _overview_html(findings, labels, first_done)),
                ("결함", f"{len(findings)}건", _findings_html(findings, directory, cache))]
    if checkpoint_html:
        sections.append(("체크포인트", f"{done} / {total} 확인", checkpoint_html))
    timeline_note = f"행동 {actions}회" + (f" · 판단 {review_count}회" if review_count else "")
    sections.append(("탐색 기록", timeline_note, _timeline_html(report, findings, labels, directory, cache)))
    regression = _regression_section(report)
    if regression:
        sections.append(regression)
    notes_html, note_count = _notes_section(report)
    if notes_html:
        sections.append(("실행 메모", f"{note_count}건", notes_html))
    sections.append(("실행 환경", "", _environment_html(report)))

    body_sections = []
    for number, (heading, note, content) in enumerate(sections, 1):
        classes = {"결함": "findings", "실행 환경": "env"}
        css = f' class="{classes[heading]}"' if heading in classes else ""
        body_sections.append(f'<section{css}><div class="sec-head"><span class="sec-no">{number:02d}</span>'
                             f'<h2>{escape(heading)}</h2><span class="sec-note">{escape(note)}</span></div>'
                             f'{content}</section>')
    toolbar = ('<div class="toolbar"><p><b>인쇄용 보고서</b> · 브라우저 인쇄 대화상자에서 대상을 ‘PDF로 저장’으로 선택하면 '
               'PDF로 보관할 수 있습니다. 화면 캡처와 서식이 파일에 포함되어 오프라인에서도 열립니다.</p>'
               '<button class="btn" type="button" onclick="window.print()">인쇄 / PDF로 저장</button></div>')
    generated = datetime.now().astimezone().strftime("%Y. %m. %d. %H:%M")
    footer = (f'<footer class="doc-foot"><span>Ghost User · 로컬 자동 QA 테스트 보고서</span>'
              f'<span>실행 {escape(report_id)}</span><span>생성 {escape(generated)}</span></footer>')
    html = ('<!doctype html>\n<html lang="ko">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f'<title>Ghost User 테스트 보고서 · {escape(package)}</title>\n'
            f'<style>{_REPORT_CSS}</style>\n</head>\n<body>\n<div class="page">\n'
            f'{toolbar}{masthead}{verdict_html}<dl class="kpis">{"".join(kpis)}</dl>'
            f'{"".join(body_sections)}{footer}</div>\n</body>\n</html>\n')
    return html.encode("utf-8")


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
