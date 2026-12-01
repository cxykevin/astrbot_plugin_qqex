"""插件主逻辑的单元测试（注入、去重、文件重写、结果接管）。"""

from __future__ import annotations

import unittest

from tests import support  # noqa: F401  确保导入路径就绪
from tests.fakes import (
    FakeBridge,
    FakeContext,
    FakeEvent,
    FakeMessageObject,
    FakePlatform,
    FakeResult,
    FakeView,
)

from astrbot.api.message_components import File, Plain
from astrbot_plugin_qqex.main import WELCOME_EXTRA_KEY, Main, QQEXEventFilter

PLATFORM_ID = "aiocqhttp"


def build_plugin(**config) -> tuple[Main, FakePlatform]:
    platform = FakePlatform(platform_id=PLATFORM_ID, self_id="10000")
    context = FakeContext(platforms={PLATFORM_ID: platform})
    plugin = Main(context, config)
    return plugin, platform


def group_increase_event(user_id: int = 789, group_id: int = 123456) -> FakeEvent:
    raw = {
        "post_type": "notice",
        "notice_type": "group_increase",
        "sub_type": "approve",
        "self_id": 10000,
        "group_id": group_id,
        "user_id": user_id,
    }
    return FakeEvent(FakeMessageObject([], "", raw))


def group_upload_event(
    file_id: str = "abc", name: str = "报告.pdf", size: int = 2048
) -> FakeEvent:
    raw = {
        "post_type": "notice",
        "notice_type": "group_upload",
        "self_id": 10000,
        "group_id": 123456,
        "user_id": 789,
        "file": {"id": file_id, "name": name, "size": size, "busid": 102},
    }
    return FakeEvent(FakeMessageObject([], "", raw))


class FakeBot:
    def __init__(self, response: object) -> None:
        self.response = response
        self.calls: list[tuple[str, dict]] = []

    async def call_action(self, action: str, **params):
        self.calls.append((action, params))
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


class WelcomeFromOneBotTest(unittest.IsolatedAsyncioTestCase):
    async def test_injects_welcome_for_group_increase(self) -> None:
        plugin, platform = build_plugin(enable_welcome=True)
        event = group_increase_event()

        await plugin._on_onebot_event(event)

        self.assertTrue(event.is_stopped())
        self.assertEqual(len(platform.committed), 1)
        injected = platform.created[0]
        self.assertEqual(injected.message_str, plugin._render_welcome(
            user_id="789", group_id="123456"
        ))
        self.assertEqual(injected.group.group_id, "123456")
        self.assertEqual(injected.sender.user_id, "789")
        self.assertEqual(injected.self_id, "10000")
        self.assertEqual(injected.session_id, "123456")
        self.assertEqual(platform.committed[0].is_wake, True)
        self.assertTrue(platform.committed[0].is_at_or_wake_command)

    async def test_disabled_welcome_still_stops_notice(self) -> None:
        plugin, platform = build_plugin(enable_welcome=False)
        event = group_increase_event()

        await plugin._on_onebot_event(event)

        self.assertTrue(event.is_stopped())
        self.assertEqual(platform.committed, [])

    async def test_duplicate_notice_is_deduplicated(self) -> None:
        plugin, platform = build_plugin(enable_welcome=True)

        await plugin._on_onebot_event(group_increase_event())
        await plugin._on_onebot_event(group_increase_event())

        self.assertEqual(len(platform.committed), 1)

    async def test_whitelist_blocks_other_groups(self) -> None:
        plugin, platform = build_plugin(
            enable_welcome=True, welcome_group_whitelist=["999"]
        )

        await plugin._on_onebot_event(group_increase_event())

        self.assertEqual(platform.committed, [])

    async def test_group_cooldown_blocks_second_member(self) -> None:
        plugin, platform = build_plugin(
            enable_welcome=True, welcome_cooldown_seconds=60
        )

        await plugin._on_onebot_event(group_increase_event(user_id=1))
        await plugin._on_onebot_event(group_increase_event(user_id=2))

        self.assertEqual(len(platform.committed), 1)

    async def test_missing_platform_is_skipped(self) -> None:
        context = FakeContext(platforms={})
        plugin = Main(context, {"enable_welcome": True})

        await plugin._on_onebot_event(group_increase_event())

        self.assertEqual(context._platforms, {})


