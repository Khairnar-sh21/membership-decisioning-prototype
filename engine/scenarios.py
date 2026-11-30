"""Load the acceptance scenarios and check them against the engine.

Shared by pytest (tests/test_acceptance.py) and the demo app, so the criteria
a stakeholder reads are exactly the ones that run.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import yaml

from .decisioning import decide
from .repository import Repository

SCENARIO_FILE = Path(__file__).resolve().parent.parent / "scenarios" / "acceptance.yaml"


def load_scenarios(path: Path = SCENARIO_FILE) -> list[dict]:
    return yaml.safe_load(path.read_text())


def run_scenario(repo: Repository, scenario: dict) -> tuple[dict, list[str]]:
    """Return the engine's output and a list of failed expectations (empty = pass)."""
    when = scenario["when"]
    out = decide(repo, when["memberId"], date.fromisoformat(when["asOf"]), when.get("viewerId"))
    exp = scenario["expect"]
    fails: list[str] = []
    features = set(out["features"])
    programs = {p["programId"]: p for p in out["programs"]}

    def check(cond: bool, msg: str) -> None:
        if not cond:
            fails.append(msg)

    if "access" in exp:
        check(out["access"] == exp["access"], f"access {out['access']} != {exp['access']}")
    if "relationship" in exp:
        check(out["viewer"]["relationship"] == exp["relationship"],
              f"relationship {out['viewer']['relationship']} != {exp['relationship']}")
    if "populations" in exp:
        check(out["populations"] == sorted(exp["populations"]), f"populations {out['populations']} != {exp['populations']}")
    for f in exp.get("features_include", []):
        check(f in features, f"feature {f} missing")
    for f in exp.get("features_exclude", []):
        check(f not in features, f"feature {f} should be withheld")
    if "features_exact" in exp:
        check(features == set(exp["features_exact"]), f"features {sorted(features)} != {exp['features_exact']}")
    if "programs_exact" in exp:
        check(set(programs) == set(exp["programs_exact"]), f"programs {sorted(programs)} != {exp['programs_exact']}")
    for p, sponsor in exp.get("sponsors", {}).items():
        check(programs.get(p, {}).get("sponsorClientId") == sponsor, f"{p} sponsor != {sponsor}")
    for p, until in exp.get("available_until", {}).items():
        check(programs.get(p, {}).get("availableUntil") == until, f"{p} availableUntil != {until}")
    for p, basis in exp.get("basis", {}).items():
        check(programs.get(p, {}).get("basis") == basis, f"{p} basis != {basis}")
    if "restriction_codes" in exp:
        codes = sorted(r["code"] for r in out["restrictions"])
        check(codes == sorted(exp["restriction_codes"]), f"restrictions {codes} != {exp['restriction_codes']}")
    profiles = {p["memberId"]: p for p in out.get("profiles", [])}
    if "profiles" in exp:
        got = {k: v["access"] for k, v in profiles.items()}
        check(got == exp["profiles"], f"profiles {got} != {exp['profiles']}")
    for mid, until in exp.get("profile_valid_until", {}).items():
        check(profiles.get(mid, {}).get("validUntil") == until, f"profile {mid} validUntil != {until}")
    if "banner_key" in exp:
        key = out["content"]["homeBanner"]["key"]
        check(key == exp["banner_key"], f"banner {key} != {exp['banner_key']}")
    return out, fails
