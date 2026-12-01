"""astrbot.api.event 的替身。"""

from __future__ import annotations

from . import filter


class AstrMessageEvent:
    """事件基类替身，测试中使用自定义 FakeEvent。"""

    def __init__(self) -> None:
        self.message_obj = None
        self.message_str = ""
        self.is_wake = False
        self.is_at_or_wake_command = False


__all__ = ["AstrMessageEvent", "filter"]
