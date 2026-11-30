# Acceptance criteria

Each scenario is written as Given / When / Then and runs automatically (`python -m pytest`). The source is [`scenarios/acceptance.yaml`](../scenarios/acceptance.yaml); this page is generated from it with `python scripts/build_acceptance_doc.py`.

| ID | Scenario | Given | When | Then | Result |
| --- | --- | --- | --- | --- | --- |
| AC01 | A patient gets core features only | Maria is a BSW patient with no other memberships | `M001` on 2026-11-26 | She sees core features, no programs, and the default home banner | Pass |
| AC02 | A BSW employee gets employee benefits on top of patient features | James is a BSW employee and a patient | `M002` on 2026-11-26 | He also sees Employee Benefits, Employee Wellness and the employee home banner | Pass |
| AC03 | An employer client's employee gets the programs their employer bought | Priya works for Lone Star Freight, whose contract includes Muscle and Joint Care and Help Me Decide | `M003` on 2026-11-26 | Both programs appear, attributed to Lone Star Freight, available until the contract ends on 2027-12-31 | Pass |
| AC04 | A minor viewing their own record doesn't get adult-only items | Ethan is 15 and covered as a dependent under Lone Star Freight | `M004` on 2026-11-26 | Adult-only Muscle and Joint Care and Family Access are withheld; Help Me Decide remains | Pass |
| AC05 | A parent viewing a 15-year-old doesn't see confidential features | Priya has parent-of-minor proxy access to Ethan, who is 15 | `M004` on 2026-11-26, viewed by `M003` | Messages and test results are withheld and an ADOLESCENT_PROXY restriction explains why | Pass |
| AC06 | A viewer without proxy access is denied | Maria has no proxy grant for Ethan | `M004` on 2026-11-26, viewed by `M001` | Access is denied and nothing about Ethan is returned | Pass |
| AC07 | A program in progress continues after the employer contract ends | Daniel's employer contract ended 2026-10-31 with a 60-day grace period; he started Headache Care on 2026-09-01 | `M005` on 2026-11-26 | Headache Care stays until 2026-12-30 as continuity of care; programs he hadn't started are removed; no employer banner | Pass |
| AC08 | Continuity of care ends with the grace period | Daniel's grace period ended on 2026-12-30 | `M005` on 2027-01-05 | Headache Care is no longer returned | Pass |
| AC09 | Overlapping memberships stack, and precedence picks the sponsor | Aisha is a BSW employee, a dependent under Lone Star Freight, a Northstar Quality Alliance member and a patient | `M006` on 2026-11-26 | She gets every program across memberships; Help Me Decide is attributed to the BSW employee benefit; the banner is the employee banner | Pass |
| AC10 | Virtual care is withheld when the member is outside Texas | Tom is a Northstar Quality Alliance member whose state on file is Oklahoma | `M007` on 2026-11-26 | eVisit and video visit are withheld; care manager messaging and Help Me Decide remain | Pass |
| AC11 | Dependents aren't covered when the employer doesn't cover them | Sofia is listed as a dependent under Hill Country Builders, which covers employees only | `M008` on 2026-11-26 | She gets patient features only | Pass |
| AC12 | An authorized adult proxy works within its dates | Maria holds an authorized-adult proxy grant for Tom, valid until 2027-02-01 | `M007` on 2026-11-26, viewed by `M001` | Access is granted as a proxy | Pass |
| AC13 | An expired proxy grant is denied | Maria's proxy grant for Tom expired on 2027-02-01 | `M007` on 2027-03-01, viewed by `M001` | Access is denied | Pass |
| AC14 | A Quality Alliance contract with no grace period ends cleanly | Northstar's contract ends 2026-12-31 with no grace period | `M007` on 2027-01-02 | Care manager messaging and Help Me Decide are removed | Pass |
| AC15 | Nothing is granted before a contract starts | Lone Star Freight's contract starts 2026-01-01 | `M003` on 2025-12-15 | Priya gets patient features only | Pass |
| AC16 | A member who is admitted sees the hospital stay section | Grace was admitted to a hospital on 2026-11-24 and hasn't been discharged | `M009` on 2026-11-26 | The "My hospital stay" section appears, decided by her admission status, not by the network she's on | Pass |
| AC17 | The hospital stay section goes away after discharge | Grace's earlier stay ended on 2026-10-06 and her next one began on 2026-11-24 | `M009` on 2026-10-15 | The "My hospital stay" section is not shown between admissions | Pass |
| AC18 | A parent can switch to their teenager's profile, with limited access | Priya has parent-of-minor proxy access to Ethan, who is 15 | `M003` on 2026-11-26 | Her profile list shows herself and Ethan, marked LIMITED, available until the day before he turns 18 | Pass |
| AC19 | An authorized adult can switch to the person they care for | Maria holds an authorized-adult grant for Tom, valid until 2027-02-01 | `M001` on 2026-11-26 | Her profile list shows herself and Tom with full access until 2027-02-01 | Pass |
| AC20 | An expired grant drops out of the profile list | Maria's grant for Tom expired on 2027-02-01 | `M001` on 2027-03-01 | Only her own profile is listed | Pass |
| AC21 | Parent access ends when the child turns 18 | Ethan turns 18 on 2029-05-10 | `M003` on 2029-06-01 | Ethan no longer appears in Priya's profile list | Pass |

Beyond these 21 scenarios, `tests/test_population.py` checks the same rules for all 1,000 Synthea-generated members on several dates, and `tests/test_api.py` checks the API's behavior.
