# API contract: Membership Decisioning API v1.1

The full machine-readable specification is [`openapi.json`](openapi.json). Run the API and open `/docs` to try it interactively.

## `GET /v1/members/{memberId}/experience`

Returns what a member is eligible for and should see.

| Parameter | In | Required | Notes |
| --- | --- | --- | --- |
| `memberId` | path | yes | The member being decided for |
| `asOf` | query | no | `YYYY-MM-DD`, defaults to today. Future dates preview contract changes |
| `viewerId` | query | no | Defaults to the member. A different ID is treated as a proxy and checked against the member's proxy grants |
| `includeTrace` | query | no | Rule-by-rule trace. Requires `X-Caller-Scope: internal` |
| `X-Caller-Scope` | header | no | `internal` for support and debugging tools |

| Status | Meaning | Body |
| --- | --- | --- |
| 200 | Decision made | Experience contract |
| 403 | Viewer not authorized (`access: DENIED`), or trace asked for by a non-internal caller | Experience contract with `PROXY_NOT_AUTHORIZED`, or an error |
| 404 | Unknown member | Error |

### Example: a parent viewing their 15-year-old

`GET /v1/members/M004/experience?asOf=2026-11-26&viewerId=M003`

```json
{
  "contractVersion": "1.1",
  "rulesetVersion": "2026.11.2",
  "memberId": "M004",
  "viewer": {"viewerId": "M003", "relationship": "PROXY"},
  "asOf": "2026-11-26",
  "access": "GRANTED",
  "populations": ["EMPLOYER_CLIENT", "PATIENT"],
  "features": ["appointments", "prescriptions", "billing", "evisit", "video_visit"],
  "programs": [
    {"programId": "help_me_decide", "displayName": "Help Me Decide (care navigation)",
     "sponsorClientId": "emp-lone-star-freight", "availableUntil": "2027-12-31", "basis": "ENTITLED"}
  ],
  "navigation": ["… one entry per feature, then a Programs section …"],
  "content": {"homeBanner": {"key": "banner.employer.lone_star_freight", "sponsorDisplayName": "Lone Star Freight Co. (fictional)"}},
  "restrictions": [
    {"code": "ADOLESCENT_PROXY", "affects": ["lab_results", "messaging"],
     "detail": "Some information is private for members aged 13-17 when viewed by a proxy"}
  ],
  "profiles": [],
  "trace": null
}
```

`profiles` is empty here because a proxy is viewing. When Priya views her own account, it lists herself and Ethan (`LIMITED`) so the app can show a profile switcher.

## `GET /v1/clients/{clientId}/configuration` (internal)

Returns one client's configuration for support tools. Requires `X-Caller-Scope: internal`.

## Rules for consuming teams

1. **Render what the contract returns; don't re-derive eligibility.** Never decide access from `populations`. It's there for analytics and copy only.
2. **Explain withheld items.** When `restrictions` is not empty, show the user why something is missing instead of hiding it silently.
3. **Treat unknown values as "don't show."** New feature or program IDs may appear in minor versions; ignore ones you don't recognize.
4. **Respect `availableUntil`.** Use it for messages such as "Your access ends on Dec 30."
5. **Never log or forward `trace`** outside internal tools; it describes all of a member's memberships.

## Versioning

* **Additive changes** (a new optional field, a new feature ID) are minor releases: `1.0 → 1.1`.
* **Breaking changes** (removing or renaming a field, changing a meaning) ship as `/v2` and run alongside `/v1` for an agreed deprecation window, with a migration note in the changelog.
* `rulesetVersion` changes whenever decision rules change, even if the contract shape doesn't, so teams can connect a behaviour change to a rule release.

## Changelog

| Version | Date | Change | Type |
| --- | --- | --- | --- |
| 1.1 (ruleset 2026.11.2) | 2026-11-26 | Added `profiles` field (R12) and the `hospital_stay` feature (R11), both from member review evidence | Additive, no consumer changes required |
| 1.0 (ruleset 2026.11.1) | 2026-11-26 | First version: R1–R10 | — |
