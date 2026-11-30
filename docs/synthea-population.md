# Synthea population

The prototype has two sets of members:

| Dataset | Size | Purpose |
| --- | --- | --- |
| Story members (`data/members.json`) | 9 | Hand-built, one per tricky case; used by the acceptance criteria and for explaining the rules |
| Synthea population (`data/synthea/members.json`) | 1,000 | Realistic volume: every rule is checked for every member on several dates (`tests/test_population.py`). Not shown in the demo |

## Where the people come from

[Synthea](https://github.com/synthetichealth/synthea) (The MITRE Corporation, Apache 2.0) generates realistic but entirely fictional patients. I generated 1,112 Texans with a fixed seed and a reference date of 2026-11-26, then kept the 1,000 who are alive on that date.

```bash
java -jar synthea-with-dependencies.jar -p 1000 -s 2026 -cs 2026 -r 20261126 Texas \
     --exporter.csv.export=true --exporter.fhir.export=false
python scripts/import_synthea.py output/csv
```

## What is imported, and what is deliberately left out

| Imported | Left out |
| --- | --- |
| Name (Synthea's numeric suffixes removed, labeled "synthetic") | Synthea's fake SSNs, driver's licenses, passports |
| Date of birth, county | Street address, ZIP, coordinates |
| Coverage *type* on 2026-11-26: Medicare, commercial, Medicaid or none | Insurer names (Synthea uses real company names) |
| Inpatient admission and discharge dates since 2025-01-01 | Diagnoses, medications, procedures, costs, income |

This follows the spec's least-data principle: the rules only need age, location, relationships and admission status.

## What is layered on, because Synthea doesn't model it

Synthea knows nothing about employers, BSW employment, Quality Alliance relationships or proxy access. These are assigned with a fixed random seed so results are reproducible. **The rates are illustrative assumptions, not BSW figures.**

| Membership | Who gets it | Rate |
| --- | --- | --- |
| Patient | Everyone | 100% |
| BSW employee | Commercially insured adults 18–64 | 5% |
| Employer client (Lone Star 50%, Pecan Grove 25%, Hill Country 25%) | Commercially insured adults 18–64 | 25% |
| Quality Alliance (Northstar) | Members covered by Medicare | 40% |
| Program enrollment | Employer-client subscribers | 20% |
| Parent-of-minor proxy | Every minor gets a parent aged 22–55, from the same county when possible | 100% of minors |
| Dependent membership | A minor whose parent has an employer membership (added even where the employer doesn't cover dependents, so rule R3 has real cases to reject) | — |
| Authorized-adult proxy | Members 65+ | 25% |

## Resulting population (as of 2026-11-26)

| | Members |
| --- | --- |
| Total | 1,000 |
| BSW employees | 32 |
| Employer-client subscribers / dependents | 117 / 52 |
| Quality Alliance | 84 |
| Minors with a parent proxy | 296 |
| Members 65+ with a caregiver | 31 |
| Members with an admission since 2025 / in hospital now | 57 / 2 |

## Known limitations

* Synthea stops at the reference date, so a hospital stay still open on 2026-11-26 stays open for any later date.
* Households are approximate: parents are matched by county, not by real family links.
* Everyone is in Texas, so the out-of-state virtual care rule (R7) is only exercised by the story members.
