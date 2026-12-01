"""配置收敛的单元测试。"""

from __future__ import annotations

import unittest

from tests import support  # noqa: F401  确保导入路径就绪

from astrbot_plugin_qqex.core.config import (
    DEFAULT_FILE_TEMPLATE,
    DEFAULT_WELCOME_TEMPLATE,
    QQEXConfig,
)


class QQEXConfigTest(unittest.TestCase):
    def test_defaults(self) -> None:
        conf = QQEXConfig.from_mapping({})
        self.assertFalse(conf.enable_welcome)
        self.assertFalse(conf.enable_group_file)
        self.assertEqual(conf.welcome_template, DEFAULT_WELCOME_TEMPLATE)
        self.assertEqual(conf.group_file_template, DEFAULT_FILE_TEMPLATE)
        self.assertEqual(conf.welcome_group_whitelist, ())
        self.assertEqual(conf.welcome_fallback_timeout, 0)

    def test_non_mapping_input_falls_back_to_defaults(self) -> None:
        conf = QQEXConfig.from_mapping(None)
        self.assertEqual(conf, QQEXConfig())

    def test_bool_coercion(self) -> None:
        self.assertTrue(QQEXConfig.from_mapping({"enable_welcome": "true"}).enable_welcome)
        self.assertTrue(QQEXConfig.from_mapping({"enable_welcome": 1}).enable_welcome)
        self.assertFalse(QQEXConfig.from_mapping({"enable_welcome": "off"}).enable_welcome)
        self.assertFalse(QQEXConfig.from_mapping({"enable_welcome": "???"}).enable_welcome)

    def test_int_clamping(self) -> None:
        conf = QQEXConfig.from_mapping(
            {
                "welcome_max_chars": 1,
                "welcome_cooldown_seconds": -5,
                "welcome_fallback_timeout": 9999,
            }
        )
        self.assertEqual(conf.welcome_max_chars, 50)
        self.assertEqual(conf.welcome_cooldown_seconds, 0)
        self.assertEqual(conf.welcome_fallback_timeout, 600)

    def test_invalid_int_uses_default(self) -> None:
        conf = QQEXConfig.from_mapping({"welcome_max_chars": "abc"})
        self.assertEqual(conf.welcome_max_chars, 1000)

    def test_bool_is_not_accepted_as_int(self) -> None:
        conf = QQEXConfig.from_mapping({"welcome_max_chars": True})
        self.assertEqual(conf.welcome_max_chars, 1000)

    def test_template_falls_back_when_blank(self) -> None:
        self.assertEqual(
            QQEXConfig.from_mapping({"welcome_template": "   "}).welcome_template,
            DEFAULT_WELCOME_TEMPLATE,
        )
        self.assertEqual(
            QQEXConfig.from_mapping({"group_file_template": 123}).group_file_template,
            DEFAULT_FILE_TEMPLATE,
        )

    def test_whitelist_parsing(self) -> None:
        conf = QQEXConfig.from_mapping(
            {"welcome_group_whitelist": ["123", " 456 ", "123", 789, None, True]}
        )
        self.assertEqual(conf.welcome_group_whitelist, ("123", "456", "789"))

    def test_whitelist_accepts_single_string(self) -> None:
        conf = QQEXConfig.from_mapping({"welcome_group_whitelist": "123"})
        self.assertEqual(conf.welcome_group_whitelist, ("123",))

    def test_group_allowed(self) -> None:
        self.assertTrue(QQEXConfig.from_mapping({}).group_allowed("123"))
        conf = QQEXConfig.from_mapping({"welcome_group_whitelist": ["123"]})
        self.assertTrue(conf.group_allowed("123"))
        self.assertFalse(conf.group_allowed("456"))

    def test_file_size_allowed(self) -> None:
        unlimited = QQEXConfig.from_mapping({})
        self.assertTrue(unlimited.file_size_allowed(10**9))
        self.assertTrue(unlimited.file_size_allowed(0))

        limited = QQEXConfig.from_mapping({"group_file_max_size_mb": 2})
        self.assertTrue(limited.file_size_allowed(2 * 1024 * 1024))
        self.assertFalse(limited.file_size_allowed(2 * 1024 * 1024 + 1))
        self.assertTrue(limited.file_size_allowed(0))


if __name__ == "__main__":
    unittest.main()
