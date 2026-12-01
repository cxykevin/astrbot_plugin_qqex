"""astrbot.core.platform 的替身。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


class MessageType:
    GROUP_MESSAGE = "GroupMessage"
    FRIEND_MESSAGE = "FriendMessage"
    OTHER_MESSAGE = "OtherMessage"


@dataclass
class MessageMember:
    user_id: str
    nickname: str | None = None


@dataclass
class Group:
    group_id: str
    group_name: str | None = None


class AstrBotMessage:
    def __init__(self) -> None:
        self.type: Any = None
        self.self_id: str = ""
        self.session_id: str = ""
        self.message_id: str = ""
        self.group: Group | None = None
        self.sender: MessageMember | None = None
        self.message: list[Any] = []
        self.message_str: str = ""
        self.raw_message: Any = None
        self.timestamp: int = 0


__all__ = ["AstrBotMessage", "Group", "MessageMember", "MessageType"]
