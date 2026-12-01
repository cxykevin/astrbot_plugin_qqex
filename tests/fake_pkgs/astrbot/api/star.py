"""astrbot.api.star 的替身。"""

from __future__ import annotations

from typing import Any


class Context:
    """上下文替身，测试中由子类提供具体行为。"""

    def get_platform_inst(self, platform_id: str) -> Any | None:
        return None

    def get_registered_star(self, star_name: str) -> Any | None:
        return None


class Star:
    def __init__(self, context: Context, config: Any | None = None) -> None:
        self.context = context
        self.config = config

    async def initialize(self) -> None:
        return None

    async def terminate(self) -> None:
        return None


__all__ = ["Context", "Star"]
