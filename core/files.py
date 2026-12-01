"""把群文件消息段转换成「文件名 + 下载链接」文本。

AstrBot 原生会把 File 消息段下载到本地并注入
``[File Attachment: name ..., path ...]``，模型未必能读取本地路径；
这里改用平台给出的 http 链接，模型可以借助网页读取工具直接打开。
"""

from __future__ import annotations

from typing import Any, Sequence

from astrbot.api.message_components import File

from .template import file_variables, render_template

_HTTP_PREFIXES = ("http://", "https://")
_MAX_FILE_TEXT_CHARS = 2000
_DEFAULT_FILE_NAME = "群文件"


def is_http_url(value: Any) -> bool:
    """判断是否为可远程访问的 http(s) 链接。"""
    if not isinstance(value, str):
        return False
    return value.strip().lower().startswith(_HTTP_PREFIXES)


def file_url(component: File) -> str:
    """取出文件消息段中的下载链接；本地路径不算链接。"""
    for candidate in (
        getattr(component, "url", ""),
        getattr(component, "file_", ""),
    ):
        if is_http_url(candidate):
            return str(candidate).strip()
    return ""


def render_file_text(
    template: str,
    *,
    name: str,
    url: str,
    size: Any = None,
) -> str:
    """按模板渲染一条群文件说明文本。"""
    return render_template(
        template,
        file_variables(name=name, url=url, size=size),
        max_chars=_MAX_FILE_TEXT_CHARS,
    )


def split_file_components(
    components: Sequence[Any],
    *,
    template: str,
    keep: bool = False,
) -> tuple[list[Any], list[str]]:
    """拆出带链接的文件消息段。

    Args:
        components: 原始消息链。
        template: 文件文本模板。
        keep: 为 True 时保留原文件消息段，仅额外追加链接文本。

    Returns:
        ``(保留的消息段, 需要追加的文本行)``。无法取得链接、或模板渲染为空的
        文件消息段会原样保留，避免丢失信息。
    """
    kept: list[Any] = []
    lines: list[str] = []
    seen: set[str] = set()

    for component in components:
        if isinstance(component, File):
            url = file_url(component)
            if url:
                if url in seen:
                    # 同一链接已经生成过文本，重复的文件消息段直接丢弃，
                    # 否则它会退回原生下载流程，模型反而读到本地路径。
                    if keep:
                        kept.append(component)
                    continue

                name = (
                    (getattr(component, "name", "") or "").strip()
                    or _DEFAULT_FILE_NAME
                )
                text = render_file_text(template, name=name, url=url)
                if text:
                    seen.add(url)
                    lines.append(text)
                    if keep:
                        kept.append(component)
                    continue

        kept.append(component)

    return kept, lines
