"""Generate the Azure Boards backlog CSV and the Monday.com OKR board CSV.

    python scripts/build_planning_files.py

Azure Boards: Boards > Work items > Import work items > choose devops/azure-boards-backlog.csv
  (Agile process; the Title 1/2/3 columns create the Epic > Feature > User Story tree).
Monday.com:   New board > Import data > Excel/CSV > choose monday/okr-board.csv,
  then group items by the "Objective" column.
"""
from __future__ import annotations

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def gwt(*lines: str) -> str:
    return "<br>".join(lines)


BACKLOG = [
    ("Epic", 1, "Member experience decisioning v1", "One trusted answer to 'what is this member eligible for and what should they see?' for every MyBSWHealth team.", "", "membership"),

    ("Feature", 2, "Membership foundation and data model", "Member document with embedded memberships, enrollments and proxy grants in Cosmos DB, partitioned by /memberId.", "", "membership;cosmos-db"),
    ("User Story", 3, "Read a member's full membership in one point read",
     "As the decisioning service, I need all of a member's memberships in one read so each decision costs ~1 RU.",
     gwt("Given a member document partitioned by /memberId",
         "When the service requests member M003",
         "Then it issues a single point read (id + partition key) and no cross-partition query",
         "And the read costs about 1 RU for a 1 KB document"), "cosmos-db"),
    ("User Story", 3, "Configure contract dates, dependent coverage and grace period per client",
     "As client support, I can set a client's contract window, whether dependents are covered, and a grace period.",
     gwt("Given Hill Country Builders does not cover dependents",
         "When a dependent's decision is requested",
         "Then no employer programs are returned (AC11)"), "configuration"),
    ("User Story", 3, "Keep a client-level view with the change feed",
     "Enabler: maintain a client-memberships view partitioned by /clientId so client-level jobs never slow down decisions.",
     gwt("Given a member gains or loses a client membership",
         "When the change feed processes the update",
         "Then the client-memberships view reflects it within 1 minute"), "cosmos-db;tech-debt"),

    ("Feature", 2, "Decisioning layer v1 (rules R1-R10)", "Deterministic rules with a decision trace; ruleset versioned independently of the API.", "", "decisioning"),
    ("User Story", 3, "Authorize self and proxy viewers",
     "As a parent or authorized adult, I can view a member's experience only with a valid proxy grant.",
     gwt("Given Maria has no grant for Ethan",
         "When Maria requests Ethan's experience",
         "Then access is DENIED with PROXY_NOT_AUTHORIZED (AC06)",
         "And an expired authorized-adult grant is also denied (AC13)"), "decisioning;privacy"),
    ("User Story", 3, "Stack entitlements and attribute each program to one sponsor",
     "As finance and client reporting, each program has exactly one sponsor chosen by precedence.",
     gwt("Given Aisha is a BSW employee, an employer dependent and a Quality Alliance member",
         "When her experience is decided",
         "Then Help Me Decide is attributed to the BSW employee benefit (AC09)"), "decisioning"),
    ("User Story", 3, "Continue programs in progress through the grace period",
     "As a member whose employer contract ended, I keep a program I already started until the grace period ends.",
     gwt("Given Daniel started Headache Care before his employer's contract ended on 2026-10-31 with 60 days' grace",
         "When his experience is decided on 2026-11-26",
         "Then Headache Care is returned with basis CONTINUITY_OF_CARE until 2026-12-30 (AC07)",
         "And it is gone on 2027-01-05 (AC08)"), "decisioning"),
    ("User Story", 3, "Apply age and location conditions",
     "As compliance, virtual care is only offered where it can be delivered, and adult programs only to adults.",
     gwt("Given Tom's state on file is Oklahoma",
         "When his experience is decided",
         "Then eVisit and video visit are withheld (AC10)"), "decisioning;regulatory"),
    ("User Story", 3, "Withhold confidential features from proxies of 13-17-year-olds",
     "As an adolescent member, my messages and test results stay private when a parent views my account.",
     gwt("Given Priya is Ethan's parent and Ethan is 15",
         "When Priya views Ethan's experience",
         "Then messages and test results are withheld with ADOLESCENT_PROXY (AC05)"), "decisioning;privacy"),
    ("User Story", 3, "Show the hospital stay section based on admission status",
     "As an admitted patient, I can see my hospital stay information whatever network I'm on. (Member review: the section disappeared on hospital Wi-Fi.)",
     gwt("Given Grace has been admitted and not yet discharged",
         "When her experience is decided",
         "Then hospital_stay is returned (AC16)",
         "And it is not returned between admissions (AC17)"), "decisioning;member-feedback"),
    ("User Story", 3, "List the profiles a caregiver can switch to",
     "As a parent or caregiver, I can see and switch to the people I'm allowed to act for. (Member reviews: family members couldn't select profiles.)",
     gwt("Given Priya has parent access to her 15-year-old",
         "When her experience is decided",
         "Then her profiles list shows herself and Ethan with LIMITED access until the day before he turns 18 (AC18)",
         "And expired grants and children who turn 18 drop out of the list (AC20, AC21)"), "decisioning;privacy;member-feedback"),

    ("Feature", 2, "Experience contract API v1", "GET /v1/members/{memberId}/experience with an OpenAPI spec and versioning policy.", "", "api"),
    ("User Story", 3, "Return the experience contract",
     "As a consuming product team, I call one endpoint and render navigation, programs and banner from the response.",
     gwt("Given member M003 exists",
         "When a team calls GET /v1/members/M003/experience",
         "Then it receives contract version 1.0 with features, programs, navigation, content and restrictions",
         "And an unknown member returns 404"), "api"),
    ("User Story", 3, "Restrict the decision trace to internal callers",
     "As privacy, the trace (which lists all of a member's memberships) is only returned to internal tools.",
     gwt("Given a caller without X-Caller-Scope: internal",
         "When it requests includeTrace=true",
         "Then the API returns 403"), "api;privacy"),
    ("User Story", 3, "Publish the contract and versioning policy",
     "As a consuming team, I can build against documented fields and know how breaking changes are handled.",
     gwt("Given a new optional field is added",
         "When the contract is released",
         "Then it ships as a minor version with a changelog entry and no change for existing consumers"), "api;documentation"),

    ("Feature", 2, "Platform health and reporting", "Measures that show platform value, reported in sprint readouts and Monday.com.", "", "reporting"),
    ("User Story", 3, "Track latency, errors and cost per decision",
     "As the PM, I can see p95 latency, error rate and RU cost per 1,000 decisions each sprint.",
     gwt("Given the API is live",
         "When the sprint readout is prepared",
         "Then p95 latency, 5xx rate and RU per 1,000 decisions are reported against OKR targets"), "reporting"),
]


