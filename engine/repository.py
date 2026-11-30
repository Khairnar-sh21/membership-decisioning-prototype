"""Data access for the decisioning engine.

Two implementations share one interface:

* ``CosmosRepository`` reads from Azure Cosmos DB (NoSQL API) using the
  official ``azure-cosmos`` SDK. Members are partitioned by ``/memberId`` so
  the hot path (one member's decision) is a single-partition point read.
* ``JsonRepository`` reads the same documents from ``data/*.json`` so the demo
  runs anywhere without an Azure account.

``get_repository()`` picks Cosmos DB when ``COSMOS_ENDPOINT`` and
``COSMOS_KEY`` are set, otherwise the local JSON files.
"""
from __future__ import annotations

import json
import os
from collections import defaultdict
from pathlib import Path
from typing import Optional, Protocol

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATABASE_NAME = os.getenv("COSMOS_DATABASE", "membership")


class Repository(Protocol):
    name: str

    def get_member(self, member_id: str) -> Optional[dict]: ...
    def get_client(self, client_id: str) -> Optional[dict]: ...
    def list_members(self) -> list[dict]: ...
    def list_clients(self) -> list[dict]: ...
    def get_catalog(self) -> dict: ...
    def find_proxy_grants_for(self, viewer_id: str) -> list[tuple[dict, dict]]: ...


DATASETS = {
    "story": ["members.json"],                          # 9 hand-built members, one per tricky case
    "synthea": ["synthea/members.json"],                # ~1,000 Synthea-generated Texans
    "all": ["members.json", "synthea/members.json"],
}


class JsonRepository:
    """Reads the seed documents from local JSON files.

    ``dataset`` picks the members: "story" (default), "synthea" or "all".
    """

    def __init__(self, data_dir: Path = DATA_DIR, dataset: str = "story") -> None:
        self.name = f"Local JSON files ({dataset})"
        self._catalog = json.loads((data_dir / "catalog.json").read_text())
        self._clients = {c["clientId"]: c for c in json.loads((data_dir / "clients.json").read_text())}
        self._members: dict[str, dict] = {}
        for rel in DATASETS[dataset]:
            path = data_dir / rel
            if path.exists():
                self._members.update({m["memberId"]: m for m in json.loads(path.read_text())})
        # Index proxy grants by viewer once, so R12 lookups don't scan every member.
        self._grants_by_viewer: dict[str, list[tuple[dict, dict]]] = defaultdict(list)
        for m in self._members.values():
            for g in m.get("proxyGrants", []):
                self._grants_by_viewer[g["viewerId"]].append((m, g))

    def get_member(self, member_id: str) -> Optional[dict]:
        return self._members.get(member_id)

    def get_client(self, client_id: str) -> Optional[dict]:
        return self._clients.get(client_id)

    def list_members(self) -> list[dict]:
        return list(self._members.values())

    def list_clients(self) -> list[dict]:
        return list(self._clients.values())

    def get_catalog(self) -> dict:
        return self._catalog

    def find_proxy_grants_for(self, viewer_id: str) -> list[tuple[dict, dict]]:
        """(member, grant) pairs where viewer_id holds a proxy grant."""
        return list(self._grants_by_viewer.get(viewer_id, []))


class CosmosRepository:
    """Reads members, clients and the catalog from Azure Cosmos DB.

    Containers and partition keys (see docs/data-model.md):
      members  -> /memberId   (point read per decision: ~1 RU for a 1 KB document)
      clients  -> /clientId   (small, read-mostly; cached in memory)
      catalog  -> /catalogId  (one document; cached in memory)
    """

    name = "Azure Cosmos DB"

    def __init__(self, endpoint: str, key: str, database: str = DATABASE_NAME) -> None:
        from azure.cosmos import CosmosClient  # imported lazily so the demo runs without it

        # The local Cosmos DB emulator uses a self-signed certificate.
        verify = os.getenv("COSMOS_EMULATOR") != "1"
        client = CosmosClient(endpoint, credential=key, connection_verify=verify)
        db = client.get_database_client(database)
        self._members = db.get_container_client("members")
        self._clients = db.get_container_client("clients")
        self._catalog_container = db.get_container_client("catalog")
        self._client_cache: dict[str, dict] = {}
        self._catalog_cache: Optional[dict] = None

    def get_member(self, member_id: str) -> Optional[dict]:
        from azure.cosmos.exceptions import CosmosResourceNotFoundError

        try:
            # Point read: id + partition key. The cheapest, fastest Cosmos DB operation.
            return self._members.read_item(item=member_id, partition_key=member_id)
        except CosmosResourceNotFoundError:
            return None

    def get_client(self, client_id: str) -> Optional[dict]:
        from azure.cosmos.exceptions import CosmosResourceNotFoundError

        if client_id not in self._client_cache:
            try:
                self._client_cache[client_id] = self._clients.read_item(item=client_id, partition_key=client_id)
            except CosmosResourceNotFoundError:
                return None
        return self._client_cache[client_id]

    def list_members(self) -> list[dict]:
        # Cross-partition query: fine for a demo list, never used on the decision path.
        return list(self._members.query_items("SELECT * FROM c", enable_cross_partition_query=True))

    def list_clients(self) -> list[dict]:
        return list(self._clients.query_items("SELECT * FROM c", enable_cross_partition_query=True))

    def get_catalog(self) -> dict:
        if self._catalog_cache is None:
            self._catalog_cache = self._catalog_container.read_item(item="catalog", partition_key="catalog")
        return self._catalog_cache

    def find_proxy_grants_for(self, viewer_id: str) -> list[tuple[dict, dict]]:
        # Cross-partition query: grants live on the *granting* member's document.
        # Fine for a prototype; in production, keep a denormalized "proxyFor" list on the
        # viewer's own document (maintained by the change feed) so this becomes a point read.
        query = ("SELECT c.memberId, c.displayName, c.dateOfBirth, g AS grant "
                 "FROM c JOIN g IN c.proxyGrants WHERE g.viewerId = @viewer")
        rows = self._members.query_items(query, parameters=[{"name": "@viewer", "value": viewer_id}],
                                         enable_cross_partition_query=True)
        return [({k: r[k] for k in ("memberId", "displayName", "dateOfBirth")}, r["grant"]) for r in rows]


def get_repository(dataset: str | None = None) -> Repository:
    endpoint, key = os.getenv("COSMOS_ENDPOINT"), os.getenv("COSMOS_KEY")
    if endpoint and key:
        return CosmosRepository(endpoint, key)
    return JsonRepository(dataset=dataset or os.getenv("DATASET", "story"))
