"""Create the Cosmos DB database and containers, then load the fictional seed data.

Works against an Azure Cosmos DB for NoSQL account (free tier or serverless) or
the local Cosmos DB emulator.

    export COSMOS_ENDPOINT="https://<your-account>.documents.azure.com:443/"
    export COSMOS_KEY="<primary key>"           # keep this out of source control
    python scripts/seed_cosmos.py               # serverless account
    python scripts/seed_cosmos.py --throughput 400   # provisioned account

For the emulator also set COSMOS_EMULATOR=1.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from azure.cosmos import CosmosClient, PartitionKey

DATA = Path(__file__).resolve().parent.parent / "data"

# container name -> partition key path
CONTAINERS = {
    "members": "/memberId",   # decision path = point read by member
    "clients": "/clientId",   # small, read-mostly configuration
    "catalog": "/catalogId",  # a single document
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", default=os.getenv("COSMOS_DATABASE", "membership"))
    parser.add_argument("--throughput", type=int, default=None,
                        help="RU/s per container for provisioned accounts; omit for serverless")
    args = parser.parse_args()

    endpoint, key = os.getenv("COSMOS_ENDPOINT"), os.getenv("COSMOS_KEY")
    if not endpoint or not key:
        print("Set COSMOS_ENDPOINT and COSMOS_KEY first.", file=sys.stderr)
        return 1

    client = CosmosClient(endpoint, credential=key, connection_verify=os.getenv("COSMOS_EMULATOR") != "1")
    db = client.create_database_if_not_exists(args.database)
    containers = {}
    for name, pk in CONTAINERS.items():
        kwargs = {"offer_throughput": args.throughput} if args.throughput else {}
        containers[name] = db.create_container_if_not_exists(id=name, partition_key=PartitionKey(path=pk), **kwargs)
        print(f"container {name:8s} partition key {pk}")

    catalog = json.loads((DATA / "catalog.json").read_text())
    catalog.update({"id": "catalog", "catalogId": "catalog"})
    containers["catalog"].upsert_item(catalog)

    for c in json.loads((DATA / "clients.json").read_text()):
        containers["clients"].upsert_item(c)
    for m in json.loads((DATA / "members.json").read_text()):
        containers["members"].upsert_item(m)

    print("Seeded 1 catalog, "
          f"{len(json.loads((DATA / 'clients.json').read_text()))} clients, "
          f"{len(json.loads((DATA / 'members.json').read_text()))} members into '{args.database}'.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
