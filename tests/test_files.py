"""群文件消息段转换的单元测试。"""

from __future__ import annotations

import unittest

from tests import support  # noqa: F401  确保导入路径就绪

from astrbot.api.message_components import File, Plain
from astrbot_plugin_qqex.core.files import (
    file_url,
    is_http_url,
    render_file_text,
    split_file_components,
)

TEMPLATE = "[群文件] {name}\n下载链接：{url}"


class IsHttpUrlTest(unittest.TestCase):
    def test_http_urls(self) -> None:
        self.assertTrue(is_http_url("http://a.com/x"))
        self.assertTrue(is_http_url("HTTPS://a.com/x"))
        self.assertTrue(is_http_url("  https://a.com/x  "))

    def test_non_urls(self) -> None:
        self.assertFalse(is_http_url("/tmp/a.txt"))
        self.assertFalse(is_http_url("file:///tmp/a.txt"))
        self.assertFalse(is_http_url(None))
        self.assertFalse(is_http_url(123))


class FileUrlTest(unittest.TestCase):
    def test_prefers_url_field(self) -> None:
        component = File(name="a.txt", file="http://a/1", url="http://a/2")
        self.assertEqual(file_url(component), "http://a/2")

    def test_falls_back_to_file_field(self) -> None:
        component = File(name="a.txt", file="http://a/1")
        self.assertEqual(file_url(component), "http://a/1")

    def test_local_path_has_no_url(self) -> None:
        component = File(name="a.txt", file="/tmp/a.txt")
        self.assertEqual(file_url(component), "")


class SplitFileComponentsTest(unittest.TestCase):
    def test_replaces_file_component_with_link_text(self) -> None:
        components = [Plain("看这个"), File(name="a.txt", url="http://a/1")]
        kept, lines = split_file_components(components, template=TEMPLATE)

        self.assertEqual(len(kept), 1)
        self.assertIsInstance(kept[0], Plain)
        self.assertEqual(lines, ["[群文件] a.txt\n下载链接：http://a/1"])

    def test_keep_mode_retains_component(self) -> None:
        components = [File(name="a.txt", url="http://a/1")]
        kept, lines = split_file_components(components, template=TEMPLATE, keep=True)

        self.assertEqual(len(kept), 1)
        self.assertIsInstance(kept[0], File)
        self.assertEqual(len(lines), 1)

    def test_duplicate_urls_are_deduplicated(self) -> None:
        components = [
            File(name="a.txt", url="http://a/1"),
            File(name="b.txt", url="http://a/1"),
        ]
        kept, lines = split_file_components(components, template=TEMPLATE)
        self.assertEqual(kept, [])
        self.assertEqual(len(lines), 1)

    def test_file_without_url_is_kept(self) -> None:
        component = File(name="a.txt", file="/tmp/a.txt")
        kept, lines = split_file_components([component], template=TEMPLATE)
        self.assertEqual(kept, [component])
        self.assertEqual(lines, [])

    def test_plain_components_are_untouched(self) -> None:
        components = [Plain("hi")]
        kept, lines = split_file_components(components, template=TEMPLATE)
        self.assertEqual(kept, components)
        self.assertEqual(lines, [])

    def test_empty_input(self) -> None:
        self.assertEqual(split_file_components([], template=TEMPLATE), ([], []))

    def test_unnamed_file_uses_placeholder(self) -> None:
        _, lines = split_file_components(
            [File(name="", url="http://a/1")], template=TEMPLATE
        )
        self.assertIn("群文件", lines[0])


class RenderFileTextTest(unittest.TestCase):
    def test_renders_size_when_known(self) -> None:
        text = render_file_text(
            "{name} {size} {url}", name="a.txt", url="http://a/1", size=2048
        )
        self.assertEqual(text, "a.txt 2.0 KB http://a/1")


if __name__ == "__main__":
    unittest.main()
