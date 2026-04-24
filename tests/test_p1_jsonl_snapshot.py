import json
import os
import tempfile
import unittest

from server.jsonl_tailer import JsonlTailer


class JsonlSnapshotReadTests(unittest.TestCase):
    def test_snapshot_reads_are_repeatable_and_not_consumed_by_prior_poll(self):
        with tempfile.TemporaryDirectory() as sessions_dir:
            path = os.path.join(sessions_dir, "session-root.jsonl")
            with open(path, "w", encoding="utf-8") as f:
                f.write(json.dumps({"role": "user", "content": "第一次", "timestamp": "2026-04-22T10:00:00"}, ensure_ascii=False) + "\n")
                f.write(json.dumps({"role": "assistant", "content": "第二次", "timestamp": "2026-04-22T10:00:01"}, ensure_ascii=False) + "\n")

            tailer = JsonlTailer(sessions_dir)
            first = tailer.read_snapshot_messages_for_sessions(["session-root"], limit_per_session=10)
            second = tailer.read_snapshot_messages_for_sessions(["session-root"], limit_per_session=10)

            self.assertEqual([m.content for m in first], ["第一次", "第二次"])
            self.assertEqual([m.content for m in second], ["第一次", "第二次"])
            self.assertEqual({m.raw_source for m in second}, {"jsonl"})


if __name__ == "__main__":
    unittest.main()
