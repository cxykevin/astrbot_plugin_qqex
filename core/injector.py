"""把一条文本合成为群消息并注入 AstrBot 事件队列。

通知类事件（入群、群文件上传）本身没有可对话的文本，
这里构造一个"像是某个群成员说了这句话"的事件，让后续的
唤醒检查、LLM 请求、结果装饰、发送等流程全部复用主链路。
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from typing import Any, Mapping

from astrbot.api import logger
from astrbot.api.message_components import Plain
from astrbot.core.platform import (
    AstrBotMessage,
    Group,
    MessageMember,
    MessageType,
)

INJECTION_EXTRA_KEY = "qqex_injection"


@dataclass(frozen=True)
class InjectionTarget:
    """注入事件的会话信息。"""

    platform_id: str
    group_id: str
    user_id: str
    nickname: str = ""
    self_id: str = ""


def build_group_message(target: InjectionTarget, text: str) -> AstrBotMessage:
    """按目标会话构造一条群文本消息。"""
    message = AstrBotMessage()
    message.type = MessageType.GROUP_MESSAGE
    message.self_id = target.self_id or "qqex"
    message.session_id = target.group_id
    message.group = Group(group_id=target.group_id)
    message.sender = MessageMember(
        user_id=target.user_id or "unknown",
        nickname=target.nickname or None,
    )
    message.message = [Plain(text)]
    message.message_str = text
    message.message_id = f"qqex-{uuid.uuid4().hex}"
    # raw_message 保持 None：aiocqhttp 适配器会据此走 send_group_msg，
    # 也不会被误判成 OneBot 通知事件。
    message.raw_message = None
    message.timestamp = int(time.time())
    return message


def inject_group_message(
    platform: Any,
    target: InjectionTarget,
    text: str,
    *,
    extra: Mapping[str, Any] | None = None,
) -> Any | None:
    """注入事件并立即提交到平台队列。

    Returns:
        注入的事件对象；平台缺失或提交失败时返回 ``None``。
    """
    if platform is None or not text:
        return None

    try:
        event = platform.create_event(build_group_message(target, text))
        # 直接注入的事件没有 @ 或唤醒词，需要显式标记为已唤醒，
        # 否则会被唤醒检查丢弃。
        event.is_wake = True
        event.is_at_or_wake_command = True
        for key, value in (extra or {}).items():
            event.set_extra(key, value)
        event.set_extra("qqex_injected", True)
        platform.commit_event(event)
    except Exception as exc:  # noqa: BLE001 - 注入失败不应影响原事件处理
        logger.error(f"[qqex] 注入群消息失败: {exc!r}")
        return None

    return event
