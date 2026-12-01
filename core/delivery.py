"""LLM 结果到纯文本的转换。"""

from __future__ import annotations

from typing import Any

from astrbot.api.message_components import Plain


def extract_plain_text(result: Any) -> str:
    """拼接结果链中的纯文本段。

    QQ 官方接口只接受文本内容，图片、At 等消息段会被丢弃；
    因此这里只收集 ``Plain``，并返回去除首尾空白的字符串。
    """
    chain = getattr(result, "chain", None)
    if not chain:
        return ""

    parts: list[str] = []
    for component in chain:
        if isinstance(component, Plain):
            text = getattr(component, "text", "")
            if text:
                parts.append(str(text))
    return "".join(parts).strip()