class GroupFileTest(unittest.IsolatedAsyncioTestCase):
    async def test_upload_notice_is_converted_to_link(self) -> None:
        plugin, platform = build_plugin(
            enable_group_file=True,
            group_file_template="[群文件] {name}（{size}）\n下载链接：{url}",
        )
        event = group_upload_event()
        event.bot = FakeBot({"url": "http://cdn/a.pdf"})

        await plugin._on_onebot_event(event)

        self.assertTrue(event.is_stopped())
        self.assertEqual(len(platform.committed), 1)
        text = platform.created[0].message_str
        self.assertIn("报告.pdf", text)
        self.assertIn("http://cdn/a.pdf", text)
        self.assertIn("2.0 KB", text)
        self.assertEqual(
            event.bot.calls,
            [
                (
                    "get_group_file_url",
                    {"file_id": "abc", "group_id": 123456, "busid": 102},
                )
            ],
        )

    async def test_upload_uses_default_template_without_size(self) -> None:
        plugin, platform = build_plugin(enable_group_file=True)
        event = group_upload_event()
        event.bot = FakeBot({"url": "http://cdn/a.pdf"})

        await plugin._on_onebot_event(event)

        text = platform.created[0].message_str
        self.assertEqual(text, "[群文件] 报告.pdf\n下载链接：http://cdn/a.pdf")

    async def test_oversized_upload_is_skipped(self) -> None:
        plugin, platform = build_plugin(
            enable_group_file=True, group_file_max_size_mb=1
        )
        event = group_upload_event(size=5 * 1024 * 1024)
        event.bot = FakeBot({"url": "http://cdn/a.pdf"})

        await plugin._on_onebot_event(event)

        self.assertEqual(platform.committed, [])
        self.assertEqual(event.bot.calls, [])

    async def test_upload_without_url_is_skipped(self) -> None:
        plugin, platform = build_plugin(enable_group_file=True)
        event = group_upload_event()
        event.bot = FakeBot({"url": "not-a-url"})

        await plugin._on_onebot_event(event)

        self.assertEqual(platform.committed, [])

    async def test_upload_action_error_is_swallowed(self) -> None:
        plugin, platform = build_plugin(enable_group_file=True)
        event = group_upload_event()
        event.bot = FakeBot(RuntimeError("unsupported"))

        await plugin._on_onebot_event(event)

        self.assertEqual(platform.committed, [])
        self.assertTrue(event.is_stopped())

    async def test_upload_without_bot_client_is_skipped(self) -> None:
        plugin, platform = build_plugin(enable_group_file=True)
        event = group_upload_event()

        await plugin._on_onebot_event(event)

        self.assertEqual(platform.committed, [])


class RewriteFileComponentsTest(unittest.IsolatedAsyncioTestCase):
    async def test_replaces_file_component_and_updates_text(self) -> None:
        plugin, _ = build_plugin(enable_group_file=True)
        message = FakeMessageObject(
            [Plain("看这个"), File(name="a.txt", url="http://a/1")], "看这个"
        )
        event = FakeEvent(message)

        await plugin._on_onebot_event(event)

        self.assertFalse(event.is_stopped())
        self.assertEqual(len(message.message), 1)
        self.assertIsInstance(message.message[0], Plain)
        self.assertIn("http://a/1", message.message_str)
        self.assertEqual(event.message_str, message.message_str)

    async def test_keep_mode_preserves_component(self) -> None:
        plugin, _ = build_plugin(
            enable_group_file=True, group_file_keep_component=True
        )
        message = FakeMessageObject([File(name="a.txt", url="http://a/1")], "")
        event = FakeEvent(message)

        await plugin._on_onebot_event(event)

        self.assertEqual(len(message.message), 1)
        self.assertIsInstance(message.message[0], File)
        self.assertIn("http://a/1", message.message_str)

    async def test_disabled_feature_leaves_message_untouched(self) -> None:
        plugin, _ = build_plugin(enable_group_file=False)
        message = FakeMessageObject([File(name="a.txt", url="http://a/1")], "")
        event = FakeEvent(message)

        await plugin._on_onebot_event(event)

        self.assertEqual(len(message.message), 1)
        self.assertEqual(message.message_str, "")


