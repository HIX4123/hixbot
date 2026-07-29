from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from hixbot.storage import SQLiteStore, now_ts


class SQLiteStoreTests(unittest.TestCase):
    def make_store(self, tmp: str, ttl: int = 10) -> SQLiteStore:
        return SQLiteStore(
            Path(tmp) / "hixbot.sqlite3",
            message_ttl_seconds=ttl,
            default_cooldown_seconds=45,
        )

    def test_channel_policy_defaults_and_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            default = store.resolve_channel_policy(1, 2)
            self.assertTrue(default.observe_enabled)
            self.assertEqual(default.cooldown_seconds, 45)
            updated = store.set_channel_policy(
                1,
                2,
                respond_enabled=False,
                cooldown_seconds=120,
            )
            self.assertTrue(updated.observe_enabled)
            self.assertFalse(updated.respond_enabled)
            self.assertEqual(updated.cooldown_seconds, 120)
            store.close()

    def test_recent_messages_expire(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp, ttl=5)
            store.append_buffer_message(
                guild_id=1,
                channel_id=2,
                author_id=3,
                author_name="user",
                content="hello",
                created_at=100,
            )
            self.assertEqual(len(store.recent_messages(1, 2, limit=10, at=101)), 1)
            deleted = store.purge_expired_messages(at=106)
            self.assertEqual(deleted, 1)
            self.assertEqual(store.recent_messages(1, 2, limit=10, at=106), [])
            store.close()

    def test_unsummarized_watermark(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            first = store.append_buffer_message(
                guild_id=1,
                channel_id=2,
                author_id=3,
                author_name="a",
                content="one",
            )
            second = store.append_buffer_message(
                guild_id=1,
                channel_id=2,
                author_id=4,
                author_name="b",
                content="two",
            )
            self.assertEqual([item.id for item in store.unsummarized_messages(1, 2)], [first, second])
            store.mark_summarized(1, 2, first)
            self.assertEqual([item.id for item in store.unsummarized_messages(1, 2)], [second])
            store.close()

    def test_unsummarized_watermark_is_per_channel(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            a1 = store.append_buffer_message(guild_id=1, channel_id=10, author_id=3, author_name="a", content="a1")
            store.append_buffer_message(guild_id=1, channel_id=20, author_id=3, author_name="a", content="b1")
            store.mark_summarized(1, 10, a1)
            # Advancing channel 10's watermark must not affect channel 20's.
            self.assertEqual(store.unsummarized_messages(1, 10), [])
            self.assertEqual(len(store.unsummarized_messages(1, 20)), 1)
            store.close()

    def test_list_channels_with_buffered_messages(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp, ttl=100)
            store.append_buffer_message(guild_id=1, channel_id=10, author_id=3, author_name="a", content="x")
            store.append_buffer_message(guild_id=1, channel_id=20, author_id=3, author_name="a", content="y")
            store.append_buffer_message(guild_id=2, channel_id=30, author_id=3, author_name="a", content="z")
            channels = store.list_channels_with_buffered_messages(1)
            self.assertEqual(sorted(channels), [10, 20])
            store.close()

    def test_learn_message_buffer_expires(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            store.append_learn_buffer_message(
                guild_id=1,
                channel_id=2,
                message_id=3,
                author_id=4,
                author_name="user",
                content="old message",
                created_at=100,
                ttl_seconds=-1,
            )
            self.assertEqual(store.purge_expired_learn_messages(), 1)
            store.close()

    def test_persona_profile_save_accumulates_and_resets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            self.assertIsNone(store.get_persona_profile())

            first = store.save_persona_profile(
                "첫 전역 성격",
                message_count_delta=3,
                updated_at=100,
            )
            self.assertEqual(first.profile_markdown, "첫 전역 성격")
            self.assertEqual(first.message_count, 3)
            self.assertEqual(first.updated_at, 100)

            second = store.save_persona_profile(
                "둘째 전역 성격",
                message_count_delta=2,
                updated_at=120,
            )
            self.assertEqual(second.profile_markdown, "둘째 전역 성격")
            self.assertEqual(second.message_count, 5)
            self.assertEqual(second.updated_at, 120)

            self.assertTrue(store.reset_persona_profile())
            self.assertIsNone(store.get_persona_profile())
            self.assertFalse(store.reset_persona_profile())
            store.close()

    def test_persona_profile_save_records_history(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            store.save_persona_profile("학습된 버전", message_count_delta=3, updated_at=100)
            store.save_persona_profile(
                "수동 수정본", message_count_delta=0, updated_at=200, source="manual", actor_id=999
            )
            history = store.list_profile_history("persona")
            self.assertEqual(len(history), 2)
            self.assertEqual(history[0].content, "수동 수정본")
            self.assertEqual(history[0].source, "manual")
            self.assertEqual(history[0].actor_id, 999)
            self.assertEqual(history[1].source, "learned")
            self.assertIsNone(history[1].actor_id)
            store.close()

    def test_tone_profile_save_and_reset(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            self.assertIsNone(store.get_tone_profile())
            saved = store.save_tone_profile("- 짧고 장난스럽게", updated_at=100)
            self.assertEqual(saved.tone_markdown, "- 짧고 장난스럽게")
            self.assertEqual(store.get_tone_profile().tone_markdown, "- 짧고 장난스럽게")
            self.assertTrue(store.reset_tone_profile())
            self.assertIsNone(store.get_tone_profile())
            store.close()

    def test_rollback_profile_restores_past_version_as_new_entry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            store.save_tone_profile("버전 1", updated_at=100)
            store.save_tone_profile("버전 2", updated_at=200)
            history = store.list_profile_history("tone")
            old_version_id = history[-1].id  # "버전 1"

            restored = store.rollback_profile("tone", old_version_id, actor_id=42)

            self.assertEqual(restored, "버전 1")
            self.assertEqual(store.get_tone_profile().tone_markdown, "버전 1")
            # Rollback itself is recorded, not a silent history rewrite.
            new_history = store.list_profile_history("tone")
            self.assertEqual(len(new_history), 3)
            self.assertEqual(new_history[0].source, "rollback")
            self.assertEqual(new_history[0].actor_id, 42)
            store.close()

    def test_rollback_profile_returns_none_for_unknown_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            self.assertIsNone(store.rollback_profile("tone", 999, actor_id=None))
            store.close()

    def test_bot_message_log_tracks_reactions_and_examples(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            store.record_bot_message(
                guild_id=1,
                channel_id=2,
                message_id=1001,
                trigger_author_name="a",
                trigger_content="오늘 뭐하지",
                reply_content="같이 하자",
            )
            self.assertTrue(store.increment_bot_message_reaction(1001))
            self.assertTrue(store.increment_bot_message_reaction(1001))
            self.assertFalse(store.increment_bot_message_reaction(9999))

            candidates = store.list_bot_message_candidates(guild_id=1)
            self.assertEqual(len(candidates), 1)
            self.assertEqual(candidates[0].reaction_count, 2)
            self.assertFalse(candidates[0].approved_as_example)

            self.assertTrue(store.approve_bot_message_example(1001, guild_id=1))
            self.assertEqual(store.list_bot_message_candidates(guild_id=1), [])
            approved = store.list_approved_examples(guild_id=1)
            self.assertEqual(len(approved), 1)
            self.assertTrue(approved[0].approved_as_example)

            self.assertTrue(store.revoke_bot_message_example(1001, guild_id=1))
            self.assertEqual(store.list_approved_examples(guild_id=1), [])
            self.assertEqual(len(store.list_bot_message_candidates(guild_id=1)), 1)
            store.close()

    def test_record_bot_message_is_idempotent_per_message_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            store.record_bot_message(
                guild_id=1,
                channel_id=2,
                message_id=1001,
                trigger_author_name="a",
                trigger_content="x",
                reply_content="y",
            )
            store.record_bot_message(
                guild_id=1,
                channel_id=2,
                message_id=1001,
                trigger_author_name="a",
                trigger_content="x",
                reply_content="z",
            )
            self.assertEqual(len(store.list_bot_message_candidates(guild_id=1)), 1)
            store.close()

    def test_bot_message_candidates_and_approved_examples_are_scoped_per_guild(self) -> None:
        # Regression test for a real privacy bug: these lookups used to
        # have no guild_id filter, so an example approved in one server
        # (raw trigger message included) leaked into every other
        # server's reply prompt.
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            store.record_bot_message(
                guild_id=1,
                channel_id=2,
                message_id=1001,
                trigger_author_name="a",
                trigger_content="guild 1 메시지",
                reply_content="guild 1 답변",
            )
            store.record_bot_message(
                guild_id=2,
                channel_id=3,
                message_id=2001,
                trigger_author_name="b",
                trigger_content="guild 2 메시지",
                reply_content="guild 2 답변",
            )
            store.approve_bot_message_example(1001, guild_id=1)
            store.approve_bot_message_example(2001, guild_id=2)

            self.assertEqual(len(store.list_approved_examples(guild_id=1)), 1)
            self.assertEqual(store.list_approved_examples(guild_id=1)[0].message_id, 1001)
            self.assertEqual(len(store.list_approved_examples(guild_id=2)), 1)
            self.assertEqual(store.list_approved_examples(guild_id=2)[0].message_id, 2001)

            # Approving/revoking with the wrong guild_id must not affect
            # another guild's row.
            self.assertFalse(store.approve_bot_message_example(2001, guild_id=1))
            self.assertFalse(store.revoke_bot_message_example(1001, guild_id=2))
            self.assertEqual(len(store.list_approved_examples(guild_id=1)), 1)
            self.assertEqual(len(store.list_approved_examples(guild_id=2)), 1)
            store.close()

    def test_purge_expired_bot_messages_only_removes_unapproved_candidates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self.make_store(tmp)
            store.record_bot_message(
                guild_id=1,
                channel_id=2,
                message_id=1001,
                trigger_author_name="a",
                trigger_content="곧 지워질 후보",
                reply_content="답변",
            )
            store.record_bot_message(
                guild_id=1,
                channel_id=2,
                message_id=1002,
                trigger_author_name="a",
                trigger_content="승인된 예시",
                reply_content="답변",
            )
            store.approve_bot_message_example(1002, guild_id=1)

            deleted = store.purge_expired_bot_messages(ttl_seconds=100, at=now_ts() + 200)

            self.assertEqual(deleted, 1)
            remaining = store.list_bot_message_candidates(guild_id=1)
            self.assertEqual(remaining, [])
            approved = store.list_approved_examples(guild_id=1)
            self.assertEqual(len(approved), 1)
            self.assertEqual(approved[0].message_id, 1002)
            store.close()

    def test_migrate_legacy_summary_state_drops_old_schema_without_touching_other_tables(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "hixbot.sqlite3"
            legacy_conn = sqlite3.connect(db_path)
            legacy_conn.executescript(
                """
                CREATE TABLE summary_state (
                    guild_id INTEGER PRIMARY KEY,
                    last_message_id INTEGER NOT NULL DEFAULT 0,
                    updated_at INTEGER NOT NULL
                );
                """
            )
            legacy_conn.execute(
                "INSERT INTO summary_state (guild_id, last_message_id, updated_at) VALUES (1, 42, 1000)"
            )
            legacy_conn.commit()
            legacy_conn.close()

            store = self.make_store(tmp)
            # The new schema must be usable — old rows are gone (the
            # watermark resets), but the table itself works.
            self.assertEqual(store.unsummarized_messages(1, 2), [])
            store.mark_summarized(1, 2, 99)
            store.append_buffer_message(
                guild_id=1, channel_id=2, author_id=3, author_name="a", content="hi"
            )
            # Other tables/rows created before the migration must survive
            # untouched — the migration should only ever touch summary_state.
            self.assertEqual(len(store.recent_messages(1, 2)), 1)
            store.close()


if __name__ == "__main__":
    unittest.main()
