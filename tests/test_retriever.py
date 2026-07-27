from __future__ import annotations

import unittest
import uuid
from unittest.mock import patch

from hixbot.retriever import QdrantRetriever, WikiIndexer


class _FakeResponse:
    def __init__(self, status: int = 200) -> None:
        self.status = status

    async def __aenter__(self) -> "_FakeResponse":
        return self

    async def __aexit__(self, *exc) -> bool:
        return False

    def raise_for_status(self) -> None:
        if self.status >= 400:
            raise RuntimeError(f"status {self.status}")

    async def json(self):
        return {}


class _FakeSession:
    def __init__(self, response: _FakeResponse) -> None:
        self.response = response
        self.calls: list[tuple[str, dict]] = []

    async def __aenter__(self) -> "_FakeSession":
        return self

    async def __aexit__(self, *exc) -> bool:
        return False

    def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return self.response

    def put(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return self.response


class QdrantRetrieverDeleteTests(unittest.IsolatedAsyncioTestCase):
    async def test_delete_points_sends_deterministic_point_ids(self) -> None:
        retriever = QdrantRetriever("http://localhost:6333", "hixbot_wiki")
        session = _FakeSession(_FakeResponse(200))
        with patch("hixbot.retriever.aiohttp.ClientSession", return_value=session):
            deleted = await retriever.delete_points(123, ["chunk-a", "chunk-b"])
        self.assertEqual(deleted, 2)
        self.assertEqual(len(session.calls), 1)
        url, kwargs = session.calls[0]
        self.assertTrue(url.endswith("/collections/hixbot_wiki_123/points/delete"))
        # Point IDs must be deterministic (derived from chunk_id alone) so a
        # repeated delete for the same chunk_id, e.g. retried after a
        # failure, or an upsert computing the same id independently, always
        # targets the same Qdrant point.
        expected_ids = [
            str(uuid.uuid5(uuid.NAMESPACE_URL, "chunk-a")),
            str(uuid.uuid5(uuid.NAMESPACE_URL, "chunk-b")),
        ]
        self.assertEqual(kwargs["json"]["points"], expected_ids)

    async def test_delete_points_short_circuits_on_empty_list(self) -> None:
        retriever = QdrantRetriever("http://localhost:6333", "hixbot_wiki")
        with patch("hixbot.retriever.aiohttp.ClientSession") as session_cls:
            deleted = await retriever.delete_points(123, [])
        self.assertEqual(deleted, 0)
        session_cls.assert_not_called()

    async def test_delete_points_treats_missing_collection_as_no_op(self) -> None:
        retriever = QdrantRetriever("http://localhost:6333", "hixbot_wiki")
        session = _FakeSession(_FakeResponse(404))
        with patch("hixbot.retriever.aiohttp.ClientSession", return_value=session):
            deleted = await retriever.delete_points(123, ["chunk-a"])
        self.assertEqual(deleted, 0)


class QdrantRetrieverEnsureCollectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_treats_already_exists_as_success(self) -> None:
        retriever = QdrantRetriever("http://localhost:6333", "hixbot_wiki")
        session = _FakeSession(_FakeResponse(409))
        with patch("hixbot.retriever.aiohttp.ClientSession", return_value=session):
            # Should not raise: a 409 here means the collection already
            # exists (the common case once a guild has indexed anything
            # once), not a real failure.
            await retriever.ensure_collection(123, vector_size=4)

    async def test_propagates_other_error_statuses(self) -> None:
        retriever = QdrantRetriever("http://localhost:6333", "hixbot_wiki")
        session = _FakeSession(_FakeResponse(500))
        with patch("hixbot.retriever.aiohttp.ClientSession", return_value=session):
            with self.assertRaises(RuntimeError):
                await retriever.ensure_collection(123, vector_size=4)


class _FakeSearchResponse(_FakeResponse):
    def __init__(self, status: int = 200, result: list | None = None) -> None:
        super().__init__(status)
        self._result = result or []

    async def json(self):
        return {"result": self._result}


class QdrantRetrieverSearchTests(unittest.IsolatedAsyncioTestCase):
    async def test_search_sends_the_query_vector_and_limit(self) -> None:
        retriever = QdrantRetriever("http://localhost:6333", "hixbot_wiki")
        session = _FakeSession(_FakeSearchResponse(200))
        with patch("hixbot.retriever.aiohttp.ClientSession", return_value=session):
            await retriever.search(123, [0.1, 0.2], limit=5)
        url, kwargs = session.calls[0]
        self.assertTrue(url.endswith("/collections/hixbot_wiki_123/points/search"))
        self.assertEqual(kwargs["json"]["vector"], [0.1, 0.2])
        self.assertEqual(kwargs["json"]["limit"], 5)

    async def test_search_parses_results_into_retrieved_chunks(self) -> None:
        retriever = QdrantRetriever("http://localhost:6333", "hixbot_wiki")
        result = [
            {
                "score": 0.42,
                "payload": {
                    "chunk_id": "chunk-a",
                    "guild_id": 123,
                    "heading": "발로란트",
                    "text": "본문",
                    "path": "/data/wiki/123/server.md",
                },
            }
        ]
        session = _FakeSession(_FakeSearchResponse(200, result=result))
        with patch("hixbot.retriever.aiohttp.ClientSession", return_value=session):
            retrieved = await retriever.search(123, [0.1, 0.2])
        self.assertEqual(len(retrieved), 1)
        self.assertEqual(retrieved[0].score, 0.42)
        self.assertEqual(retrieved[0].chunk.id, "chunk-a")
        self.assertEqual(retrieved[0].chunk.heading, "발로란트")

    async def test_search_returns_empty_list_for_missing_collection(self) -> None:
        retriever = QdrantRetriever("http://localhost:6333", "hixbot_wiki")
        session = _FakeSession(_FakeSearchResponse(404))
        with patch("hixbot.retriever.aiohttp.ClientSession", return_value=session):
            retrieved = await retriever.search(123, [0.1, 0.2])
        self.assertEqual(retrieved, [])


class _FakeRetrieverForIndexer:
    def __init__(self) -> None:
        self.delete_calls: list[tuple[int, list[str]]] = []

    async def delete_points(self, guild_id: int, chunk_ids: list[str]) -> int:
        self.delete_calls.append((guild_id, chunk_ids))
        return len(chunk_ids)


class WikiIndexerDeleteTests(unittest.IsolatedAsyncioTestCase):
    async def test_delete_chunks_delegates_to_retriever(self) -> None:
        fake_retriever = _FakeRetrieverForIndexer()
        indexer = WikiIndexer(wiki=None, retriever=fake_retriever, embeddings=None)
        deleted = await indexer.delete_chunks(42, ["a", "b", "c"])
        self.assertEqual(deleted, 3)
        self.assertEqual(fake_retriever.delete_calls, [(42, ["a", "b", "c"])])


if __name__ == "__main__":
    unittest.main()
