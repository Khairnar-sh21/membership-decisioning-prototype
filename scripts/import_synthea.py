"""Turn Synthea output into a fictional membership population.

Synthea (https://github.com/synthetichealth/synthea, The MITRE Corporation, Apache 2.0)
generates realistic but fictional patients. Synthea knows nothing about employer
contracts, Quality Alliance relationships or proxy access, so this script layers
those on with seeded, illustrative rules (documented below and in docs/synthea-population.md).

    java -jar synthea-with-dependencies.jar -p 1000 -s 2026 -cs 2026 -r 20261126 Texas \
         --exporter.csv.export=true --exporter.fhir.export=false
    python scripts/import_synthea.py output/csv

Only the fields the rules need are imported: name, birth date, county, coverage *type*
and inpatient admission dates. Synthea's fake SSNs, addresses, income, diagnoses and
insurer names are deliberately left out (least data).
"""
from __future__ import annotations

import csv
import json
import random
import re
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "synthea" / "members.json"
AS_OF = date(2026, 11, 26)
SEED = 2026

# --- Illustrative assignment rates (assumptions, not BSW figures) ---------------
BSWH_EMPLOYEE_RATE = 0.05          # of commercially insured adults 18-64
EMPLOYER_CLIENT_RATE = 0.25        # of commercially insured adults 18-64
EMPLOYER_MIX = {"emp-lone-star-freight": 0.5, "emp-pecan-grove-cu": 0.25, "emp-hill-country-builders": 0.25}
QUALITY_ALLIANCE_RATE = 0.40       # of Medicare / dual-eligible members
PROGRAM_ENROLLMENT_RATE = 0.20     # of employer-client subscribers
CAREGIVER_RATE_65_PLUS = 0.25      # of members 65+ who have an authorized adult proxy
ADMISSION_HISTORY_FROM = date(2025, 1, 1)

GOVERNMENT = {"Medicare": "MEDICARE", "Dual Eligible": "MEDICARE", "Medicaid": "MEDICAID", "NO_INSURANCE": "NONE"}


def clean_name(first: str, last: str) -> str:
    strip = lambda s: re.sub(r"\d+", "", s)  # Synthea appends digits to mark names as synthetic
    return f"{strip(first)} {strip(last)} (synthetic)"


def age_on(dob: date, on: date) -> int:
    return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))


def rand_date(rng: random.Random, start: date, end: date) -> date:
    if end <= start:
        return start
    return start + timedelta(days=rng.randint(0, (end - start).days))


