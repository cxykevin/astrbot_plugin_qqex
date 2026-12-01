"""解析 OneBot v11 通知事件。

AstrBot 把未识别的通知事件也包装成空文本的群消息事件，
因此需要在消息处理入口先把通知类事件识别出来。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class GroupIncreaseNotice:
    """群成员增加通知。"""

    platform_id: str
    group_id: str
    user_id: str
    self_id: str
    sub_type: str


@dataclass(frozen=True)
class GroupFileNotice:
    """群文件上传通知。"""

    platform_id: str
    group_id: str
    user_id: str
    self_id: str
    file_id: str
    file_name: str
    file_size: int
    busid: int | None


def _get(raw: Any, key: str) -> Any:
    getter = getattr(raw, "get", None)
    if not callable(getter):
        return None
    try:
        return getter(key)
    except Exception:  # noqa: BLE001 - 第三方事件对象取值失败时按缺失处理
        return None


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def parse_notice(
    raw: Any, platform_id: str
) -> GroupIncreaseNotice | GroupFileNotice | None:
    """把 OneBot 通知事件解析成结构化对象。

    Returns:
        群成员增加、群文件上传通知，或 ``None``（不是通知事件 / 字段不全）。
    """
    if _get(raw, "post_type") != "notice":
        return None

    notice_type = _get(raw, "notice_type")
    if notice_type == "group_increase":
        group_id = _text(_get(raw, "group_id"))
        user_id = _text(_get(raw, "user_id"))
        if not group_id or not user_id:
            return None
        return GroupIncreaseNotice(
            platform_id=platform_id,
            group_id=group_id,
            user_id=user_id,
            self_id=_text(_get(raw, "self_id")),
            sub_type=_text(_get(raw, "sub_type")) or "approve",
        )

    if notice_type == "group_upload":
        group_id = _text(_get(raw, "group_id"))
        file_info = _get(raw, "file")
        if not group_id or not isinstance(file_info, dict):
            return None
        file_id = _text(file_info.get("id"))
        if not file_id:
            return None
        return GroupFileNotice(
            platform_id=platform_id,
            group_id=group_id,
            user_id=_text(_get(raw, "user_id")),
            self_id=_text(_get(raw, "self_id")),
            file_id=file_id,
            file_name=_text(file_info.get("name")) or "群文件",
            file_size=_int_or_none(file_info.get("size")) or 0,
            busid=_int_or_none(file_info.get("busid")),
        )

    return None
