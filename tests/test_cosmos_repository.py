"""Checks that the Cosmos DB repository uses point reads on the right partition key.

Runs without an Azure account by replacing the SDK containers with fakes.
"""
from unittest.mock import MagicMock

from engine.repository import CosmosRepository


def make_repo():
    repo = CosmosRepository.__new__(CosmosRepository)
    repo._members, repo._clients, repo._catalog_container = MagicMock(), MagicMock(), MagicMock()
    repo._client_cache, repo._catalog_cache = {}, None
    return repo


def test_member_lookup_is_a_point_read_on_member_partition():
    repo = make_repo()
    repo._members.read_item.return_value = {"memberId": "M003"}
    assert repo.get_member("M003") == {"memberId": "M003"}
    repo._members.read_item.assert_called_once_with(item="M003", partition_key="M003")


def test_client_config_is_cached_after_first_read():
    repo = make_repo()
    repo._clients.read_item.return_value = {"clientId": "emp-lone-star-freight"}
    repo.get_client("emp-lone-star-freight")
    repo.get_client("emp-lone-star-freight")
    repo._clients.read_item.assert_called_once_with(item="emp-lone-star-freight", partition_key="emp-lone-star-freight")
