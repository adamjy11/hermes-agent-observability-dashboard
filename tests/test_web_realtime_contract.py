import unittest
from pathlib import Path


class WebRealtimeContractTests(unittest.TestCase):
    def test_frontend_prefers_sse_and_keeps_polling_fallback(self):
        content = Path("/Users/adam/Downloads/hermes-agent-observability-dashboard/web/app.js").read_text(encoding="utf-8")

        self.assertIn("new EventSource('/events')", content)
        self.assertIn("function connectEventStream()", content)
        self.assertIn("setInterval(refresh, 5000)", content)
        self.assertIn("if (!window.EventSource)", content)

    def test_frontend_handles_backend_outage_without_raw_fetch_error(self):
        content = Path("/Users/adam/Downloads/hermes-agent-observability-dashboard/web/app.js").read_text(encoding="utf-8")

        self.assertIn("function renderConnectionIssue", content)
        self.assertIn("后端未连接，正在自动重试", content)
        self.assertIn("保留上一次成功加载的数据", content)
        self.assertIn("function currentServiceOrigin()", content)
        self.assertIn("window.location?.origin", content)
        self.assertNotIn("加载失败：${error.message}", content)


if __name__ == "__main__":
    unittest.main()