def main(csv_dir: str) -> int:
    src = Path(csv_dir)
    rng = random.Random(SEED)
    clients = {c["clientId"]: c for c in json.loads((ROOT / "data" / "clients.json").read_text())}
    catalog = json.loads((ROOT / "data" / "catalog.json").read_text())

    payer_names = {r["Id"]: r["NAME"] for r in csv.DictReader((src / "payers.csv").open())}
    coverage: dict[str, str] = {}
    for r in csv.DictReader((src / "payer_transitions.csv").open()):
        start, end = r["START_DATE"][:10], (r["END_DATE"][:10] or "9999-12-31")
        if start <= AS_OF.isoformat() <= end:
            coverage[r["PATIENT"]] = GOVERNMENT.get(payer_names.get(r["PAYER"], ""), "COMMERCIAL")

    admissions: dict[str, list[dict]] = defaultdict(list)
    for r in csv.DictReader((src / "encounters.csv").open()):
        if r["ENCOUNTERCLASS"] != "inpatient":
            continue
        admitted = date.fromisoformat(r["START"][:10])
        discharged = date.fromisoformat(r["STOP"][:10]) if r["STOP"] else None
        if admitted < ADMISSION_HISTORY_FROM or admitted > AS_OF:
            continue
        # A stay still in progress on the reference date has no discharge date yet.
        still_in = discharged is None or discharged > AS_OF
        admissions[r["PATIENT"]].append({
            "facility": "Fictional Medical Center",
            "admittedOn": admitted.isoformat(),
            "dischargedOn": None if still_in else discharged.isoformat(),
        })

    people = []
    for r in csv.DictReader((src / "patients.csv").open()):
        if r["DEATHDATE"]:
            continue
        dob = date.fromisoformat(r["BIRTHDATE"])
        people.append({"synthea": r["Id"], "dob": dob, "age": age_on(dob, AS_OF),
                       "name": clean_name(r["FIRST"], r["LAST"]), "county": r["COUNTY"],
                       "coverage": coverage.get(r["Id"], "NONE")})
    people.sort(key=lambda p: p["synthea"])  # stable order for a reproducible seed

    members = []
    for i, p in enumerate(people, start=1):
        mid = f"S{i:04d}"
        p["memberId"] = mid
        patient_from = max(p["dob"], rand_date(rng, date(2010, 1, 1), date(2026, 6, 30)))
        members.append({
            "id": mid, "memberId": mid, "displayName": p["name"], "dateOfBirth": p["dob"].isoformat(),
            "state": "TX", "county": p["county"], "coverageType": p["coverage"],
            "memberships": [{"clientId": "bsw-patients", "role": "self",
                             "effectiveFrom": patient_from.isoformat(), "effectiveTo": None}],
            "enrollments": [], "proxyGrants": [],
            "admissions": sorted(admissions.get(p["synthea"], []), key=lambda a: a["admittedOn"]),
            "scenario": "Synthea-generated",
        })
    by_id = {m["memberId"]: m for m in members}

    def add_membership(member: dict, client_id: str, role: str, start: date) -> dict:
        client = clients[client_id]
        c_start = date.fromisoformat(client["contract"]["start"])
        c_end = client["contract"].get("end")
        m = {"clientId": client_id, "role": role, "effectiveFrom": max(start, c_start).isoformat(),
             "effectiveTo": c_end if client_id == "emp-pecan-grove-cu" else None}
        member["memberships"].append(m)
        return m

    # Employment-based memberships (commercially insured working-age adults)
    for p in people:
        m = by_id[p["memberId"]]
        if 18 <= p["age"] <= 64 and p["coverage"] == "COMMERCIAL":
            roll = rng.random()
            if roll < BSWH_EMPLOYEE_RATE:
                add_membership(m, "bswh-employees", "subscriber", rand_date(rng, date(2015, 1, 1), date(2026, 9, 30)))
            elif roll < BSWH_EMPLOYEE_RATE + EMPLOYER_CLIENT_RATE:
                client_id = rng.choices(list(EMPLOYER_MIX), weights=list(EMPLOYER_MIX.values()))[0]
                ms = add_membership(m, client_id, "subscriber", rand_date(rng, date(2024, 1, 1), date(2026, 9, 30)))
                programs = [pid for pid in clients[client_id]["entitlements"]["programs"]
                            if p["age"] >= catalog["programs"][pid].get("minAge", 0)]
                if programs and rng.random() < PROGRAM_ENROLLMENT_RATE:
                    last = date.fromisoformat(ms["effectiveTo"]) - timedelta(days=1) if ms["effectiveTo"] else date(2026, 11, 1)
                    m["enrollments"].append({"programId": rng.choice(programs),
                                             "startedOn": rand_date(rng, date.fromisoformat(ms["effectiveFrom"]), last).isoformat()})
        # Quality Alliance relationship for Medicare-covered members
        if p["coverage"] == "MEDICARE" and rng.random() < QUALITY_ALLIANCE_RATE:
            add_membership(m, "qa-northstar", "subscriber", date(2026, 1, 1))

    # Households: each minor gets a parent (same county when possible); dependents follow the parent's employer
    adults_by_county = defaultdict(list)
    for p in people:
        if 22 <= p["age"] <= 55:
            adults_by_county[p["county"]].append(p["memberId"])
    all_adults = [mid for ids in adults_by_county.values() for mid in ids]
    for p in people:
        if p["age"] >= 18:
            continue
        parent_id = rng.choice(adults_by_county.get(p["county"]) or all_adults)
        child, parent = by_id[p["memberId"]], by_id[parent_id]
        child["proxyGrants"].append({"viewerId": parent_id, "type": "PARENT_OF_MINOR",
                                     "grantedOn": p["dob"].isoformat(), "expiresOn": None})
        for pm in parent["memberships"]:
            if pm["clientId"].startswith("emp-") and pm["role"] == "subscriber":
                # Added even when the client doesn't cover dependents, so rule R3 has real cases to reject
                child["memberships"].append(dict(pm, role="dependent"))

    # Caregivers for some members 65+
    caregivers = [mid for mid in all_adults if by_id[mid]["dateOfBirth"] <= "1996-11-26"]
    for p in people:
        if p["age"] >= 65 and rng.random() < CAREGIVER_RATE_65_PLUS:
            granted = rand_date(rng, date(2023, 1, 1), date(2026, 10, 31))
            expires = rng.choice([None, rand_date(rng, date(2026, 12, 1), date(2028, 12, 31))])
            by_id[p["memberId"]]["proxyGrants"].append({
                "viewerId": rng.choice(caregivers), "type": "AUTHORIZED_ADULT",
                "grantedOn": granted.isoformat(), "expiresOn": expires.isoformat() if expires else None})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(members, indent=1))
    print(f"Wrote {len(members)} synthetic members to {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "output/csv"))
