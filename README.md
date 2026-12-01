# astrbot_plugin_qqex

为 AstrBot 补齐两类 QQ 场景能力：**新成员入群欢迎** 与 **群文件转链接**。

## 功能

### 1. 入群欢迎

新成员入群时，插件向 AstrBot 主链路注入一条群消息，由 LLM 生成欢迎语后发回群聊。

| 平台 | 事件来源 |
| --- | --- |
| OneBot 实现（aiocqhttp / NapCat / LLOneBot 等） | `group_increase` 通知 |
| QQ 官方机器人 | [`astrbot_plugin_qqoffice_expand`](https://github.com/piexian/astrbot_plugin_qqoffice_expand) 的 `GROUP_MEMBER_ADD` 事件 |

QQ 官方机器人适配器本身不产生入群事件，需要同时安装 `astrbot_plugin_qqoffice_expand`；
该插件加载完成后本插件会自动接入，无需重启。

QQ 官方路径的两个前置条件（来自 `qqoffice_expand` 的说明，本插件无法代替完成）：

1. 该插件的 `enable_group_member_events` 需为开启状态（其默认值即为 `true`）。
2. 成员进出事件所需的 intents 只能随 WebSocket identify 下发，**安装后需要在面板重载一次对应的
   QQ 官方适配器**，否则已建立的会话不会收到 `GROUP_MEMBER_ADD`。Webhook 适配器不受影响。

### 2. 群文件转链接

AstrBot 原生会把文件消息下载到本地并注入 `[File Attachment: name ..., path ...]`，
模型未必能读取本地路径。本插件改为注入 `文件名 + 下载链接` 文本，模型可以直接读取链接内容。

覆盖两种来源：

- 消息中的 `File` 消息段（带 http 链接时替换为链接文本）
- OneBot `group_upload` 通知（调用 `get_group_file_url` 换取下载链接）

> QQ 官方机器人接口不提供群文件能力，该功能仅在 OneBot 实现下有效。

## 安装

1. 将本目录放入 AstrBot 的 `data/plugins/` 下（目录名 `astrbot_plugin_qqex`）。
2. 重启 AstrBot，或在 WebUI 插件页重载。
3. 在插件配置中开启所需功能。

## 配置

| 配置项 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `enable_welcome` | bool | `false` | 启用入群欢迎 |
| `welcome_template` | text | 见下文 | 注入给模型的指令模板 |
| `welcome_group_whitelist` | list | `[]` | 生效群白名单，留空表示所有群 |
| `welcome_cooldown_seconds` | int | `0` | 同群欢迎冷却秒数，`0` 不限制 |
| `welcome_max_chars` | int | `1000` | 渲染后指令的最大长度，超出截断 |
| `welcome_fallback_timeout` | int | `0` | 仅 QQ 官方：超时未产出回复时发送模板原文，`0` 关闭 |
| `enable_group_file` | bool | `false` | 启用群文件转链接 |
| `group_file_template` | text | 见下文 | 群文件文本模板 |
| `group_file_max_size_mb` | int | `0` | 上传通知的大小上限（MB），`0` 不限制 |
| `group_file_keep_component` | bool | `false` | 保留原文件消息段，仅追加链接文本 |

### 模板变量

欢迎语模板：`{nickname}`、`{user_id}`、`{member_openid}`、`{group_id}`、`{group_openid}`、
`{bot_name}`、`{date}`、`{time}`、`{datetime}`。

群文件模板：`{name}`、`{url}`、`{size}`。

未知占位符渲染为空串；非法的格式说明符（例如 `{nickname:>}`）会退化为纯文本替换，不会报错。
QQ 官方接口不返回成员昵称，`{nickname}` 会退化为成员 openid。

## 实现要点

- **注入事件必须标记唤醒**：注入的群消息没有 `@` 或唤醒词，需要显式设置
  `is_wake` / `is_at_or_wake_command`，否则会被唤醒检查丢弃。
- **精确的事件过滤**：AstrBot 会把「有 handler 过滤器通过」的事件视为已唤醒。
  若用宽泛的过滤器，每条群通知都会触发一次空消息的 LLM 请求，因此插件使用自定义过滤器
  只放行入群/群文件上传通知，以及（开启功能时的）带链接文件消息。
- **QQ 官方结果接管**：官方适配器在会话没有缓存 `msg_id` 时会跳过 `send_by_session`，
  因此官方机器人路径在 `on_decorating_result` 中取走结果，改用扩展服务的 `send_rich` 投递，
  并停止事件，避免响应阶段重复尝试。
- **通知不再进入 LLM**：入群、群文件上传通知会被停止，避免空消息进入对话流程。

## 已知限制

- QQ 官方机器人的主动消息受官方配额限制，欢迎语可能因配额不足而发送失败（日志会给出告警）。
- 官方机器人路径只发送纯文本，图片、At 等消息段会被丢弃。
- `GROUP_MEMBER_ADD` 载荷没有昵称；若该事件未携带 `member_openid`，插件无法确定新成员身份，会跳过欢迎。
- 若同时安装其他入群欢迎插件，本插件停止事件后对方可能不再执行。
- `group_file_max_size_mb` 只对上传通知生效：消息中的 `File` 消息段不携带文件大小。
- 群文件链接由协议端提供，通常带有有效期，过期后需要重新上传。

## 开发与测试

测试使用 `unittest`，通过 `tests/fake_pkgs` 中的 `astrbot` 替身隔离运行，无需安装 AstrBot。
插件所依赖的主链路行为（唤醒检查、`send_by_session` 跳过逻辑、通知事件转发）
已对照 AstrBot 4.30 源码核实；更早版本未经验证。

```bash
python -m unittest discover -s tests -t . -v
```

目录结构：

```
main.py             插件入口：事件处理、注入、投递
core/config.py      配置读取与钳制
core/template.py    模板渲染与变量
core/files.py       群文件 → 链接文本
core/notices.py     OneBot 通知解析
core/injector.py    合成群消息并注入事件队列
core/bridge.py      qqoffice_expand 服务绑定
core/delivery.py    结果链 → 纯文本
```

## 许可证

本项目以 [GNU Affero General Public License v3.0](LICENSE) 发布。
