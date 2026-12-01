"""消息段替身，字段与 astrbot.core.message.components 保持一致。"""

from __future__ import annotations


class BaseMessageComponent:
    type: str = "base"

    def __init__(self, **kwargs) -> None:
        for key, value in kwargs.items():
            setattr(self, key, value)


class Plain(BaseMessageComponent):
    type = "Plain"

    def __init__(self, text: str = "") -> None:
        self.text = text


class File(BaseMessageComponent):
    type = "File"

    def __init__(self, name: str = "", file: str = "", url: str = "") -> None:
        self.name = name
        self.file_ = file
        self.url = url


__all__ = ["BaseMessageComponent", "File", "Plain"]
