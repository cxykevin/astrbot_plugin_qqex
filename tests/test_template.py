"""模板渲染的单元测试。"""

from __future__ import annotations

import unittest
from datetime import datetime

from tests import support  # noqa: F401  确保导入路径就绪

from astrbot_plugin_qqex.core.template import (
    file_variables,
    normalize_variables,
    render_template,
    welcome_variables,
)


class RenderTemplateTest(unittest.TestCase):
    def test_substitutes_known_variables(self) -> None:
        self.assertEqual(
            render_template("{nickname} 加入 {group_id}", {"nickname": "小明", "group_id": "1"}),
            "小明 加入 1",
        )

    def test_unknown_variable_becomes_empty(self) -> None:
        self.assertEqual(render_template("你好{nobody}", {"nickname": "x"}), "你好")

    def test_invalid_format_spec_falls_back(self) -> None:
        self.assertEqual(
            render_template("{nickname:>} 你好", {"nickname": "小明"}),
            "小明 你好",
        )

    def test_truncates_long_text(self) -> None:
        rendered = render_template("{nickname}", {"nickname": "x" * 100}, max_chars=10)
        self.assertEqual(len(rendered), 10)
        self.assertTrue(rendered.endswith("…"))

    def test_blank_template_returns_empty(self) -> None:
        self.assertEqual(render_template("   ", {"nickname": "x"}), "")

    def test_none_values_render_empty(self) -> None:
        self.assertEqual(render_template("[{nickname}]", {"nickname": None}), "[]")

    def test_datetime_values_are_formatted(self) -> None:
        moment = datetime(2026, 1, 2, 3, 4, 5)
        self.assertEqual(
            normalize_variables({"when": moment})["when"], "2026-01-02 03:04:05"
        )


class WelcomeVariablesTest(unittest.TestCase):
    def test_nickname_falls_back_to_user_id(self) -> None:
        variables = welcome_variables(user_id="openid-1", group_id="g1")
        self.assertEqual(variables["nickname"], "openid-1")
        self.assertEqual(variables["member_openid"], "openid-1")
        self.assertEqual(variables["group_openid"], "g1")

    def test_nickname_kept_when_present(self) -> None:
        variables = welcome_variables(nickname="小明", user_id="123")
        self.assertEqual(variables["nickname"], "小明")

    def test_date_fields(self) -> None:
        moment = datetime(2026, 12, 1, 9, 5)
        variables = welcome_variables(now=moment)
        self.assertEqual(variables["date"], "2026-12-01")
        self.assertEqual(variables["time"], "09:05")
        self.assertEqual(variables["datetime"], "2026-12-01 09:05")


class FileVariablesTest(unittest.TestCase):
    def test_size_is_human_readable(self) -> None:
        self.assertEqual(file_variables(name="a", url="u", size=1536)["size"], "1.5 KB")
        self.assertEqual(file_variables(name="a", url="u", size=512)["size"], "512 B")

    def test_unknown_size_is_empty(self) -> None:
        self.assertEqual(file_variables(name="a", url="u")["size"], "")
        self.assertEqual(file_variables(name="a", url="u", size=0)["size"], "")


if __name__ == "__main__":
    unittest.main()