class QQOfficialWelcomeTest(unittest.IsolatedAsyncioTestCase):
    async def test_member_add_injects_and_sends_result(self) -> None:
        platform = FakePlatform(platform_id="qq_official", self_id="appid")
        context = FakeContext(platforms={"qq_official": platform})
        plugin = Main(context, {"enable_welcome": True})
        view = FakeView()
        plugin._bridge = FakeBridge(view)

        event = FakeEvent(
            FakeMessageObject([], "", {"type": "GROUP_MEMBER_ADD"}),
            platform_id="qq_official",
        )
        event.type = "GROUP_MEMBER_ADD"
        event.group_openid = "G1"
        event.member_openid = "M1"
        event.source = type("Source", (), {"platform_id": "qq_official"})()

        await plugin._on_qqoffice_member_add(event)

        self.assertEqual(len(platform.committed), 1)
        injected = platform.committed[0]
        self.assertIn(WELCOME_EXTRA_KEY, injected._extras)
        self.assertEqual(injected.message_obj.group, None)

        injected.set_result(FakeResult([Plain("欢迎你！")]))
        await plugin._on_decorating_result(injected)

        self.assertEqual(view.sent, ["欢迎你！"])
        self.assertTrue(injected.is_stopped())
        self.assertIsNone(injected.get_result())

    async def test_other_event_type_is_ignored(self) -> None:
        platform = FakePlatform(platform_id="qq_official")
        context = FakeContext(platforms={"qq_official": platform})
        plugin = Main(context, {"enable_welcome": True})

        event = FakeEvent(FakeMessageObject(), platform_id="qq_official")
        event.type = "GROUP_ADD_ROBOT"

        await plugin._on_qqoffice_member_add(event)

        self.assertEqual(platform.committed, [])

    async def test_disabled_welcome_is_ignored(self) -> None:
        platform = FakePlatform(platform_id="qq_official")
        context = FakeContext(platforms={"qq_official": platform})
        plugin = Main(context, {"enable_welcome": False})

        event = FakeEvent(FakeMessageObject(), platform_id="qq_official")
        event.type = "GROUP_MEMBER_ADD"
        event.group_openid = "G1"
        event.member_openid = "M1"
        event.source = type("Source", (), {"platform_id": "qq_official"})()

        await plugin._on_qqoffice_member_add(event)

        self.assertEqual(platform.committed, [])

    async def test_empty_result_does_not_send(self) -> None:
        platform = FakePlatform(platform_id="qq_official")
        context = FakeContext(platforms={"qq_official": platform})
        plugin = Main(context, {"enable_welcome": True})
        view = FakeView()
        plugin._bridge = FakeBridge(view)

        event = FakeEvent(FakeMessageObject(), platform_id="qq_official")
        event.set_extra(WELCOME_EXTRA_KEY, {"injection_id": "x", "event": event})
        event.set_result(FakeResult([]))

        await plugin._on_decorating_result(event)

        self.assertEqual(view.sent, [])
        self.assertTrue(event.is_stopped())

    async def test_unrelated_event_is_untouched(self) -> None:
        plugin, _ = build_plugin(enable_welcome=True)
        event = FakeEvent(FakeMessageObject([Plain("hi")], "hi"))
        event.set_result(FakeResult([Plain("reply")]))

        await plugin._on_decorating_result(event)

        self.assertFalse(event.is_stopped())
        self.assertIsNotNone(event.get_result())


class EventFilterTest(unittest.TestCase):
    def setUp(self) -> None:
        QQEXEventFilter.rewrite_files = False

    def tearDown(self) -> None:
        QQEXEventFilter.rewrite_files = False

    def test_notice_event_passes(self) -> None:
        self.assertTrue(QQEXEventFilter(False).filter(group_increase_event(), {}))

    def test_plain_message_rejected(self) -> None:
        event = FakeEvent(FakeMessageObject([Plain("hi")], "hi"))
        self.assertFalse(QQEXEventFilter(False).filter(event, {}))

    def test_file_message_requires_feature(self) -> None:
        event = FakeEvent(FakeMessageObject([File(name="a", url="http://a/1")], ""))
        self.assertFalse(QQEXEventFilter(False).filter(event, {}))

        QQEXEventFilter.rewrite_files = True
        self.assertTrue(QQEXEventFilter(False).filter(event, {}))

    def test_file_without_url_rejected(self) -> None:
        QQEXEventFilter.rewrite_files = True
        event = FakeEvent(FakeMessageObject([File(name="a", file="/tmp/a")], ""))
        self.assertFalse(QQEXEventFilter(False).filter(event, {}))

    def test_missing_raw_message_is_tolerated(self) -> None:
        """AstrBotMessage 不保证填充 raw_message，过滤器不能因此抛异常。"""

        class _Bare:
            pass

        event = FakeEvent()
        event.message_obj = _Bare()
        self.assertFalse(QQEXEventFilter(False).filter(event, {}))

    def test_missing_message_chain_is_tolerated(self) -> None:
        """开启群文件功能后，缺少 message 属性的事件同样不能抛异常。"""

        class _Bare:
            pass

        QQEXEventFilter.rewrite_files = True
        event = FakeEvent()
        event.message_obj = _Bare()
        self.assertFalse(QQEXEventFilter(False).filter(event, {}))


class FallbackTest(unittest.IsolatedAsyncioTestCase):
    async def test_disabled_timeout_schedules_nothing(self) -> None:
        plugin, _ = build_plugin(enable_welcome=True)
        plugin._schedule_fallback("id", None, "text")
        self.assertEqual(plugin._pending_fallbacks, {})

    async def test_cancel_removes_pending_task(self) -> None:
        plugin, _ = build_plugin(enable_welcome=True)
        plugin._schedule_fallback("id", None, "text") if False else None

        async def fake_sleep() -> None:
            return None

        task = __import__("asyncio").create_task(fake_sleep())
        plugin._pending_fallbacks["id"] = task
        plugin._cancel_fallback("id")
        self.assertEqual(plugin._pending_fallbacks, {})


if __name__ == "__main__":
    unittest.main()
