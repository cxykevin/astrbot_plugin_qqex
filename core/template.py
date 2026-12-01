"""模板渲染与模板变量构造。

模板由用户在面板中填写，因此渲染必须是"不会抛异常"的：
未知占位符渲染成空串，非法格式说明符退化为逐项替换，超长结果按配置截断。
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Mapping

_PLACEHOLDER_RE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


class _SafeDict(dict):
    """缺失的键返回空串，避免 KeyError 中断整条欢迎语。"""

    def __missing__(self, key: str) -> str:
        return ""


def _stringify(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    return str(value)


def normalize_variables(variables: Mapping[str, Any]) -> dict[str, str]:
    """把任意类型的变量统一成字符串，供模板安全替换。"""
    return {str(key): _stringify(value) for key, value in variables.items()}


def render_template(
    template: str,
    variables: Mapping[str, Any],
    *,
    max_chars: int = 1000,
) -> str:
    """渲染模板；返回去除首尾空白的文本，可能为空串。"""
    text = (template or "").strip()
    if not text:
        return ""

    values = normalize_variables(variables)
    try:
        rendered = text.format_map(_SafeDict(values))
    except (ValueError, IndexError, KeyError):
        # 形如 {nickname:>} 的非法格式说明符无法用 format 处理，
        # 退化为只替换合法占位符，保证仍然能输出内容。
        rendered = _PLACEHOLDER_RE.sub(
            lambda match: values.get(match.group(1), ""), text
        )

    rendered = rendered.strip()
    if max_chars > 0 and len(rendered) > max_chars:
        rendered = rendered[: max(0, max_chars - 1)].rstrip() + "…"
    return rendered


def welcome_variables(
    *,
    nickname: str = "",
    user_id: str = "",
    group_id: str = "",
    bot_name: str = "",
    now: datetime | None = None,
) -> dict[str, str]:
    """构造欢迎语模板变量。

    QQ 官方接口只返回 openid，没有昵称，此时用 ID 兜底，
    以免渲染出" 刚刚加入了群聊"这种缺失主语的句子。
    """
    moment = now or datetime.now()
    display_name = (nickname or "").strip() or (user_id or "").strip()
    return {
        "nickname": display_name,
        "user_id": user_id,
        "member_openid": user_id,
        "group_id": group_id,
        "group_openid": group_id,
        "bot_name": bot_name,
        "date": moment.strftime("%Y-%m-%d"),
        "time": moment.strftime("%H:%M"),
        "datetime": moment.strftime("%Y-%m-%d %H:%M"),
    }


def file_variables(*, name: str, url: str, size: Any = None) -> dict[str, str]:
    """构造群文件模板变量；大小未知时渲染为空串。"""
    return {
        "name": name,
        "url": url,
        "size": _format_size(size),
    }


def _format_size(size: Any) -> str:
    try:
        number = float(size)
    except (TypeError, ValueError):
        return ""
    if number <= 0:
        return ""
    units = ("B", "KB", "MB", "GB", "TB")
    index = 0
    while number >= 1024 and index < len(units) - 1:
        number /= 1024
        index += 1
    if index == 0:
        return f"{int(number)} B"
    return f"{number:.1f} {units[index]}"
