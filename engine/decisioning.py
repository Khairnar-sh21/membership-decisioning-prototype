"""Member experience decisioning engine.

``decide()`` turns membership data into the experience contract that consuming
product teams render. Rules R1-R12 are described in docs/capability-spec.md.
Every rule records a line in the decision trace so any outcome can be explained.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Optional

from .repository import Repository

CONTRACT_VERSION = "1.1"


class MemberNotFound(Exception):
    pass


@dataclass
class Trace:
    lines: list[dict] = field(default_factory=list)

    def add(self, rule: str, outcome: str, detail: str) -> None:
        self.lines.append({"rule": rule, "outcome": outcome, "detail": detail})


def _d(value: Optional[str]) -> Optional[date]:
    return date.fromisoformat(value) if value else None


def _covers(start: Optional[date], end: Optional[date], on: date) -> bool:
    return (start is None or start <= on) and (end is None or on <= end)


def age_on(dob: date, on: date) -> int:
    return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))


def _earliest(*dates: Optional[date]) -> Optional[date]:
    real = [d for d in dates if d is not None]
    return min(real) if real else None


def grant_status(grant: Optional[dict], viewer_id: str, member_age: int, as_of: date) -> tuple[bool, str]:
    """Is this proxy grant valid on this date? Used by R1 (viewing) and R12 (profile list)."""
    if grant is None:
        return False, f"Viewer {viewer_id} has no proxy grant for this member"
    if not _covers(_d(grant["grantedOn"]), _d(grant.get("expiresOn")), as_of):
        return False, f"Proxy grant for {viewer_id} is outside its valid dates"
    if grant["type"] == "PARENT_OF_MINOR" and member_age >= 18:
        return False, "Parent-of-minor grant ended when the member turned 18"
    return True, f"{grant['type']} grant for {viewer_id} is active"


def active_admission(member: dict, as_of: date) -> Optional[dict]:
    """R11 input: an admission covering the date (dischargedOn is null while still admitted)."""
    for adm in member.get("admissions", []):
        if _covers(_d(adm["admittedOn"]), _d(adm.get("dischargedOn")), as_of):
            return adm
    return None


def decide(
    repo: Repository,
    member_id: str,
    as_of: Optional[date] = None,
    viewer_id: Optional[str] = None,
    include_trace: bool = False,
) -> dict:
    as_of = as_of or date.today()
    viewer_id = viewer_id or member_id
    member = repo.get_member(member_id)
    if member is None:
        raise MemberNotFound(member_id)

    catalog = repo.get_catalog()
    precedence: list[str] = catalog["sourcePrecedence"]
    trace = Trace()
    age = age_on(_d(member["dateOfBirth"]), as_of)
    trace.add("INPUT", "info", f"Member {member_id}, age {age}, state {member['state']}, as of {as_of.isoformat()}")

    # R1 Viewer authorization ------------------------------------------------
    relationship = "SELF"
    if viewer_id != member_id:
        relationship = "PROXY"
        grant = next((g for g in member.get("proxyGrants", []) if g["viewerId"] == viewer_id), None)
        valid, reason = grant_status(grant, viewer_id, age, as_of)
        trace.add("R1", "pass" if valid else "fail", reason)
        if not valid:
            return _envelope(member_id, viewer_id, relationship, as_of, catalog, access="DENIED",
                             restrictions=[{"code": "PROXY_NOT_AUTHORIZED", "detail": reason}],
                             trace=trace if include_trace else None)
    else:
        trace.add("R1", "pass", "Member is viewing their own record")

    # R2 / R3 Active memberships ----------------------------------------------
    active: list[dict] = []   # memberships that grant entitlements today
    lapsed: list[dict] = []   # ended memberships that may still qualify for continuity of care
    for m in member["memberships"]:
        client = repo.get_client(m["clientId"])
        if client is None:
            trace.add("R2", "fail", f"Unknown client {m['clientId']}; membership ignored")
            continue
        key = f"{client['populationType']}:{m['role']}"
        m_start, m_end = _d(m["effectiveFrom"]), _d(m.get("effectiveTo"))
        c_start, c_end = _d(client["contract"]["start"]), _d(client["contract"].get("end"))
        end = _earliest(m_end, c_end)
        record = {"membership": m, "client": client, "sourceKey": key, "endsOn": end}

        if m["role"] == "dependent" and not client["dependentsEligible"]:
            trace.add("R3", "fail", f"{client['displayName']} does not cover dependents; membership ignored")
            continue
        if _covers(m_start, m_end, as_of) and _covers(c_start, c_end, as_of):
            active.append(record)
            trace.add("R2", "pass", f"{client['displayName']} ({m['role']}) is active"
                      + (f" until {end.isoformat()}" if end else ""))
        else:
            lapsed.append(record)
            trace.add("R2", "fail", f"{client['displayName']} ({m['role']}) is not active on {as_of.isoformat()}"
                      + (f" (ended {end.isoformat()})" if end and end < as_of else ""))

    def rank(rec: dict) -> int:
        k = rec["sourceKey"]
        return precedence.index(k) if k in precedence else len(precedence)

    active.sort(key=rank)

    # R4 Entitlements stack ----------------------------------------------------
    features: set[str] = set()
    program_sources: dict[str, list[dict]] = {}
    for rec in active:
        features.update(rec["client"]["entitlements"]["features"])
        for p in rec["client"]["entitlements"]["programs"]:
            program_sources.setdefault(p, []).append(rec)
    trace.add("R4", "info", f"Combined entitlements from {len(active)} active membership(s): "
              f"{len(features)} feature(s), {len(program_sources)} program(s)")

    # R6 Sponsor attribution ---------------------------------------------------
    programs: dict[str, dict] = {}
    for pid, sources in program_sources.items():
        sponsor = sources[0]  # already sorted by precedence
        programs[pid] = {"programId": pid, "sponsorClientId": sponsor["client"]["clientId"],
                         "availableUntil": sponsor["endsOn"].isoformat() if sponsor["endsOn"] else None,
                         "basis": "ENTITLED"}
        if len(sources) > 1:
            others = ", ".join(s["client"]["displayName"] for s in sources[1:])
            trace.add("R6", "info", f"{pid}: offered by {len(sources)} memberships; attributed to "
                      f"{sponsor['client']['displayName']} by precedence (also via {others})")

    # R5 Continuity of care ----------------------------------------------------
    enrollments = {e["programId"]: _d(e["startedOn"]) for e in member.get("enrollments", [])}
    for rec in lapsed:
        grace = rec["client"].get("gracePeriodDays", 0)
        end = rec["endsOn"]
        if not grace or end is None or end >= as_of:
            continue
        grace_end = end + timedelta(days=grace)
        for pid in rec["client"]["entitlements"]["programs"]:
            started = enrollments.get(pid)
            if pid in programs or started is None or started > end:
                continue
            if as_of <= grace_end:
                programs[pid] = {"programId": pid, "sponsorClientId": rec["client"]["clientId"],
                                 "availableUntil": grace_end.isoformat(), "basis": "CONTINUITY_OF_CARE"}
                trace.add("R5", "pass", f"{pid}: started {started.isoformat()} before "
                          f"{rec['client']['displayName']} ended; kept until {grace_end.isoformat()} ({grace}-day grace)")
            else:
                trace.add("R5", "fail", f"{pid}: grace period ended {grace_end.isoformat()}")

    # R7 Item conditions (age, state) -----------------------------------------
    def eligible(item_id: str, spec: dict, kind: str) -> bool:
        if age < spec.get("minAge", 0):
            trace.add("R7", "fail", f"{kind} {item_id} requires age {spec['minAge']}+; member is {age}")
            return False
        if spec.get("requiresActiveAdmission"):
            adm = active_admission(member, as_of)
            if adm is None:
                trace.add("R11", "fail", f"{kind} {item_id} shows only during a hospital admission; "
                          "member is not currently admitted")
                return False
            trace.add("R11", "pass", f"{kind} {item_id} shown: admitted to {adm['facility']} on {adm['admittedOn']} "
                      "(decided by admission status, not by network or Wi-Fi)")
        states = spec.get("requiresStates")
        if states and member["state"] not in states:
            trace.add("R7", "fail", f"{kind} {item_id} is only available in {', '.join(states)}; "
                      f"member is in {member['state']}")
            return False
        return True

    features = {f for f in features if f in catalog["features"] and eligible(f, catalog["features"][f], "Feature")}
    programs = {p: v for p, v in programs.items() if eligible(p, catalog["programs"][p], "Program")}

    # R8 Adolescent proxy restriction -----------------------------------------
    restrictions: list[dict] = []
    band = catalog["adolescentProxyAge"]
    if relationship == "PROXY" and band["min"] <= age <= band["max"]:
        withheld = sorted(f for f in features if catalog["features"][f].get("adolescentConfidential"))
        if withheld:
            features -= set(withheld)
            restrictions.append({"code": "ADOLESCENT_PROXY", "affects": withheld,
                                 "detail": "Some information is private for members aged 13-17 when viewed by a proxy"})
            trace.add("R8", "pass", f"Proxy viewing a {age}-year-old: withheld {', '.join(withheld)}")

    # R9 Branding --------------------------------------------------------------
    banner = {"key": "banner.default", "sponsorDisplayName": None}
    for rec in active:
        if rec["client"]["populationType"] != "PATIENT" and rec["client"].get("branding"):
            banner = {"key": rec["client"]["branding"]["homeBannerKey"],
                      "sponsorDisplayName": rec["client"]["displayName"]}
            trace.add("R9", "info", f"Home banner from {rec['client']['displayName']} (highest precedence)")
            break

    # R12 Profiles the signed-in member can switch to ---------------------------
    profiles: list[dict] = []
    if relationship == "SELF":
        profiles.append({"memberId": member_id, "firstName": member["displayName"].split()[0],
                         "relationship": "SELF", "access": "FULL", "validUntil": None})
        for other, grant in repo.find_proxy_grants_for(member_id):
            other_age = age_on(_d(other["dateOfBirth"]), as_of)
            ok, why = grant_status(grant, member_id, other_age, as_of)
            if not ok:
                trace.add("R12", "fail", f"Profile {other['memberId']} not offered: {why}")
                continue
            limited = band["min"] <= other_age <= band["max"]
            until = _d(grant.get("expiresOn"))
            if grant["type"] == "PARENT_OF_MINOR":
                eighteenth = _d(other["dateOfBirth"]).replace(year=_d(other["dateOfBirth"]).year + 18)
                until = _earliest(until, eighteenth - timedelta(days=1))
            profiles.append({"memberId": other["memberId"], "firstName": other["displayName"].split()[0],
                             "relationship": grant["type"], "access": "LIMITED" if limited else "FULL",
                             "validUntil": until.isoformat() if until else None})
            trace.add("R12", "pass", f"Can switch to {other['memberId']} ({grant['type']}, "
                      f"{'limited: member is ' + str(other_age) if limited else 'full'} access)")

    return _envelope(
        member_id, viewer_id, relationship, as_of, catalog, access="GRANTED", profiles=profiles,
        populations=sorted({rec["client"]["populationType"] for rec in active}),
        features=features, programs=programs, banner=banner, restrictions=restrictions,
        trace=trace if include_trace else None,
    )


def _envelope(member_id, viewer_id, relationship, as_of, catalog, access, populations=None,
              features=None, programs=None, banner=None, restrictions=None, trace=None, profiles=None) -> dict:
    features = features or set()
    programs = programs or {}
    fcat, pcat = catalog["features"], catalog["programs"]
    ordered_features = sorted(features, key=lambda f: fcat[f]["navOrder"])

    # R10 Navigation -----------------------------------------------------------
    navigation = [{"id": f, "label": fcat[f]["label"], "route": fcat[f]["route"], "order": fcat[f]["navOrder"]}
                  for f in ordered_features]
    program_list = [dict(v, displayName=pcat[p]["displayName"]) for p, v in sorted(programs.items())]
    if program_list:
        navigation.append({"id": "programs", "label": "Programs", "route": "/programs", "order": 100,
                           "children": [{"id": p["programId"], "label": p["displayName"],
                                         "route": f"/programs/{p['programId']}"} for p in program_list]})

    return {
        "contractVersion": CONTRACT_VERSION,
        "rulesetVersion": catalog["rulesetVersion"],
        "memberId": member_id,
        "viewer": {"viewerId": viewer_id, "relationship": relationship},
        "asOf": as_of.isoformat(),
        "access": access,
        "populations": populations or [],
        "features": ordered_features,
        "programs": program_list,
        "navigation": navigation,
        "content": {"homeBanner": banner or {"key": "banner.default", "sponsorDisplayName": None}},
        "restrictions": restrictions or [],
        "profiles": profiles or [],
        "trace": trace.lines if trace else None,
    }
