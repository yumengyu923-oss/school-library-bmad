# /// script
# requires-python = ">=3.10"
# dependencies = ["ruamel.yaml>=0.18"]
# ///
"""依据留存AC和回归证据逐Epic关闭技术验收；保留注释、原状态及执行者。"""
import argparse
from collections import Counter
from datetime import datetime, timezone, timedelta
import io
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from ruamel.yaml import YAML

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--epic", type=int, required=True, choices=[1, 2, 3])
    epic = parser.parse_args().epic
    evidence = json.loads((ROOT / "docs/evidence/process/acceptance-index.json").read_text(encoding="utf-8"))
    records = [x for x in evidence if x["story"].startswith(f"{epic}-")]
    assert records and all(x["result"] == "passed" for x in records)
    xml = ET.parse(ROOT / "docs/evidence/test-runs/pytest-final-2026-11-30.xml").getroot()
    cases = list(xml.iter("testcase"))
    assert len(cases) >= 218 and not list(xml.iter("failure")) and not list(xml.iter("error"))
    assert not list(xml.iter("skipped"))
    for record in records:
        for name in record["test_functions"]:
            assert any(c.get("classname", "").endswith(Path(record["test_file"]).stem) and
                       (c.get("name") == name or c.get("name", "").startswith(name + "[")) for c in cases)
    path = ROOT / "_bmad-output/implementation-artifacts/sprint-status.yaml"
    before = path.read_text(encoding="utf-8")
    yaml = YAML()
    yaml.preserve_quotes = True
    yaml.indent(mapping=2, sequence=4, offset=2)
    data = yaml.load(before)
    status = data["development_status"]
    keys = [k for k in status if re.match(rf"^{epic}-\d+-", k)]
    assert {"-".join(k.split("-")[:2]) for k in keys} == {r["story"] for r in records}
    transitions = []
    stamp = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")
    for key in keys:
        assert status[key] in ("review", "done"), (key, status[key])
        if status[key] == "review":
            transitions.append({"key": key, "from": "review", "to": "done", "time": stamp,
                                "executor": "Codex AI Integration", "acceptance_mode": "delegated-ai",
                                "evidence": "docs/process/acceptance-records.md"})
            status[key] = "done"
    assert all(status[k] == "done" for k in keys)
    status[f"epic-{epic}"] = "done"
    data["last_updated"] = datetime.now(timezone(timedelta(hours=8))).strftime("%m-%d-%Y %H:%M")
    data["acceptance_mode"] = "delegated-ai"
    data["acceptance_evidence"] = "docs/process/acceptance-records.md"
    data["recording_status"] = "excluded-by-user"
    stream = io.StringIO()
    yaml.dump(data, stream)
    after = stream.getvalue()
    assert Counter(x for x in before.splitlines() if x.lstrip().startswith("#")) == Counter(x for x in after.splitlines() if x.lstrip().startswith("#"))
    parsed = yaml.load(after)
    assert all(parsed["development_status"][k] == "done" for k in keys)
    temporary = path.with_suffix(".yaml.tmp")
    temporary.write_text(after, encoding="utf-8")
    temporary.replace(path)
    ledger = ROOT / "docs/evidence/process/story-transitions.json"
    events = json.loads(ledger.read_text(encoding="utf-8")) if ledger.exists() else []
    events.extend(transitions)
    ledger.write_text(json.dumps(events, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"epic": epic, "stories": len(keys), "transitions": len(transitions),
                      "acceptance_mode": "delegated-ai", "recording": "excluded-by-user"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
