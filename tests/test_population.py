"""Rule checks across the ~1,000 Synthea-generated members.

The acceptance tests prove each rule on a hand-picked example. These tests check
that the same rules hold for every member of a realistic population, on several
dates, including the Dec 31 contract boundary.
"""
from datetime import date

import pytest

from engine import JsonRepository, age_on, decide
from engine.decisioning import active_admission

from .test_acceptance import assert_only_sponsors_named

REPO = JsonRepository(dataset="synthea")
MEMBERS = REPO.list_members()
CATALOG = REPO.get_catalog()
DATES = [date(2026, 11, 26), date(2026, 12, 31), date(2027, 1, 1)]

pytestmark = pytest.mark.skipif(not MEMBERS, reason="Synthea population not generated; run scripts/import_synthea.py")


def test_population_is_loaded():
    assert len(MEMBERS) >= 500
    assert all(m["memberId"].startswith("S") for m in MEMBERS)


@pytest.mark.parametrize("as_of", DATES, ids=str)
def test_every_member_gets_a_valid_decision(as_of):
    for m in MEMBERS:
        out = decide(REPO, m["memberId"], as_of)
        assert out["access"] == "GRANTED"
        assert "PATIENT" in out["populations"], f"{m['memberId']} lost the patient population"


@pytest.mark.parametrize("as_of", DATES, ids=str)
def test_age_limits_hold_for_everyone(as_of):
    """R7: nobody gets an item below its minimum age."""
    for m in MEMBERS:
        age = age_on(date.fromisoformat(m["dateOfBirth"]), as_of)
        out = decide(REPO, m["memberId"], as_of)
        for f in out["features"]:
            assert age >= CATALOG["features"][f].get("minAge", 0), f"{m['memberId']} ({age}) got {f}"
        for p in out["programs"]:
            assert age >= CATALOG["programs"][p["programId"]].get("minAge", 0), f"{m['memberId']} ({age}) got {p['programId']}"


@pytest.mark.parametrize("as_of", DATES, ids=str)
def test_hospital_stay_matches_admission_status(as_of):
    """R11: the hospital stay section appears if and only if the member is admitted."""
    for m in MEMBERS:
        out = decide(REPO, m["memberId"], as_of)
        assert ("hospital_stay" in out["features"]) == (active_admission(m, as_of) is not None), m["memberId"]


def test_every_program_has_one_sponsor_the_member_belongs_to():
    """R6: each program is credited to exactly one of the member's own clients."""
    for m in MEMBERS:
        mine = {ms["clientId"] for ms in m["memberships"]}
        out = decide(REPO, m["memberId"], date(2026, 11, 26))
        ids = [p["programId"] for p in out["programs"]]
        assert len(ids) == len(set(ids))
        for p in out["programs"]:
            assert p["sponsorClientId"] in mine


def test_only_sponsoring_clients_are_named_for_anyone():
    for m in MEMBERS:
        assert_only_sponsors_named(REPO, m["memberId"], date(2026, 11, 26))


def test_teen_profiles_are_always_limited():
    """R12: a caregiver's profile list marks every 13-17-year-old as LIMITED."""
    as_of = date(2026, 11, 26)
    by_id = {m["memberId"]: m for m in MEMBERS}
    checked = 0
    for m in MEMBERS:
        for prof in decide(REPO, m["memberId"], as_of)["profiles"][1:]:
            age = age_on(date.fromisoformat(by_id[prof["memberId"]]["dateOfBirth"]), as_of)
            assert (prof["access"] == "LIMITED") == (13 <= age <= 17)
            checked += 1
    assert checked > 0


def test_proxies_of_teens_never_see_confidential_features():
    """R8 for every parent-teen pair in the population."""
    as_of = date(2026, 11, 26)
    confidential = {f for f, spec in CATALOG["features"].items() if spec.get("adolescentConfidential")}
    pairs = 0
    for m in MEMBERS:
        age = age_on(date.fromisoformat(m["dateOfBirth"]), as_of)
        if not 13 <= age <= 17:
            continue
        for g in m["proxyGrants"]:
            out = decide(REPO, m["memberId"], as_of, viewer_id=g["viewerId"])
            assert not confidential & set(out["features"])
            pairs += 1
    assert pairs > 0


def test_quality_alliance_access_ends_with_the_contract():
    """Northstar's contract ends Dec 31, 2026 with no grace period."""
    northstar = [m for m in MEMBERS if any(ms["clientId"] == "qa-northstar" for ms in m["memberships"])]
    assert northstar
    for m in northstar:
        before = decide(REPO, m["memberId"], date(2026, 12, 31))
        after = decide(REPO, m["memberId"], date(2027, 1, 1))
        assert "QUALITY_ALLIANCE" in before["populations"]
        assert "QUALITY_ALLIANCE" not in after["populations"]
        assert "care_manager_messaging" not in after["features"]
