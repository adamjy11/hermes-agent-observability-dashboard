import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


class WebUiTests(unittest.TestCase):
    def test_index_uses_chinese_copy(self):
        html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")

        self.assertIn("Hermes Agent 观测台", html)
        self.assertIn("进行中任务", html)
        self.assertIn("活跃主模型流", html)
        self.assertIn("活跃副模型流", html)
        self.assertIn("立即刷新", html)
        self.assertIn("全部", html)
        self.assertIn("搜索任务", html)
        self.assertIn("仅看当前任务", html)
        self.assertIn("全部模型", html)
        self.assertIn("taskDetail", html)
        self.assertIn("任务详情", html)
        self.assertIn("请选择一个任务", html)

    def test_app_renders_task_list_filters_and_detail_linkage(self):
        js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")

        self.assertIn("task-list", js)
        self.assertIn("当前任务", js)
        self.assertIn("主模型占比", js)
        self.assertIn("副模型占比", js)
        self.assertIn("display_title", js)
        self.assertIn("searchKeyword", js)
        self.assertIn("currentOnly", js)
        self.assertIn("modelFilter", js)
        self.assertIn("refreshButton", js)
        self.assertIn("updateModelOptions", js)
        self.assertIn("selectedTaskId", js)
        self.assertIn("data-task-id", js)
        self.assertIn("loadTaskDetail", js)
        self.assertIn("/api/tasks/${encodeURIComponent(taskId)}", js)
        self.assertIn("renderTaskDetail", js)
        self.assertIn("基础信息", js)
        self.assertIn("进度来源", js)
        self.assertIn("主模型流 / 副模型流", js)
        self.assertIn("活动判断", js)
        self.assertIn("近期事件时间线", js)
        self.assertIn("暂无近期事件", js)
        self.assertIn("暂无 Token 指标", js)
        self.assertIn("setInterval(refresh, 5000)", js)
        self.assertIn("filteredTasks", js)
        self.assertIn("syncSelectionWithVisibleTasks", js)
        self.assertIn("filteredTasks.some((task) => task.task_id === state.selectedTaskId)", js)
        self.assertIn("renderDetailPlaceholder()", js)
        self.assertIn("autoSelectSingleVisibleTask", js)
        self.assertIn("filteredTasks.length !== 1", js)
        self.assertIn("loadTaskDetail(filteredTasks[0].task_id)", js)

    def test_styles_include_detail_panel_and_selected_row(self):
        css = (ROOT / "web" / "styles.css").read_text(encoding="utf-8")

        self.assertIn(".workspace", css)
        self.assertIn(".detail-panel", css)
        self.assertIn(".task-row.selected", css)
        self.assertIn(".timeline", css)
        self.assertIn(".refresh-button", css)


if __name__ == "__main__":
    unittest.main()