def write_backlog() -> Path:
    out = ROOT / "devops" / "azure-boards-backlog.csv"
    out.parent.mkdir(exist_ok=True)
    with out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ID", "Work Item Type", "Title 1", "Title 2", "Title 3", "Description", "Acceptance Criteria", "Tags", "State"])
        for wit, level, title, desc, ac, tags in BACKLOG:
            titles = ["", "", ""]
            titles[level - 1] = title
            w.writerow(["", wit, *titles, desc, ac, tags, "New"])
    return out


OKRS = [
    ("O1: Every MyBSWHealth team gets membership decisions from one trusted source",
     [("Consuming teams using the v1 experience API", "0", "3"),
      ("Decisions that return a ruleset version and support trace", "TBD", "100%"),
      ("Severity-1 incidents caused by eligibility errors", "TBD", "0")]),
    ("O2: Launching a new employer client is fast and safe",
     [("Business days to set up a new client configuration", "TBD", "2"),
      ("Client configurations validated by automated acceptance tests before go-live", "TBD", "100%")]),
    ("O3: The platform is fast, reliable and affordable",
     [("p95 decision latency (ms)", "TBD", "< 150"),
      ("Experience API availability", "TBD", "99.9%"),
      ("Cosmos DB RU per 1,000 decisions", "TBD", "-30% via caching")]),
]


def write_okrs() -> Path:
    out = ROOT / "monday" / "okr-board.csv"
    out.parent.mkdir(exist_ok=True)
    with out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Key result", "Objective", "Owner", "Baseline", "Target", "Current", "Status", "Due date"])
        for objective, krs in OKRS:
            for name, baseline, target in krs:
                w.writerow([name, objective, "Membership PM", baseline, target, "", "Not started", "2027-03-31"])
    return out


if __name__ == "__main__":
    print(write_backlog())
    print(write_okrs())
