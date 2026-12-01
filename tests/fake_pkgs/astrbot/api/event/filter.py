"""事件过滤器替身，仅保留插件用到的装饰器与基类。"""

from __future__ import annotations

from typing import Any, Callable


class CustomFilter:
    def __init__(self, raise_error: bool = True, **kwargs: Any) -> None:
        self.raise_error = raise_error

    def filter(self, event: Any, cfg: Any) -> bool:  # pragma: no cover - 基类默认实现
        return True


class PlatformAdapterType:
    AIOCQHTTP = "aiocqhttp"
    QQOFFICIAL = "qq_official"
    QQOFFICIAL_WEBHOOK = "qq_official_webhook"


def _attach(handler: Callable[..., Any], event_filter: Any) -> Callable[..., Any]:
    filters = getattr(handler, "__event_filters__", None)
    if filters is None:
        filters = []
        setattr(handler, "__event_filters__", filters)
    filters.append(event_filter)
    return handler


def custom_filter(custom_type: Any, raise_error: bool = True):
    def decorator(handler: Callable[..., Any]) -> Callable[..., Any]:
        return _attach(handler, custom_type(raise_error))

    return decorator


def platform_adapter_type(platform_type: Any):
    def decorator(handler: Callable[..., Any]) -> Callable[..., Any]:
        return _attach(handler, platform_type)

    return decorator


def _hook(name: str):
    def factory(*args: Any, **kwargs: Any):
        def decorator(handler: Callable[..., Any]) -> Callable[..., Any]:
            return _attach(handler, name)

        return decorator

    return factory


on_decorating_result = _hook("on_decorating_result")
on_plugin_loaded = _hook("on_plugin_loaded")
on_plugin_unloaded = _hook("on_plugin_unloaded")


__all__ = [
    "CustomFilter",
    "PlatformAdapterType",
    "custom_filter",
    "on_decorating_result",
    "on_plugin_loaded",
    "on_plugin_unloaded",
    "platform_adapter_type",
]
