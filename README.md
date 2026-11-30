# Membership Decisioning Prototype

**A working model of a membership and decisioning layer for a MyBSWHealth-style app.** Pick a member, and the engine decides which features, programs, navigation and home banner they should get, and explains every rule it applied.

**Live demo:** [membership-decisioning-prototype.streamlit.app](https://membership-decisioning-prototype.streamlit.app/)

> Concept prototype built by Shubham Khairnar from the public job description for *Technical Product Manager, MyBSWHealth Membership Experience*. All clients, members and data are fictional. Not affiliated with Baylor Scott & White Health, and it makes no claims about BSW's internal systems.

## The problem it models

One app serves four populations: **patients, BSWH employees, Quality Alliance members, and employees of employer clients.** One person can belong to several. Every product team needs the same answer: *what is this member eligible for, and what should they see right now?* This prototype puts that answer behind one API with versioned rules, a decision trace, and acceptance tests.

## What's in it

| Part | Where | What it shows |
| --- | --- | --- |
| Capability spec | [`docs/capability-spec.md`](docs/capability-spec.md) | Inputs, rules R1–R12, outputs, privacy requirements, assumptions |
| Decisioning engine | [`engine/decisioning.py`](engine/decisioning.py) | Deterministic rules with a rule-by-rule trace |
| Azure Cosmos DB data model | [`docs/data-model.md`](docs/data-model.md), [`engine/repository.py`](engine/repository.py), [`scripts/seed_cosmos.py`](scripts/seed_cosmos.py) | Containers, partition key choice and its cost tradeoff, SDK point reads |
| API contract | [`docs/api-contract.md`](docs/api-contract.md), [`docs/openapi.json`](docs/openapi.json), [`api/main.py`](api/main.py) | FastAPI service, versioning policy, rules for consuming teams |
| Acceptance criteria | [`docs/acceptance-criteria.md`](docs/acceptance-criteria.md), [`scenarios/acceptance.yaml`](scenarios/acceptance.yaml) | 21 Given/When/Then scenarios that run as automated tests |
| Azure DevOps | [`devops/azure-boards-backlog.csv`](devops/azure-boards-backlog.csv), [`azure-pipelines.yml`](azure-pipelines.yml) | Epic → features → user stories for Azure Boards; a pipeline that runs every test |
| Monday.com | [`monday/okr-board.csv`](monday/okr-board.csv) | Illustrative quarterly OKRs and platform value measures |
| Synthea population | [`docs/synthea-population.md`](docs/synthea-population.md), [`scripts/import_synthea.py`](scripts/import_synthea.py), [`tests/test_population.py`](tests/test_population.py) | 1,000 synthetic Texans; every rule checked for every member |
| Demo ([live](https://membership-decisioning-prototype.streamlit.app/)) | [`app/streamlit_app.py`](app/streamlit_app.py), [`app/member_view.py`](app/member_view.py) | **Member view**: the app screen a member or caregiver sees, with plain-English reasons. **Team view**: inputs, decision, rule trace and API response |

## The nine fictional members

| ID | Scenario | What it tests |
| --- | --- | --- |
| M001 | Patient only | Default experience |
| M002 | BSW employee who is also a patient | Stacked entitlements, employee branding |
| M003 | Employee of an employer client | Per-client program configuration |
| M004 | 15-year-old with a parent proxy | Adult-only items, adolescent confidentiality |
| M005 | Employer contract ended mid-program | Continuity of care through a grace period |
| M006 | In four populations at once | Precedence and sponsor attribution |
| M007 | Quality Alliance member outside Texas | Location rules for virtual care, adult proxy dates |
| M008 | Dependent of an employer that covers employees only | Dependent eligibility |
| M009 | Currently admitted to hospital | Hospital stay section decided by admission status (R11) |

## Run it

```bash
pip install -r requirements.txt
python -m pytest                          # 57 tests: acceptance criteria, API, Cosmos DB repository, population-wide rule checks
streamlit run app/streamlit_app.py        # demo at http://localhost:8501
uvicorn api.main:app --reload             # API; interactive docs at http://127.0.0.1:8000/docs
```

### Use Azure Cosmos DB instead of the local JSON files

```bash
export COSMOS_ENDPOINT="https://<account>.documents.azure.com:443/"
export COSMOS_KEY="<key>"                 # never commit this
python scripts/seed_cosmos.py             # creates containers with partition keys and loads the seed data
streamlit run app/streamlit_app.py        # the header now says "Data source: Azure Cosmos DB"
```

Works with the Azure Cosmos DB free tier, a serverless account, or the local emulator (`COSMOS_EMULATOR=1`).

### Azure DevOps and Monday.com

* **Azure Boards:** Boards › Work items › Import work items › `devops/azure-boards-backlog.csv` (Agile process).
* **Azure Pipelines:** Pipelines › New pipeline › this repository › Existing YAML file › `azure-pipelines.yml`.
* **Monday.com:** New board › Import › Excel/CSV › `monday/okr-board.csv`, grouped by Objective. Baselines are "TBD" because they would be measured in the first sprint.
* Regenerate both files with `python scripts/build_planning_files.py`.

## Version 1.1: rules driven by member reviews

After building version 1.0 from the job description, I checked it against 145 public app reviews. Two problems this layer can solve came straight from members:

* **R11 Hospital stay by admission status.** A reviewer lost the in-hospital section mid-stay because it depended on hospital Wi-Fi. Now it depends only on whether the member is admitted.
* **R12 Profiles to switch to.** Reviewers couldn't select family members' profiles. Now the contract lists who a signed-in member can act for, with limited access for teenagers and automatic expiry.

Both were added as a minor, non-breaking contract change (1.0 → 1.1), following the versioning policy.

## A realistic population with Synthea

Alongside the 9 story members, the demo can switch to **1,000 synthetic Texans generated with [Synthea](https://github.com/synthetichealth/synthea)** (The MITRE Corporation, Apache 2.0). Only name, birth date, county, coverage type and hospital admission dates are imported; memberships and proxy access are layered on with illustrative, seeded rates. See [`docs/synthea-population.md`](docs/synthea-population.md).

It is used for **rule checks across everyone**: `tests/test_population.py` verifies that the age, sponsor, privacy, hospital-stay and proxy rules hold for all 1,000 members on several dates, not just for the 9 hand-picked examples. (Running the engine for every member on two dates also shows who a contract change affects: between Dec 30, 2026 and Jan 1, 2027, 90 members' experience changes when the fictional Northstar contract ends.) The demo itself uses only the 9 story members.

## Design decisions worth discussing

1. **Entitlements stack; one sponsor per program.** Members get everything they're entitled to, but each program is attributed to one client by precedence, so reporting and billing aren't double-counted.
2. **Continuity of care.** When an employer contract ends, a program the member already started continues through the client's grace period instead of disappearing mid-treatment.
3. **Least data out.** Apps receive population *types* and the sponsor of each program, never the full list of a person's clients. The trace is internal-only.
4. **Members partitioned by `/memberId`.** Each decision is one point read (about 1 RU). Client-level questions are served by a change-feed view instead of slowing the decision path.
5. **Rules versioned separately from the API.** `rulesetVersion` changes when behaviour changes, even if the contract shape doesn't.

## Assumptions I'd validate with the team

The four populations come from the job description. Precedence order, grace-period behaviour, proxy rules and the Texas-only virtual care rule are my assumptions for this prototype; see the end of the capability spec.

## How I used AI tools

I used Claude as a coding and drafting assistant to move quickly. I reviewed the rules, tradeoffs and assumptions and can walk through any of them.
