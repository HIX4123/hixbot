from __future__ import annotations

import unittest

from hixbot.bot import HixbotClient


class FakeWiki:
    def __init__(self, deleted_ids: list[str]) -> None:
        self.deleted_ids = deleted_ids
        self.delete_calls: list[tuple[int, str]] = []

    def delete(self, guild_id: int, target: str) -> list[str]:
        self.delete_calls.append((guild_id, target))
        return self.deleted_ids


class FakeIndexer:
    def __init__(self) -> None:
        self.delete_chunks_calls: list[tuple[int, list[str]]] = []
        self.reindex_guild_calls: list[int] = []
        self.reindex_guild_result = 0
        self.delete_chunks_should_fail = False

    async def delete_chunks(self, guild_id: int, chunk_ids: list[str]) -> int:
        if self.delete_chunks_should_fail:
            raise RuntimeError("qdrant unreachable")
        self.delete_chunks_calls.append((guild_id, chunk_ids))
        return len(chunk_ids)

    async def reindex_guild(self, guild_id: int) -> int:
        self.reindex_guild_calls.append(guild_id)
        return self.reindex_guild_result


class WikiDeleteWiringTests(unittest.IsolatedAsyncioTestCase):
    def make_client(self, *, wiki: FakeWiki, indexer: FakeIndexer) -> HixbotClient:
        client = object.__new__(HixbotClient)
        client.wiki = wiki
        client.indexer = indexer
        return client

    async def test_deleted_markdown_chunk_ids_are_also_removed_from_qdrant(self) -> None:
        wiki = FakeWiki(deleted_ids=["chunk-a", "chunk-b"])
        indexer = FakeIndexer()
        client = self.make_client(wiki=wiki, indexer=indexer)

        deleted, vector_delete_ok = await HixbotClient._wiki_delete(client, 123, "발로란트")

        self.assertEqual(deleted, ["chunk-a", "chunk-b"])
        self.assertTrue(vector_delete_ok)
        self.assertEqual(wiki.delete_calls, [(123, "발로란트")])
        self.assertEqual(indexer.delete_chunks_calls, [(123, ["chunk-a", "chunk-b"])])

    async def test_qdrant_delete_failure_does_not_raise_but_is_reported(self) -> None:
        # The Markdown deletion already happened; a Qdrant hiccup shouldn't
        # crash the command, but the caller needs to know it happened so it
        # doesn't tell the user the vectors are gone when they aren't.
        wiki = FakeWiki(deleted_ids=["chunk-a"])
        indexer = FakeIndexer()
        indexer.delete_chunks_should_fail = True
        client = self.make_client(wiki=wiki, indexer=indexer)

        deleted, vector_delete_ok = await HixbotClient._wiki_delete(client, 123, "발로란트")

        self.assertEqual(deleted, ["chunk-a"])
        self.assertFalse(vector_delete_ok)

    async def test_delete_with_no_matches_does_not_call_qdrant(self) -> None:
        wiki = FakeWiki(deleted_ids=[])
        indexer = FakeIndexer()
        client = self.make_client(wiki=wiki, indexer=indexer)

        deleted, vector_delete_ok = await HixbotClient._wiki_delete(client, 123, "없는항목")

        self.assertEqual(deleted, [])
        self.assertTrue(vector_delete_ok)
        self.assertEqual(indexer.delete_chunks_calls, [(123, [])])


class WikiReindexTests(unittest.IsolatedAsyncioTestCase):
    async def test_delegates_to_indexer_reindex_guild(self) -> None:
        client = object.__new__(HixbotClient)
        indexer = FakeIndexer()
        indexer.reindex_guild_result = 7
        client.indexer = indexer

        count = await HixbotClient._wiki_reindex(client, 123)

        self.assertEqual(count, 7)
        self.assertEqual(indexer.reindex_guild_calls, [123])


if __name__ == "__main__":
    unittest.main()
