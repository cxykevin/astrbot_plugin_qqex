"""与 astrbot_plugin_qqoffice_expand 扩展服务的绑定封装。

QQ 官方机器人适配器不产生"成员入群"事件，只能由扩展插件
（astrbot_plugin_qqoffice_expand）补齐。该插件通过
``get_service(api_version=1)`` 暴露服务对象，本模块负责：

1. 在插件加载完成 / 本插件初始化时尝试绑定；
2. 订阅成员入群事件并保存取消订阅句柄；
3. 把扩展事件转换成可发送消息的视图对象。
"""

from __future__ import annotations

from typing import Any, Callable

QQOFFICE_PLUGIN = "astrbot_plugin_qqoffice_expand"
SERVICE_API_VERSION = 1
MEMBER_ADD_EVENT = "GROUP_MEMBER_ADD"


class QQOfficeBridge:
    """扩展服务的生命周期与调用代理。"""

    def __init__(
        self,
        context: Any,
        logger: Any,
        *,
        on_member_add: Callable[[Any], Any] | None = None,
    ) -> None:
        self._context = context
        self._logger = logger
        self._on_member_add = on_member_add
        self._service: Any | None = None
        self._unsubscribers: list[Callable[[], Any]] = []

    @property
    def bound(self) -> bool:
        """是否已成功绑定到扩展服务。"""
        return self._service is not None

    def try_bind(self) -> bool:
        """尝试绑定扩展服务，返回是否处于已绑定状态。"""
        service = self._resolve_service()
        if service is None:
            return False
        if service is self._service:
            return True

        # 服务对象变化（扩展插件重载）时先清理旧订阅，避免重复回调。
        self.unbind()
        self._service = service

        if self._on_member_add is not None:
            try:
                unsubscribe = service.on(MEMBER_ADD_EVENT, self._on_member_add)
            except Exception as exc:  # noqa: BLE001 - 订阅失败按未绑定处理
                self._logger.error(f"[qqex] 订阅群成员事件失败: {exc!r}")
                self._service = None
                return False
            if callable(unsubscribe):
                self._unsubscribers.append(unsubscribe)

        self._logger.info("[qqex] 已接入 qqoffice_expand 扩展事件")
        return True

    def unbind(self) -> None:
        """取消订阅并释放服务引用。"""
        for unsubscribe in self._unsubscribers:
            try:
                unsubscribe()
            except Exception as exc:  # noqa: BLE001 - 取消订阅失败无需中断流程
                self._logger.debug(f"[qqex] 取消订阅失败: {exc!r}")
        self._unsubscribers.clear()
        self._service = None

    def view_for_event(self, event: Any) -> Any | None:
        """把扩展事件转换成可调用 ``send_rich`` 的视图对象。"""
        if self._service is None:
            return None
        try:
            return self._service.for_event(event)
        except Exception as exc:  # noqa: BLE001 - 事件与视图不匹配时跳过
            self._logger.warning(f"[qqex] 构造消息视图失败: {exc!r}")
            return None

    def _resolve_service(self) -> Any | None:
        try:
            metadata = self._context.get_registered_star(QQOFFICE_PLUGIN)
        except Exception as exc:  # noqa: BLE001 - 插件注册表不可用时跳过
            self._logger.debug(f"[qqex] 查询扩展插件失败: {exc!r}")
            return None

        if metadata is None or not getattr(metadata, "activated", False):
            return None

        getter = getattr(getattr(metadata, "star_cls", None), "get_service", None)
        if not callable(getter):
            return None

        try:
            service = getter(api_version=SERVICE_API_VERSION)
        except Exception as exc:  # noqa: BLE001 - 版本不兼容时保持未绑定
            self._logger.warning(f"[qqex] 扩展服务不可用: {exc!r}")
            return None

        if not self._is_ready(service):
            return None
        return service

    def _is_ready(self, service: Any) -> bool:
        try:
            status = service.get_status()
        except Exception as exc:  # noqa: BLE001 - 服务尚未初始化
            self._logger.debug(f"[qqex] 读取扩展服务状态失败: {exc!r}")
            return False
        return isinstance(status, dict) and bool(status.get("ready"))
