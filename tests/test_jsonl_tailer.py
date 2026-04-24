import json
import os
import tempfile
import unittest

from server.jsonl_tailer import JsonlTailer


class JsonlTailerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.sessions_dir = self.tmp.name
        self.path = os.path.join(self.sessions_dir, "session-root.jsonl")
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(json.dumps({"role": "user", "content": "做一个 P1", "timestamp": "2026-04-22T10:00:00"}, ensure_ascii=False) + "\n")
            f.write(json.dumps({"role": "assistant", "content": "收到", "timestamp": "2026-04-22T10:00:01"}, ensure_ascii=False) + "\n")
            f.write("not-json\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_reads_jsonl_messages_as_incremental_records(self):
        tailer = JsonlTailer(self.sessions_dir)

        messages = tailer.read_messages_for_sessions(["session-root"], limit_per_session=10)

        self.assertEqual([m.role for m in messages], ["user", "assistant"])
        self.assertEqual(messages[0].session_id, "session-root")
        self.assertEqual(messages[0].content, "做一个 P1")
        self.assertGreater(messages[0].timestamp, 0)

    def test_skips_already_seen_offsets_until_file_grows(self):
        tailer = JsonlTailer(self.sessions_dir)
        first = tailer.read_messages_for_sessions(["session-root"], limit_per_session=10)

        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"role": "tool", "tool_name": "terminal", "content": "ok", "timestamp": "2026-04-22T10:00:02"}, ensure_ascii=False) + "\n")
        second = tailer.read_messages_for_sessions(["session-root"], limit_per_session=10)

        self.assertEqual(len(first), 2)
        self.assertEqual(len(second), 1)
        self.assertEqual(second[0].tool_name, "terminal")
    def test_matches_real_hermes_session_filename_exactly(self):
        realish_path = os.path.join(self.sessions_dir, "20260422_100730_14bad8d1.jsonl")
        with open(realish_path, "w", encoding="utf-8") as f:
            f.write(json.dumps({"role": "session_meta", "model": "gpt-5.4", "timestamp": "2026-04-22T10:07:30"}, ensure_ascii=False) + "\n")
            f.write(json.dumps({"role": "user", "content": "hi", "timestamp": "2026-04-22T10:07:31"}, ensure_ascii=False) + "\n")

        tailer = JsonlTailer(self.sessions_dir)
        messages = tailer.read_messages_for_sessions(["20260422_100730_14bad8d1"], limit_per_session=10)

        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0].session_id, "20260422_100730_14bad8d1")
        self.assertEqual(messages[0].raw_source, "jsonl")
        self.assertEqual(messages[0].content, "hi")


if __name__ == "__main__":
    unittest.main()
