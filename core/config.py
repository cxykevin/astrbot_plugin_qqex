"""插件配置的读取与收敛。

配置来自 AstrBot 面板写入的 JSON，用户可能填错类型或填入越界数值，
因此这里统一做类型转换与范围钳制，后续逻辑只依赖本模块产出的强类型对象。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

DEFAULT_WELCOME_TEMPLATE = (
    "{nickname} 刚刚加入了群聊。请以群友的身份自然地问候新成员，"
    "并结合本群的主题做一句简短介绍；不要提及你是机器人或 AI。"
)

DEFAULT_FILE_TEMPLATE = "[群文件] {name}\n下载链接：{url}"

MAX_TEMPLATE_LENGTH = 4000


def _to_bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        text = value.strip().lower()
        if text in {"1", "true", "yes", "on", "y"}:
            return True
        if text in {"0", "false", "no", "off", "n", ""}:
            return False
    return default


def _to_int(value: Any, default: int, *, minimum: int, maximum: int) -> int:
    if isinstance(value, bool):
        return default
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, number))


def _to_template(value: Any, default: str) -> str:
    if not isinstance(value, str):
        return default
    text = value.replace("\x00", "").strip()
    if not text:
        return default
    return text[:MAX_TEMPLATE_LENGTH]


def _to_str_tuple(value: Any) -> tuple[str, ...]:
    if isinstance(value, str):
        candidates: list[Any] = [value]
    elif isinstance(value, (list, tuple, set)):
        candidates = list(value)
    else:
        return ()
    result: list[str] = []
    for item in candidates:
        if isinstance(item, bool) or not isinstance(item, (str, int)):
            continue
        text = str(item).strip()
        if text:
            result.append(text)
    # 去重同时保持用户填写顺序。
    return tuple(dict.fromkeys(result))


@dataclass(frozen=True)
class QQEXConfig:
    """插件运行期配置快照。"""

    enable_welcome: bool = False
    welcome_template: str = DEFAULT_WELCOME_TEMPLATE
    welcome_group_whitelist: tuple[str, ...] = ()
    welcome_cooldown_seconds: int = 0
    welcome_max_chars: int = 1000
    welcome_fallback_timeout: int = 0
    enable_group_file: bool = False
    group_file_template: str = DEFAULT_FILE_TEMPLATE
    group_file_max_size_mb: int = 0
    group_file_keep_component: bool = False

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any] | None) -> "QQEXConfig":
        """从原始配置字典构造配置对象，任何非法值都回落到默认值。"""
        data: Mapping[str, Any] = raw if isinstance(raw, Mapping) else {}
        return cls(
            enable_welcome=_to_bool(data.get("enable_welcome"), False),
            welcome_template=_to_template(
                data.get("welcome_template"), DEFAULT_WELCOME_TEMPLATE
            ),
            welcome_group_whitelist=_to_str_tuple(data.get("welcome_group_whitelist")),
            welcome_cooldown_seconds=_to_int(
                data.get("welcome_cooldown_seconds"), 0, minimum=0, maximum=86400
            ),
            welcome_max_chars=_to_int(
                data.get("welcome_max_chars"), 1000, minimum=50, maximum=8000
            ),
            welcome_fallback_timeout=_to_int(
                data.get("welcome_fallback_timeout"), 0, minimum=0, maximum=600
            ),
            enable_group_file=_to_bool(data.get("enable_group_file"), False),
            group_file_template=_to_template(
                data.get("group_file_template"), DEFAULT_FILE_TEMPLATE
            ),
            group_file_max_size_mb=_to_int(
                data.get("group_file_max_size_mb"), 0, minimum=0, maximum=102400
            ),
            group_file_keep_component=_to_bool(
                data.get("group_file_keep_component"), False
            ),
        )

    def group_allowed(self, group_id: str) -> bool:
        """白名单为空表示不限制；否则群号必须精确命中。"""
        if not self.welcome_group_whitelist:
            return True
        return str(group_id) in self.welcome_group_whitelist

    def file_size_allowed(self, size: int) -> bool:
        """0 表示不限制大小；未知大小（<=0）一律放行。"""
        limit = self.group_file_max_size_mb
        if limit <= 0 or size <= 0:
            return True
        return size <= limit * 1024 * 1024
