"""QQ 扩展增强插件入口。

提供两项与 QQ 通知事件相关的能力：

1. 入群欢迎：OneBot 走 ``group_increase`` 通知，QQ 官方机器人走
   ``astrbot_plugin_qqoffice_expand`` 的 ``GROUP_MEMBER_ADD`` 事件。
   两条路径都会向主链路注入一条群消息，由 LLM 生成欢迎语。
2. 群文件转链接：把 ``File`` 消息段与 ``group_upload`` 通知转成
   「文件名 + 下载链接」文本，便于模型直接读取。

两个关键实现约束（均来自 AstrBot 主链路行为）：

- 注入的事件必须显式标记 ``is_wake``，否则会被唤醒检查直接丢弃；
- QQ 官方适配器在会话没有缓存 ``msg_id`` 时会跳过 ``send_by_session``，
  因此官方机器人路径需要在 ``on_decorating_result`` 中接管结果，
  改用扩展服务的 ``send_rich`` 投递。
"""

from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any, ClassVar

from astrbot.api import AstrBotConfig, logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.message_components import File
from astrbot.api.star import Context, Star

from .core.bridge import QQOfficeBridge
from .core.config import QQEXConfig
from .core.delivery import extract_plain_text
from .core.files import file_url, is_http_url, render_file_text, split_file_components
from .core.injector import InjectionTarget, inject_group_message
from .core.notices import GroupFileNotice, GroupIncreaseNotice, parse_notice
from .core.template import render_template, welcome_variables

WELCOME_EXTRA_KEY = "qqex_welcome"
DEDUP_WINDOW_SECONDS = 120
RECENT_PRUNE_THRESHOLD = 4096


class QQEXEventFilter(filter.CustomFilter):
    """只放行本插件关心的事件。

    AstrBot 的唤醒检查会把「有 handler 过滤器通过」的事件视为已唤醒，
    因此过滤器必须精确匹配；否则每一条群通知都会触发一次空消息的 LLM 请求。
    """

    #: 是否处理带 http 链接的文件消息，由插件实例在初始化时写入。
    rewrite_files: ClassVar[bool] = False

    def filter(self, event: AstrMessageEvent, cfg: AstrBotConfig) -> bool:
        # AstrBotMessage 只在适配器侧填充 raw_message / message，
        # 这里必须容忍属性缺失：过滤器抛异常会触发 AstrBot 向会话发送错误提示。
        if parse_notice(getattr(event.message_obj, "raw_message", None), "") is not None:
            return True
        if not type(self).rewrite_files:
            return False
        return any(
            isinstance(component, File) and file_url(component)
            for component in getattr(event.message_obj, "message", None) or []
        )


