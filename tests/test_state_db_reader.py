import os
import sqlite3
import tempfile
import unittest

from server.state_db_reader import StateDbReader


SCHEMA = """
create table sessions (
  id text primary key,
  source text,
  user_id text,
  model text,
  model_config text,
  system_prompt text,
  parent_session_id text,
  started_at real,
  ended_at real,
  end_reason text,
  message_count integer,
  tool_call_count integer,
  input_tokens integer,
  output_tokens integer,
  cache_read_tokens integer,
  cache_write_tokens integer,
  reasoning_tokens integer,
  billing_provider text,
  billing_base_url text,
  billing_mode text,
  estimated_cost_usd real,
  actual_cost_usd real,
  cost_status text,
  cost_source text,
  pricing_version text,
  title text
);
create table messages (
  id text primary key,
  session_id text,
  role text,
  content text,
  tool_call_id text,
  tool_calls text,
  tool_name text,
  timestamp real,
  token_count integer,
  finish_reason text,
  reasoning text,
  reasoning_details text,
  codex_reasoning_items text
);
"""


class StateDbReaderTests(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        con = sqlite3.connect(self.path)
        con.executescript(SCHEMA)
        con.execute("insert into sessions (id, model, parent_session_id, started_at, input_tokens, output_tokens, message_count, tool_call_count, title) values (?, ?, ?, ?, ?, ?, ?, ?, ?)", ("root", "gpt-5.4", None, 1, 10, 5, 2, 1, "Root"))
        con.execute("insert into sessions (id, model, parent_session_id, started_at, input_tokens, output_tokens, message_count, tool_call_count, title) values (?, ?, ?, ?, ?, ?, ?, ?, ?)", ("child", "MiniMax-M2.7", "root", 2, 3, 2, 1, 0, None))
        con.execute("insert into messages (id, session_id, role, content, tool_name, timestamp, token_count) values (?, ?, ?, ?, ?, ?, ?)", ("m1", "root", "assistant", "hello", None, 3, 4))
        con.commit()
        con.close()

    def tearDown(self):
        os.remove(self.path)

    def test_reads_recent_sessions_and_messages(self):
        reader = StateDbReader(self.path)

        sessions = reader.read_recent_sessions(limit=10)
        messages = reader.read_messages_for_sessions(["root"])

        self.assertEqual([s.id for s in sessions], ["child", "root"])
        self.assertEqual(sessions[0].parent_session_id, "root")
        self.assertEqual(messages[0].content, "hello")

    def test_connection_is_readonly(self):
        reader = StateDbReader(self.path)

        with self.assertRaises(sqlite3.OperationalError):
            with reader.connect() as con:
                con.execute("insert into sessions (id) values ('bad')")


if __name__ == "__main__":
    unittest.main()
