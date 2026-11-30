import copy
import json
from datetime import date

import pytest

from engine import JsonRepository, MemberNotFound, decide
from engine.scenarios import load_scenarios, run_scenario

REPO = JsonRepository()
SCENARIOS = load_scenarios()


@pytest.mark.parametrize("scenario", SCENARIOS, ids=[s["id"] for s in SCENARIOS])
def test_acceptance(scenario):
    _, fails = run_scenario(REPO, scenario)
    assert not fails, f"{scenario['id']} {scenario['title']}: " + "; ".join(fails)


def test_unknown_member_is_not_found():
    with pytest.raises(MemberNotFound):
        decide(REPO, "M999", date(2026, 11, 26))


def test_contract_shape_and_trace_is_opt_in():
    out = decide(REPO, "M003", date(2026, 11, 26))
    assert out["contractVersion"] == "1.1"
    assert out["trace"] is None
    for key in ["memberId", "viewer", "asOf", "access", "populations", "features",
                "programs", "navigation", "content", "restrictions", "profiles"]:
        assert key in out
    traced = decide(REPO, "M003", date(2026, 11, 26), include_trace=True)
    assert traced["trace"] and all({"rule", "outcome", "detail"} <= set(t) for t in traced["trace"])


def assert_only_sponsors_named(repo, member_id, as_of):
    """Privacy rule: an organization may appear in the app's response only if it sponsors
    a returned program or the home banner. Every other organization the member belongs to
    must stay hidden. This checks the rule itself, so it holds under any precedence order."""
    member = repo.get_member(member_id)
    out = decide(repo, member_id, as_of)
    text = json.dumps({k: v for k, v in out.items() if k != "trace"})
    allowed_ids = {p["sponsorClientId"] for p in out["programs"]}
    banner_sponsor = out["content"]["homeBanner"]["sponsorDisplayName"]
    for m in member["memberships"]:
        client = repo.get_client(m["clientId"])
        if client["clientId"] in allowed_ids or client["displayName"] == banner_sponsor:
            continue
        assert client["clientId"] not in text, f"{member_id}: non-sponsor {client['clientId']} leaked"
        assert client["displayName"] not in text, f"{member_id}: non-sponsor {client['displayName']} leaked"
    return out


@pytest.mark.parametrize("member_id", [m["memberId"] for m in REPO.list_members()])
def test_output_only_names_sponsoring_clients(member_id):
    assert_only_sponsors_named(REPO, member_id, date(2026, 11, 26))


def test_privacy_rule_holds_when_precedence_changes():
    """Move Quality Alliance to the top: Northstar now legitimately sponsors Help Me Decide,
    so it may be named, and the privacy rule must still pass."""
    repo = JsonRepository()
    repo._catalog = copy.deepcopy(repo._catalog)
    order = repo._catalog["sourcePrecedence"]
    order.insert(0, order.pop(order.index("QUALITY_ALLIANCE:subscriber")))
    out = assert_only_sponsors_named(repo, "M006", date(2026, 11, 26))
    sponsors = {p["programId"]: p["sponsorClientId"] for p in out["programs"]}
    assert sponsors["help_me_decide"] == "qa-northstar"


def test_navigation_lists_programs_in_one_section():
    out = decide(REPO, "M006", date(2026, 11, 26))
    programs_nav = [n for n in out["navigation"] if n["id"] == "programs"]
    assert len(programs_nav) == 1
    assert {c["id"] for c in programs_nav[0]["children"]} == {p["programId"] for p in out["programs"]}


def test_proxy_view_never_lists_the_members_own_profiles():
    """Privacy: a proxy must not see who else the member can act for."""
    out = decide(REPO, "M003", date(2026, 11, 26), viewer_id=None)
    assert any(p["memberId"] == "M004" for p in out["profiles"])
    proxied = decide(REPO, "M004", date(2026, 11, 26), viewer_id="M003")
    assert proxied["profiles"] == []
