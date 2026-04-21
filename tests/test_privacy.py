import unittest

from server.privacy import redact_sensitive_text, summarize_content


class PrivacyTests(unittest.TestCase):
    def test_redacts_common_secret_patterns(self):
        value = redact_sensitive_text("api_key=abc123 token: xyz sk-abcdefghijkl")

        self.assertIn("api_key=[REDACTED]", value)
        self.assertIn("token: [REDACTED]", value)
        self.assertNotIn("abc123", value)
        self.assertNotIn("xyz", value)
        self.assertNotIn("sk-abcdefghijkl", value)

    def test_summarize_content_redacts_and_truncates(self):
        summary = summarize_content("hello api_key=secret " + "x" * 200, max_length=40)

        self.assertLessEqual(len(summary), 40)
        self.assertIn("[REDACTED]", summary)
        self.assertNotIn("secret", summary)
        self.assertTrue(summary.endswith("…"))

    def test_summarize_content_removes_thinking_blocks(self):
        summary = summarize_content("<think>private reasoning</think>用户可见任务", max_length=80)

        self.assertNotIn("private reasoning", summary)
        self.assertNotIn("<think>", summary)
        self.assertIn("用户可见任务", summary)

    def test_summarize_content_handles_unclosed_thinking_prefix(self):
        summary = summarize_content("<think>private reasoning without closing tag", max_length=80)

        self.assertNotIn("private reasoning", summary)
        self.assertNotIn("<think>", summary)
        self.assertEqual(summary, "")

    def test_summarize_content_drops_system_like_messages(self):
        summary = summarize_content('[SYSTEM: internal instruction for hidden planning]', max_length=80)

        self.assertEqual(summary, "")

    def test_summarize_content_drops_tool_noise_payloads(self):
        summary = summarize_content('{"tool":"browser_snapshot","snapshot":"- document","element_count":0}', max_length=120)

        self.assertEqual(summary, "")


if __name__ == "__main__":
    unittest.main()
