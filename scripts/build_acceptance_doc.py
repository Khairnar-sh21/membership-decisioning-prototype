"""Write docs/acceptance-criteria.md from scenarios/acceptance.yaml.

    python scripts/build_acceptance_doc.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import JsonRepository  # noqa: E402
from engine.scenarios import load_scenarios, run_scenario  # noqa: E402


def main() -> int:
    repo = JsonRepository()
    rows = []
    for s in load_scenarios():
        _, fails = run_scenario(repo, s)
        when = s["when"]
        how = f"`{when['memberId']}` on {when['asOf']}" + (f", viewed by `{when['viewerId']}`" if when.get("viewerId") else "")
        rows.append(f"| {s['id']} | {s['title']} | {s['given']} | {how} | {s['then']} | {'Pass' if not fails else 'FAIL'} |")
    doc = [
        "# Acceptance criteria",
        "",
        "Each scenario is written as Given / When / Then and runs automatically (`python -m pytest`). "
        "The source is [`scenarios/acceptance.yaml`](../scenarios/acceptance.yaml); this page is generated from it "
        "with `python scripts/build_acceptance_doc.py`.",
        "",
        "| ID | Scenario | Given | When | Then | Result |",
        "| --- | --- | --- | --- | --- | --- |",
        *rows,
        "",
        "Beyond these 21 scenarios, `tests/test_population.py` checks the same rules for all 1,000 Synthea-generated "
        "members on several dates, and `tests/test_api.py` checks the API's behavior.",
        "",
    ]
    (ROOT / "docs" / "acceptance-criteria.md").write_text("\n".join(doc))
    print(f"Wrote docs/acceptance-criteria.md ({len(rows)} scenarios)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
