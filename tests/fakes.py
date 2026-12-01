"""事件、平台、扩展服务的测试替身。"""

from __future__ import annotations

from typing import Any


class FakeMessageObject:
    def __init__(
        self,
        message: list[Any] | None = None,
        message_str: str = "",
        raw_message: Any = None,
    ) -> None:
        self.message = list(message or [])
        self.message_str = message_str
        self.raw_message = raw_message
        self.group = None
        self.sender = None


class FakeEvent:
    """满足插件所用到的 AstrMessageEvent 接口。"""

    def __init__(
        self,
        message_obj: FakeMessageObject | None = None,
        *,
        platform_id: str = "aiocqhttp",
    ) -> None:
        self.message_obj = message_obj or FakeMessageObject()
        self.message_str = self.message_obj.message_str
        self.is_wake = False
        self.is_at_or_wake_command = False
        self._extras: dict[str, Any] = {}
        self._result: Any = None
        self._stopped = False
        self._platform_id = platform_id

    def get_platform_id(self) -> str:
        return self._platform_id

    def set_extra(self, key: str, value: Any) -> None:
        self._extras[key] = value

    def get_extra(self, key: str, default: Any = None) -> Any:
        return self._extras.get(key, default)

    def stop_event(self) -> None:
        self._stopped = True

    def is_stopped(self) -> bool:
        return self._stopped

    def get_result(self) -> Any:
        return self._result

    def set_result(self, result: Any) -> None:
        self._result = result

    def clear_result(self) -> None:
        self._result = None


class FakePlatform:
    """记录创建与提交的事件，便于断言注入结果。"""

    def __init__(self, platform_id: str = "aiocqhttp", self_id: str = "10000") -> None:
        self.platform_id = platform_id
        self.self_id = self_id
        self.appid = self_id
        self.created: list[Any] = []
        self.committed: list[FakeEvent] = []

    def create_event(self, message: Any) -> FakeEvent:
        self.created.append(message)
        event = FakeEvent(
            FakeMessageObject(message.message, message.message_str),
            platform_id=self.platform_id,
        )
        event.astrbot_message = message
        return event

    def commit_event(self, event: FakeEvent) -> None:
        self.committed.append(event)


class FakeResult:
    def __init__(self, chain: list[Any] | None = None) -> None:
        self.chain = list(chain or [])


class FakeView:
    def __init__(self) -> None:
        self.sent: list[str] = []

    async def send_rich(self, *, content: str = "") -> None:
        self.sent.append(content)


class FakeBridge:
    def __init__(self, view: FakeView | None = None) -> None:
        self.view = view or FakeView()

    def view_for_event(self, event: Any) -> FakeView:
        return self.view


class FakeContext:
    def __init__(
        self,
        platforms: dict[str, Any] | None = None,
        stars: dict[str, Any] | None = None,
    ) -> None:
        self._platforms = dict(platforms or {})
        self._stars = dict(stars or {})

    def get_platform_inst(self, platform_id: str) -> Any | None:
        return self._platforms.get(platform_id)

    def get_registered_star(self, star_name: str) -> Any | None:
        return self._stars.get(star_name)
