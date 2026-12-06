import unittest

from tech_report.telegram import latest_chat_id


class LatestChatIdTest(unittest.TestCase):
    def test_returns_none_without_updates(self):
        self.assertIsNone(latest_chat_id([]))

    def test_returns_chat_of_most_recent_message(self):
        updates = [
            {"update_id": 1, "message": {"chat": {"id": 111}}},
            {"update_id": 2, "message": {"chat": {"id": 222}}},
        ]
        self.assertEqual(latest_chat_id(updates), 222)

    def test_skips_updates_without_message(self):
        updates = [
            {"update_id": 1, "message": {"chat": {"id": 111}}},
            {"update_id": 2, "my_chat_member": {}},
        ]
        self.assertEqual(latest_chat_id(updates), 111)

    def test_reads_edited_messages(self):
        updates = [{"update_id": 1, "edited_message": {"chat": {"id": 333}}}]
        self.assertEqual(latest_chat_id(updates), 333)


if __name__ == "__main__":
    unittest.main()
