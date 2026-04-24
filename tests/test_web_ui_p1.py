import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


class WebUiP1Tests(unittest.TestCase):
    def test_index_exposes_connection_meta_slots(self):
        html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")

        self.assertIn("connectionDetail", html)
        self.assertIn("最近更新时间", html)
        self.assertIn("连接状态", html)

    def test_app_renders_connection_and_event_source_metadata(self):
        js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")

        self.assertIn("renderConnectionStatus", js)
        self.assertIn("state.connection", js)
        self.assertIn("connectionDetail", js)
        self.assertIn("latest_update_at", js)
        self.assertIn("raw_source", js)
        self.assertIn("eventTypeText", js)
        self.assertIn("sourceText", js)
        self.assertIn("连接状态", js)
        self.assertIn("最近更新时间", js)
        self.assertIn("function currentServiceOrigin()", js)
        self.assertIn("window.location?.origin", js)

    def test_styles_include_connection_levels_and_timeline_meta(self):
        css = (ROOT / "web" / "styles.css").read_text(encoding="utf-8")

        self.assertIn(".connection.degraded", css)
        self.assertIn(".connection-detail", css)
        self.assertIn(".timeline-meta", css)


if __name__ == "__main__":
    unittest.main()