class Main(Star):
    def __init__(self, context: Context, config: AstrBotConfig | None = None):
        super().__init__(context, config)
        self.conf = QQEXConfig.from_mapping(config)
        self._bridge = QQOfficeBridge(
            context,
            logger,
            on_member_add=self._on_qqoffice_member_add,
        )
        self._pending_fallbacks: dict[str, asyncio.Task] = {}
        self._recent: dict[tuple[str, str, str, str], float] = {}
        self._group_recent: dict[tuple[str, str, str], float] = {}

    # ------------------------------------------------------------------
    # 生命周期
    # ------------------------------------------------------------------

    async def initialize(self) -> None:
        QQEXEventFilter.rewrite_files = self.conf.enable_group_file
        if not self.conf.enable_welcome:
            return
        if not self._bridge.try_bind():
            logger.info("[qqex] qqoffice_expand 尚未就绪，等待其加载完成后再接入")

    async def terminate(self) -> None:
        for task in self._pending_fallbacks.values():
            task.cancel()
        self._pending_fallbacks.clear()
        self._bridge.unbind()

    @filter.on_plugin_loaded()
    async def _on_plugin_loaded(self, metadata: Any) -> None:
        if getattr(metadata, "name", "") != "astrbot_plugin_qqoffice_expand":
            return
        if not self.conf.enable_welcome:
            return
        self._bridge.try_bind()

    @filter.on_plugin_unloaded()
    async def _on_plugin_unloaded(self, metadata: Any) -> None:
        if getattr(metadata, "name", "") == "astrbot_plugin_qqoffice_expand":
            self._bridge.unbind()

    # ------------------------------------------------------------------
    # OneBot：通知事件与文件消息
    # ------------------------------------------------------------------

    @filter.custom_filter(QQEXEventFilter, False)
    @filter.platform_adapter_type(filter.PlatformAdapterType.AIOCQHTTP)
    async def _on_onebot_event(self, event: AstrMessageEvent) -> None:
        notice = parse_notice(
            getattr(event.message_obj, "raw_message", None), event.get_platform_id()
        )
        if notice is not None:
            # 通知事件不是用户发言，必须阻止它继续进入 LLM 流程。
            event.stop_event()
            if isinstance(notice, GroupIncreaseNotice):
                await self._welcome_from_notice(event, notice)
            elif isinstance(notice, GroupFileNotice):
                await self._link_uploaded_file(event, notice)
            return

        self._rewrite_file_components(event)

    async def _welcome_from_notice(
        self, event: AstrMessageEvent, notice: GroupIncreaseNotice
    ) -> None:
        if not self.conf.enable_welcome:
            return
        if not self.conf.group_allowed(notice.group_id):
            return
        if not self._accept(
            "onebot", notice.platform_id, notice.group_id, notice.user_id
        ):
            return

        platform = self.context.get_platform_inst(notice.platform_id)
        if platform is None:
            logger.warning(f"[qqex] 平台实例不存在: {notice.platform_id}")
            return

        text = self._render_welcome(user_id=notice.user_id, group_id=notice.group_id)
        if not text:
            return

        inject_group_message(
            platform,
            InjectionTarget(
                platform_id=notice.platform_id,
                group_id=notice.group_id,
                user_id=notice.user_id,
                self_id=notice.self_id,
            ),
            text,
        )

    async def _link_uploaded_file(
        self, event: AstrMessageEvent, notice: GroupFileNotice
    ) -> None:
        if not self.conf.enable_group_file:
            return
        if not self.conf.file_size_allowed(notice.file_size):
            logger.info(
                f"[qqex] 跳过超大群文件 {notice.file_name}（{notice.file_size} B）"
            )
            return

        url = await self._resolve_group_file_url(event, notice)
        if not url:
            return

        text = render_file_text(
            self.conf.group_file_template,
            name=notice.file_name,
            url=url,
            size=notice.file_size,
        )
        if not text:
            return

        platform = self.context.get_platform_inst(notice.platform_id)
        if platform is None:
            logger.warning(f"[qqex] 平台实例不存在: {notice.platform_id}")
            return

        inject_group_message(
            platform,
            InjectionTarget(
                platform_id=notice.platform_id,
                group_id=notice.group_id,
                user_id=notice.user_id,
                self_id=notice.self_id,
            ),
            text,
        )

    async def _resolve_group_file_url(
        self, event: AstrMessageEvent, notice: GroupFileNotice
    ) -> str:
        bot = getattr(event, "bot", None)
        if bot is None:
            logger.warning("[qqex] 当前事件没有 OneBot 客户端，无法获取群文件链接")
            return ""

        params: dict[str, Any] = {"file_id": notice.file_id}
        try:
            params["group_id"] = int(notice.group_id)
        except (TypeError, ValueError):
            params["group_id"] = notice.group_id
        if notice.busid is not None:
            params["busid"] = notice.busid

        try:
            response = await bot.call_action("get_group_file_url", **params)
        except Exception as exc:  # noqa: BLE001 - 协议端不支持时降级为不处理
            logger.warning(f"[qqex] 获取群文件链接失败: {exc!r}")
            return ""

        if not isinstance(response, dict):
            return ""
        url = response.get("url")
        if not url and isinstance(response.get("data"), dict):
            url = response["data"].get("url")
        return str(url).strip() if is_http_url(url) else ""

    def _rewrite_file_components(self, event: AstrMessageEvent) -> None:
        if not self.conf.enable_group_file:
            return

        message = event.message_obj
        kept, lines = split_file_components(
            getattr(message, "message", None) or [],
            template=self.conf.group_file_template,
            keep=self.conf.group_file_keep_component,
        )
        if not lines:
            return

        message.message = kept
        merged = "\n".join(
            part
            for part in [(getattr(message, "message_str", "") or "").strip(), *lines]
            if part
        )
        message.message_str = merged
        # 主链路使用 event.message_str 作为 LLM 输入，需要同步更新。
        event.message_str = merged

    # ------------------------------------------------------------------
    # QQ 官方机器人：入群事件与结果投递
    # ------------------------------------------------------------------

    async def _on_qqoffice_member_add(self, event: Any) -> None:
        if not self.conf.enable_welcome:
            return
        if getattr(event, "type", None) != "GROUP_MEMBER_ADD":
            return

        group_id = str(getattr(event, "group_openid", "") or "")
        user_id = str(getattr(event, "member_openid", "") or "")
        if not group_id or not user_id:
            return

        platform_id = str(
            getattr(getattr(event, "source", None), "platform_id", "") or ""
        )
        if not platform_id:
            logger.debug("[qqex] 入群事件缺少来源平台，跳过")
            return

        if not self.conf.group_allowed(group_id):
            return
        if not self._accept("qqoffice", platform_id, group_id, user_id):
            return

        platform = self.context.get_platform_inst(platform_id)
        if platform is None:
            logger.warning(f"[qqex] 平台实例不存在: {platform_id}")
            return

        text = self._render_welcome(user_id=user_id, group_id=group_id)
        if not text:
            return

        injection_id = uuid.uuid4().hex
        injected = inject_group_message(
            platform,
            InjectionTarget(
                platform_id=platform_id,
                group_id=group_id,
                user_id=user_id,
                self_id=self._platform_self_id(platform),
            ),
            text,
            extra={WELCOME_EXTRA_KEY: {"injection_id": injection_id, "event": event}},
        )
        if injected is None:
            return
        self._schedule_fallback(injection_id, event, text)

    @filter.on_decorating_result()
    async def _on_decorating_result(self, event: AstrMessageEvent) -> None:
        meta = event.get_extra(WELCOME_EXTRA_KEY)
        if not isinstance(meta, dict):
            return

        self._cancel_fallback(str(meta.get("injection_id") or ""))
        try:
            text = extract_plain_text(event.get_result())
            if text:
                await self._send_via_qqoffice(meta.get("event"), text)
            else:
                logger.warning("[qqex] 欢迎语为空，跳过发送")
        finally:
            # 官方适配器没有 msg_id 时会跳过发送，这里接管后必须清空结果，
            # 避免响应阶段重复尝试并打印误导性告警。
            # 先停止再清空：stop_event() 在结果为 None 时会新建一个空结果，
            # 反序调用才能让最终状态保持为「已停止且无结果」。
            event.stop_event()
            event.clear_result()

    async def _send_via_qqoffice(self, office_event: Any, text: str) -> bool:
        view = self._bridge.view_for_event(office_event)
        if view is None:
            logger.warning("[qqex] 未绑定 qqoffice_expand 服务，无法发送欢迎语")
            return False
        try:
            await view.send_rich(content=text)
        except Exception as exc:  # noqa: BLE001 - 发送失败只记录，不影响主流程
            logger.error(f"[qqex] 发送欢迎语失败: {exc!r}")
            return False
        return True

    def _schedule_fallback(
        self, injection_id: str, office_event: Any, text: str
    ) -> None:
        timeout = self.conf.welcome_fallback_timeout
        if timeout <= 0:
            return
        task = asyncio.create_task(
            self._fallback_later(injection_id, office_event, text, timeout)
        )
        self._pending_fallbacks[injection_id] = task

    async def _fallback_later(
        self, injection_id: str, office_event: Any, text: str, timeout: int
    ) -> None:
        await asyncio.sleep(timeout)
        # 先摘除自己再发送：投递路径会 pop 同一个键，二者只有一个能成功。
        if self._pending_fallbacks.pop(injection_id, None) is None:
            return
        logger.warning(f"[qqex] {timeout}s 内未产出欢迎语，改用模板原文发送")
        await self._send_via_qqoffice(office_event, text)

    def _cancel_fallback(self, injection_id: str) -> None:
        task = self._pending_fallbacks.pop(injection_id, None)
        if task is not None:
            task.cancel()

    # ------------------------------------------------------------------
    # 通用工具
    # ------------------------------------------------------------------

    def _render_welcome(self, *, user_id: str, group_id: str) -> str:
        return render_template(
            self.conf.welcome_template,
            welcome_variables(user_id=user_id, group_id=group_id),
            max_chars=self.conf.welcome_max_chars,
        )

    def _accept(
        self, kind: str, platform_id: str, group_id: str, user_id: str
    ) -> bool:
        """去重 + 同群冷却，避免重复通知与批量拉人刷屏。"""
        now = time.monotonic()
        key = (kind, platform_id, group_id, user_id)
        if now - self._recent.get(key, 0.0) < DEDUP_WINDOW_SECONDS:
            return False

        cooldown = self.conf.welcome_cooldown_seconds
        group_key = (kind, platform_id, group_id)
        if cooldown > 0 and now - self._group_recent.get(group_key, 0.0) < cooldown:
            logger.info(f"[qqex] 群 {group_id} 处于欢迎冷却中，跳过")
            return False

        self._recent[key] = now
        self._group_recent[group_key] = now
        self._prune_recent(now)
        return True

    def _prune_recent(self, now: float) -> None:
        if len(self._recent) < RECENT_PRUNE_THRESHOLD:
            return
        ttl = max(DEDUP_WINDOW_SECONDS, self.conf.welcome_cooldown_seconds) * 2
        for mapping in (self._recent, self._group_recent):
            for key, stamp in list(mapping.items()):
                if now - stamp > ttl:
                    mapping.pop(key, None)

    @staticmethod
    def _platform_self_id(platform: Any) -> str:
        for attribute in ("appid", "self_id"):
            value = getattr(platform, attribute, None)
            if value:
                return str(value)
        return ""
