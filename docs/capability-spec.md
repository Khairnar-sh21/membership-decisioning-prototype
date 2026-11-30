# Capability spec: Member experience decisioning

> Concept prototype built from the public job description for *Technical Product Manager, MyBSWHealth Membership Experience*. All clients, members and data are fictional. This is not affiliated with Baylor Scott & White Health and makes no claims about its internal systems.

## Problem

MyBSWHealth serves several populations: patients, BSWH employees, Quality Alliance members, and employees of employer clients. One person can belong to several at once. Every product team needs the same answer: **what is this member eligible for and what should they see, right now?** If each team works that out on its own, members get inconsistent experiences and client contracts are enforced unevenly.

## Capability

One decisioning endpoint returns a versioned **experience contract** for a member, as of a date, as seen by a specific viewer (the member or an authorized proxy).

## Inputs

| Input | Source | Notes |
| --- | --- | --- |
| `memberId` | Request | The person whose experience is being decided |
| `viewerId` | Request (from the signed-in session) | Same as `memberId`, or a proxy |
| `asOf` | Request, defaults to today | Lets teams preview future dates such as contract end dates |
| Member document | `members` container | Date of birth, state, memberships, program enrollments, proxy grants, hospital admission dates |
| Client configurations | `clients` container | Population type, contract dates, dependent eligibility, grace period, entitlements, branding |
| Catalog | `catalog` | Features, programs, age and state conditions, precedence order |

No clinical data is used except admission dates (R11), which are needed to show the hospital stay section and are never returned to apps. Everything else depends on membership, contract, age, location and proxy relationships.

## Rules (ruleset 2026.11.2)

Rules run in this order. Every rule writes a line to the decision trace.

| ID | Rule | Outcome when it fails |
| --- | --- | --- |
| R1 | **Viewer authorization.** Self always allowed. A `PARENT_OF_MINOR` grant is valid only while the member is under 18. An `AUTHORIZED_ADULT` grant is valid between its grant and expiry dates. | Access `DENIED`; nothing else is returned |
| R2 | **Active membership.** The membership's effective window and the client's contract both cover `asOf`. | Membership ignored (may still qualify under R5) |
| R3 | **Dependent eligibility.** A `dependent` membership counts only if the client covers dependents. | Membership ignored |
| R4 | **Entitlements stack.** Features and programs from all active memberships are combined (union). | — |
| R5 | **Continuity of care.** If an employer membership ended within the client's grace period, programs the member had already started stay available until the grace period ends. | Program removed after grace period |
| R6 | **Sponsor attribution.** When several memberships offer the same program, the sponsor is the highest-precedence source: BSWH employee → employer subscriber → employer dependent → Quality Alliance → patient. | — |
| R7 | **Item conditions.** Minimum age and required state (for example, virtual care only when the member is in Texas). | Item removed, reason recorded |
| R8 | **Adolescent proxy restriction.** When a proxy views a member aged 13–17, features marked adolescent-confidential (messages, test results) are withheld. | Feature withheld, restriction returned |
| R9 | **Branding.** The home banner comes from the highest-precedence active non-patient membership. | Default banner |
| R10 | **Navigation.** Enabled features plus a Programs section, in catalog order. | — |
| R11 | **Hospital stay by admission status.** The hospital stay section appears only while the member is admitted (admitted, not yet discharged). Network or Wi-Fi is never an input. *Added from a member review.* | Section not shown |
| R12 | **Profiles to switch to.** For a signed-in member, list themselves plus everyone who granted them valid proxy access (same validity checks as R1). 13–17-year-olds are marked `LIMITED`; parent access ends the day before the child turns 18. Empty when a proxy is viewing. *Added from member reviews.* | Profile not listed, reason in trace |

## Output contract (v1.1)

```json
{
  "contractVersion": "1.1",
  "rulesetVersion": "2026.11.2",
  "memberId": "M003",
  "viewer": {"viewerId": "M003", "relationship": "SELF"},
  "asOf": "2026-11-26",
  "access": "GRANTED",
  "populations": ["PATIENT", "EMPLOYER_CLIENT"],
  "features": ["appointments", "lab_results", "messaging"],
  "programs": [
    {"programId": "muscle_joint_care", "displayName": "Muscle and Joint Care",
     "sponsorClientId": "emp-lone-star-freight", "availableUntil": "2027-12-31", "basis": "ENTITLED"}
  ],
  "navigation": [{"id": "appointments", "label": "Appointments", "route": "/appointments", "order": 10}],
  "content": {"homeBanner": {"key": "banner.employer.lone_star_freight", "sponsorDisplayName": "Lone Star Freight Co. (fictional)"}},
  "restrictions": [],
  "profiles": [
    {"memberId": "M003", "firstName": "Priya", "relationship": "SELF", "access": "FULL", "validUntil": null},
    {"memberId": "M004", "firstName": "Ethan", "relationship": "PARENT_OF_MINOR", "access": "LIMITED", "validUntil": "2029-05-09"}
  ],
  "trace": null
}
```

* `basis` is `ENTITLED` or `CONTINUITY_OF_CARE`.
* `restrictions` explains anything withheld that the app should explain to the user (for example `ADOLESCENT_PROXY`).
* `profiles` (new in 1.1) powers a profile switcher; only first names are returned.
* `trace` is returned only when an internal caller asks for it, because it describes all of a member's memberships.

## Privacy and regulatory requirements

* **Least data out.** Consuming apps get population *types*, not the list of clients a person belongs to. Only the branding sponsor's display name is exposed.
* **Trace is internal only.** It shows every membership and rule outcome, so it is for support and debugging, not for apps.
* **Adolescent confidentiality.** Proxies of 13–17-year-olds don't receive confidential features.
* **Employers never get member-level data.** Sponsor attribution is for billing and aggregate reporting; it is not exposed back to the employer per member.
* **Telehealth location.** Virtual care is offered only when the member is in a state where the service can be delivered (Texas in this prototype).

## Assumptions to validate with the team

1. The four populations come from the job description; the precedence order is my proposal.
2. Grace periods are configured per client and apply only to programs already started.
3. Location is the member's state on file; a production system would likely use the location at the time of the visit.
4. Proxy rules are simplified; real rules depend on Texas law and BSW policy.
5. Admission status is available to the membership layer from the hospital's records system; if it isn't, R11 needs an integration.
