"""OneBot 通知解析的单元测试。"""

from __future__ import annotations

import unittest

from tests import support  # noqa: F401  确保导入路径就绪

from astrbot_plugin_qqex.core.notices import (
    GroupFileNotice,
    GroupIncreaseNotice,
    parse_notice,
)


class ParseNoticeTest(unittest.TestCase):
    def test_group_increase(self) -> None:
        raw = {
            "post_type": "notice",
            "notice_type": "group_increase",
            "sub_type": "approve",
            "self_id": 10000,
            "group_id": 123456,
            "user_id": 789,
        }
        notice = parse_notice(raw, "aiocqhttp")
        self.assertIsInstance(notice, GroupIncreaseNotice)
        assert isinstance(notice, GroupIncreaseNotice)
        self.assertEqual(notice.platform_id, "aiocqhttp")
        self.assertEqual(notice.group_id, "123456")
        self.assertEqual(notice.user_id, "789")
        self.assertEqual(notice.self_id, "10000")
        self.assertEqual(notice.sub_type, "approve")

    def test_group_increase_without_sub_type_defaults(self) -> None:
        raw = {
            "post_type": "notice",
            "notice_type": "group_increase",
            "group_id": 1,
            "user_id": 2,
        }
        notice = parse_notice(raw, "p")
        assert isinstance(notice, GroupIncreaseNotice)
        self.assertEqual(notice.sub_type, "approve")

    def test_group_upload(self) -> None:
        raw = {
            "post_type": "notice",
            "notice_type": "group_upload",
            "group_id": 123,
            "user_id": 456,
            "file": {"id": "abc", "name": "报告.pdf", "size": 2048, "busid": 102},
        }
        notice = parse_notice(raw, "p")
        self.assertIsInstance(notice, GroupFileNotice)
        assert isinstance(notice, GroupFileNotice)
        self.assertEqual(notice.file_id, "abc")
        self.assertEqual(notice.file_name, "报告.pdf")
        self.assertEqual(notice.file_size, 2048)
        self.assertEqual(notice.busid, 102)

    def test_group_upload_without_busid(self) -> None:
        raw = {
            "post_type": "notice",
            "notice_type": "group_upload",
            "group_id": 1,
            "file": {"id": "abc", "name": "a.txt"},
        }
        notice = parse_notice(raw, "p")
        assert isinstance(notice, GroupFileNotice)
        self.assertIsNone(notice.busid)
        self.assertEqual(notice.file_size, 0)

    def test_group_upload_missing_file_id_is_ignored(self) -> None:
        raw = {
            "post_type": "notice",
            "notice_type": "group_upload",
            "group_id": 1,
            "file": {"name": "a.txt"},
        }
        self.assertIsNone(parse_notice(raw, "p"))

    def test_group_upload_missing_file_object_is_ignored(self) -> None:
        raw = {"post_type": "notice", "notice_type": "group_upload", "group_id": 1}
        self.assertIsNone(parse_notice(raw, "p"))

    def test_message_event_is_ignored(self) -> None:
        raw = {"post_type": "message", "message_type": "group", "group_id": 1}
        self.assertIsNone(parse_notice(raw, "p"))

    def test_other_notice_type_is_ignored(self) -> None:
        raw = {"post_type": "notice", "notice_type": "notify", "group_id": 1}
        self.assertIsNone(parse_notice(raw, "p"))

    def test_missing_group_id_is_ignored(self) -> None:
        raw = {
            "post_type": "notice",
            "notice_type": "group_increase",
            "user_id": 2,
        }
        self.assertIsNone(parse_notice(raw, "p"))

    def test_non_mapping_raw_is_ignored(self) -> None:
        self.assertIsNone(parse_notice(object(), "p"))
        self.assertIsNone(parse_notice(None, "p"))

    def test_none_value_does_not_become_literal_none(self) -> None:
        raw = {
            "post_type": "notice",
            "notice_type": "group_increase",
            "group_id": None,
            "user_id": 2,
        }
        self.assertIsNone(parse_notice(raw, "p"))


if __name__ == "__main__":
    unittest.main()
