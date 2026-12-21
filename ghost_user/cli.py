"""Headless Ghost User runner for local CI and self-hosted Android runners."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from .engine import Config, PROFILES, SCENARIOS
from .reports import compare_reports, read_report
from .server import Session


def main():
    parser = argparse.ArgumentParser(description="Ghost User headless Android testing")
    parser.add_argument("--serial", required=True)
    parser.add_argument("--package", required=True)
    parser.add_argument("--scenario", choices=SCENARIOS, default="general")
    parser.add_argument("--suite", nargs="+", choices=SCENARIOS, help="Run scenarios sequentially")
    parser.add_argument("--goal", default="", help="Custom test goal (requires --scenario custom)")
    parser.add_argument("--project", default="")
    parser.add_argument("--mode", choices=("gemini", "local"), default="gemini")
    parser.add_argument("--profile", choices=sorted(PROFILES), default="normal")
    parser.add_argument("--max-steps", type=int, default=10)
    parser.add_argument("--quality", choices=("fast", "full"), default="fast")
    parser.add_argument("--build-label", default="")
    parser.add_argument("--output", type=Path, default=Path("runs"))
    parser.add_argument("--baseline", help="Existing run ID in the output directory")
    parser.add_argument("--fail-on", choices=("confirmed", "suspected", "none"), default="confirmed")
    args = parser.parse_args()
    session = Session(args.output)
    if sys.platform == "darwin" and not os.getenv("GEMINI_API_KEY"):
        session.restore_credentials()
    configs = [Config.parse({"serial": args.serial, "package": args.package,
                           "scenario": scenario, "mode": args.mode, "profile": args.profile,
                           "quality": args.quality, "max_steps": args.max_steps, "persona": "curious",
                           "build_label": args.build_label, "goal": args.goal, "project": args.project})
               for scenario in (args.suite or [args.scenario])]
    exit_code = 0
    for config in configs:
        code = run_config(session, args, config)
        exit_code = max(exit_code, code)
        if code == 2:
            return 1
    return exit_code


def run_config(session, args, config):
    run = session.start(config)
    run_id = run["id"]
    try:
        while session.get(run_id)["status"] == "running":
            time.sleep(0.4)
    except KeyboardInterrupt:
        session.stop_run(run_id)
        while session.get(run_id)["status"] == "running":
            time.sleep(0.2)
        return 2
    report = session.get(run_id)
    print(json.dumps({"run_id": run_id, "status": report["status"],
                      "report": str(args.output / run_id / "report.json"),
                      "duration_ms": report.get("duration_ms")}, ensure_ascii=False))
    if args.baseline:
        comparison = compare_reports(read_report(args.output, args.baseline), report)
        (args.output / run_id / "regression.json").write_text(
            json.dumps(comparison, ensure_ascii=False, indent=2))
    findings = [event for event in report["events"] if event["type"] == "finding"]
    return 1 if report["status"] != "completed" or (
        args.fail_on == "suspected" and findings
    ) or (
        args.fail_on == "confirmed" and any(event.get("status") == "confirmed" for event in findings)
    ) else 0


if __name__ == "__main__":
    raise SystemExit(main())
