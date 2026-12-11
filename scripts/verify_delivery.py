"""核对课程交付结构和本轮证据；不把缺少录屏误报为代码失败。"""
from pathlib import Path
import json
import re
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
PLANNING = ROOT / "_bmad-output/planning-artifacts"
IMPLEMENTATION = ROOT / "_bmad-output/implementation-artifacts"


def main() -> int:
    checks = []

    def check(label, condition):
        checks.append((label, bool(condition)))

    for name in ["product-brief.md", "PRD.md", "architecture.md", "epics.md", "project-context.md"]:
        p = PLANNING / name
        check(name, p.is_file() and p.stat().st_size > 0)
    for name in ["decision-log.md", "retrospective.md", "README.md", "SUBMISSION.md"]:
        check(name, (ROOT / name).is_file())
    check("sprint-status", (IMPLEMENTATION / "sprint-status.yaml").is_file())
    stories = list(IMPLEMENTATION.glob("spec-[123]-*.md"))
    check("at least 12 stories", len(stories) >= 12)
    check("at least 3 epics", len(set(p.name.split("-")[1] for p in stories)) >= 3)
    adr = (PLANNING / "architecture.md").read_text(encoding="utf-8")
    check("at least 5 ADR with rejected alternatives", len(re.findall(r"^## ADR-", adr, re.M)) >= 5 and adr.count("被否决的备选方案") >= 5)
    context = (PLANNING / "project-context.md").read_text(encoding="utf-8")
    check("at least 8 implementation rules", len(re.findall(r"^### CTX-", context, re.M)) >= 8)
    decisions = (ROOT / "decision-log.md").read_text(encoding="utf-8")
    check("at least 15 decisions", len(re.findall(r"^## D-\d+", decisions, re.M)) >= 15)
    check("decision provenance", (ROOT / "docs/process/decision-provenance.md").is_file())
    xml = ET.parse(ROOT / "docs/evidence/test-runs/pytest-final-2026-11-30.xml").getroot()
    suites = [xml] if xml.tag == "testsuite" else list(xml.iter("testsuite"))
    check("recorded full regression passed", sum(int(x.get("tests", 0)) for x in suites) >= 218 and all(int(x.get("failures", 0)) == 0 and int(x.get("errors", 0)) == 0 for x in suites))
    runs = json.loads((ROOT / "docs/evidence/test-runs/concurrency-10-runs.json").read_text(encoding="utf-8"))
    check("10 independent-connection runs", len(runs) == 10 and all(x["exit_code"] == 0 for x in runs))
    for side in ["x", "y"]:
        events = json.loads((ROOT / f"docs/evidence/experiment-a-rerun/{side}-events.json").read_text(encoding="utf-8"))
        check(f"experiment {side} has submission and done events", any(x["event"] == "first_submission" for x in events) and any(x["event"] == "done" for x in events))
    check("15-story acceptance records", (ROOT / "docs/process/acceptance-records.md").is_file())
    for label, ok in checks:
        print(f"{'PASS' if ok else 'FAIL'} {label}")
    recording = ROOT / "video/讲解视频.mp4"
    print("Recording: " + ("team video present" if recording.is_file() else "not present in this checkout"))
    return 0 if all(ok for _, ok in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
