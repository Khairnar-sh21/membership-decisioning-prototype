# Data model: Azure Cosmos DB for NoSQL

## Decision first, then the model

The hot path is **"decide for one member, right now."** Every app screen that depends on membership calls it. So the model is designed so that one decision costs **one point read** for the member plus cached configuration.

## Containers

| Container | Partition key | One document is | Size | Read pattern | Write pattern |
| --- | --- | --- | --- | --- | --- |
| `members` | `/memberId` | A person, with all their memberships, enrollments and proxy grants | ~1–2 KB | Point read by `id` + partition key on every decision | When enrollment, eligibility or proxy access changes |
| `clients` | `/clientId` | One client's configuration: population, contract, dependents, grace period, entitlements, branding | ~1 KB | Cached in memory; refreshed on change | Rare: client onboarding and contract changes |
| `catalog` | `/catalogId` | The catalog of features and programs, their conditions, and the precedence order | ~3 KB | Cached in memory | Rare: new feature or program |

### Why `/memberId` for members

* **Cheapest possible read.** A point read of a 1 KB document costs about 1 request unit (RU). Any query costs more.
* **Even spread.** Millions of distinct member IDs spread load and storage evenly. No single partition gets hot.
* **Embedding fits the access pattern.** Memberships, enrollments and proxy grants are always read together with the member, are small and are bounded (a person rarely has more than a handful of memberships), so they live inside the member document instead of in separate containers.

### The option I rejected: partition members by `/clientId`

It makes "list every member of a client" cheap, which helps contract changes and reporting. But:

* **A person can have several clients**, so they'd need several documents, and every decision becomes a multi-partition read.
* **Large employers become hot partitions**, and a logical partition is capped at 20 GB.
* **Patients have no buying client**, so the biggest population would share one partition key.

**How I'd serve client-level questions instead:** use the Cosmos DB **change feed** on `members` to maintain a separate `client-memberships` view partitioned by `/clientId`. Client-level jobs (a contract ending, population counts for OKRs) read the view, and the decision path stays a point read.

### Finding everyone a caregiver can act for (R12)

Proxy grants live on the *granting* member's document, so "who can Priya act for?" is a cross-partition query in this prototype. That's acceptable for a demo but not for every app launch. In production I'd keep a small denormalized `proxyFor` list on the viewer's own document, maintained by the change feed, so it becomes part of the same point read.

## Cost back-of-envelope (illustrative)

* MyBSWHealth reports 800,000+ monthly active users. Suppose each active user triggers ~10 decisions a day: about 8 million decisions a day.
* At ~1 RU per decision, that's ~8 million RU a day for reads, or roughly 90 RU/s on average, with peaks several times higher.
* **Caching the decision in the app session for a few minutes** would cut this sharply. The tradeoff is freshness: a contract change could take that long to show up. That is exactly the kind of tradeoff to present to the Category Lead.

Real numbers would come from Azure Monitor metrics and the Cosmos DB capacity calculator; these figures only show the reasoning.

## Indexing

Cosmos DB indexes every property by default, which makes writes more expensive. Because decisions use point reads, the `members` container can exclude most paths from indexing and keep only what support tools search on (for example `displayName`).

## What I would ask engineering

1. Is the member document today a single document, or spread across containers?
2. What consistency level does the account use? Session consistency is usually enough for a member's own changes to show up immediately.
3. How are client configuration changes deployed and versioned, and how do consuming teams find out?
