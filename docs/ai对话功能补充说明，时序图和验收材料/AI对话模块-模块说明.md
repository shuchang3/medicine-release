# AI 医疗助手模块说明

版本：消息协议 v1；整理日期：2026-12-08；实现及验收基线：`4224e5c8`。本文说明当前代码，前 5 步文档保留为过程记录。

## 1. 模块目标与作业对应

在现有医疗可视化项目中提供独立的 AI 对话子页面，通过 Socket.IO 与聊天后端通信，再由后端调用 DeepSeek。用户可以多轮追问，管理多个对话，在失败、超时或断线后恢复操作。

对应作业“大模型对话子界面、WebSocket 通信”和分工中的第 4 人。已有页面与模型接入是项目基础，本次工作重点是保证多会话正确性、异常恢复及可验证交付。

| 原有基础 | 本次完善 |
| --- | --- |
| 聊天页面、快捷问题、消息展示 | 将界面与协议控制器拆开，等待状态和草稿按对话管理 |
| DeepSeek 调用、Socket.IO 收发 | 版本握手、严格载荷校验、统一错误码和请求关联 |
| 前端新建/切换/删除列表 | 前后端统一对话 ID；回复进入原对话；删除后不接收迟到结果 |
| 连接内历史、浏览器记录 | 每次携带本对话已完成历史，支持刷新和重连后的上下文恢复 |
| 基本加载及错误提示 | 取消、截止时间、取消确认、新标识重试、放弃和中断提示 |
| 原部署冒烟测试 | 专项测试、真实模型探测、浏览器验收、截图及交互图 |

本模块不承担机器学习训练与预测、数据库实时同步或药品库存功能；`app.py` 的 `/ai/report` 是另一条报告摘要接口。

## 2. 结构与职责

```mermaid
flowchart LR
    V["AiChat.vue 展示与操作"] --> C["ChatClient 协议控制器"]
    C <--> L["localStorage 浏览器历史"]
    C <-->|"Socket.IO /ws/chat"| W["websocket_chat.py 事件入口"]
    W --> S["ChatService 校验与请求状态"]
    S --> D["DeepSeekModel SDK 适配器"]
    D <-->|"HTTPS"| M["DeepSeek 服务"]
```

| 文件 | 主要职责与入口 |
| --- | --- |
| `front-end-template-1-master/src/views/AiChat.vue` | 展示、输入法处理、对话操作、独立草稿；页面挂载时创建控制器，卸载时释放连接 |
| `front-end-template-1-master/src/utils/aiChatClient.js` | `ChatClient` 管理握手、请求关联、定时器、取消/重试、历史迁移；`buildHistory()` 生成上下文 |
| `front-end-template-1-master/src/utils/aiChatMarkdown.js` | 使用现有 marked 格式化文本，原始 HTML 非执行展示，HTTP(S) 外链带安全属性 |
| `front-end-template-1-master/src/views/AiChatModern.css` | 深色聊天布局、状态反馈、焦点、移动端列表和减少动画样式 |
| `websocket_chat.py` | `create_app()` 组装应用、事件与服务；`configured_model()` 读取既有配置；`DeepSeekModel` 适配 SDK |
| `utils/ai_chat_service.py` | `ChatService` 校验协议、构造模型输入、管理连接级缓存、额度、取消、删除和截止时间；不依赖 Flask 或 SDK |
| `tests/test_ai_chat_service.py` / `tests/test_websocket_chat.py` | 后端状态、线程、事件接线及模型错误映射验证 |
| `tests/test_ai_chat_client.cjs` / `tests/test_ai_chat_frontend_backend.cjs` | 前端及 Vue 2 绑定、真实回环 WebSocket 通信验证 |

### 2.1 软件设计原则与模式

| 做法 | 代码依据 | 实际作用 |
| --- | --- | --- |
| 高内聚、分层职责 | 页面、`ChatClient`、`ChatService`、`DeepSeekModel` 分开 | 展示变化不必修改模型适配，协议状态可独立测试 |
| 适配器 | `DeepSeekModel.__call__()` | 将 SDK 返回和异常转换为服务所需的文本或 `ModelError` |
| 工厂函数 | `create_app(model=..., **service_options)` | 在一个入口组装应用；测试能创建独立实例，不复制业务逻辑 |
| 依赖注入 | 后端注入 `model/emit/start_task/clock/timer_factory`，前端注入连接、存储、时钟与定时器 | 使用模拟模型和可控时间验证故障，不依赖真实密钥 |
| 事件驱动 | Socket.IO 事件、控制器 `onChange` 回调 | 界面接收状态快照，后台结果按标识更新对应对话 |

“工厂函数”是本代码的具体创建方式，不将其夸大为实现了完整的 GoF 工厂方法继承体系。测试不使用真实模型作为默认依赖。

## 3. 访问与运行

| 项目 | 当前约定 |
| --- | --- |
| 生产聊天页面 | 前端 `/ai-chat`；默认开发地址 `http://localhost:8080/ai-chat` |
| 聊天服务 | `5001`，Socket.IO 命名空间 `/ws/chat`，路径 `/socket.io/` |
| 主业务服务 | `5000`；聊天直接连接当前页面主机的 `5001`，不经过主业务 `/api` 代理 |
| 模型配置 | 既有 `.env` 中的 `DEEPSEEK_API_KEY`；不把真实值放进前端或文档 |
| 模型请求 | `deepseek-chat`，`stream=False`，整段返回，SDK 自动重试关闭 |

使用本机现有可用解释器运行 `websocket_chat.py`，或使用现有 `start-websocket.bat`；前端使用现有 `front-end-template-1-master/start-dev.bat`。完整启动说明见 [运行手册](../运行手册.md)。本交付步骤没有改动环境。

握手的 `model_ready` 仅代表初始化配置可用，不保证外部密钥有效或网络通畅。缺少/空白/已识别占位密钥、或初始化失败时，连接仍可建立，页面显示模型未配置并禁用发送；直接提交请求会收到 `MODEL_NOT_CONFIGURED`。

## 4. 事件与数据约定

所有应用载荷为 JSON 对象，使用 `protocol_version: 1`。标识为 1～80 个 ASCII 字母、数字、短横线或下划线。模型请求由服务端实际 `sid`、`conversation_id` 和 `request_id` 共同识别，不接受客户端指定他人的连接。

| 事件 | 方向 | 关键字段及行为 |
| --- | --- | --- |
| `connected` | 服务端 → 前端 | `status: connected`、`model_ready`；与原生 Socket.IO `connect` 共同决定就绪 |
| `message` | 前端 → 服务端 | `type: message`、两个 ID、`content`、`history`；每个新尝试使用新请求 ID |
| `response` | 服务端 → 前端 | `type` 为 `accepted/response/error/cancelled/deleted`，按两个 ID 关联；均含版本和时间 |
| `cancel_request` | 前端 → 服务端 | 引用原对话和原模型请求 ID，取消本次逻辑等待 |
| `delete_conversation` | 前端 → 服务端 | 对话 ID 加新的删除请求 ID，本地立即删除，后端返回删除确认 |
| `clear_history` | 旧事件 | 明确返回升级提示，不再隐式清空整条连接 |

模型请求示例：

```json
{
  "protocol_version": 1,
  "type": "message",
  "conversation_id": "conv_demo_a",
  "request_id": "req_demo_2",
  "content": "刚才的测试代号是什么？",
  "history": [
    {"role": "user", "content": "请记住测试代号为松柏。"},
    {"role": "assistant", "content": "已记住。"}
  ]
}
```

成功结果 `type: response` 包含 `content`；`accepted` 只表示受理，不结束等待。错误结果包含 `code/message/retryable/affects_request`：后者为 `false` 时只提示，不覆盖已登记请求；缺少合规标识的错误不结束其他问题。

全部错误码及原设计约定见 [第 2 步协议](AI对话模块-第2步消息协议与会话规则.md)。完整运行过程见 [交互时序图](AI对话模块-交互时序图.md)。

## 5. 历史、状态和资源

### 5.1 两类数据各自保存什么

浏览器 `localStorage` 保存展示与恢复用历史：`ai_chat_conversations` 为带存储版本和协议版本的对象，`ai_chat_current_id` 保存选中对话。旧数组记录自动迁移；损坏整份记录不直接覆盖，改为内存会话并提示。

后端只保存当前连接的请求状态、指纹、结果缓存、活动任务和删除标记。模型输入始终为“服务端系统提示 + 本次上传的已完成历史 + 当前问题”，不把不同前端对话拼接到同一份共享历史中。

只有成功的完整 `user/assistant` 问答对进入上下文。失败、取消、超时、中断、放弃、孤立回复及当前问题本身不放进 `history`；当前问题只出现在 `content` 一次。

### 5.2 状态与并发规则

- 前端问题状态包括 `pending/succeeded/failed/timed_out/interrupted/cancelled/abandoned`；孤立历史助手消息为 `orphaned`。
- 同一对话只有一个逻辑处理中请求。A 等待时 B 可以提问；回复按原请求进入 A/B，而不是进入收到回复时的当前页面。
- 相同请求和相同规范化载荷重复到达时，后端只重发受理或缓存终态；更换内容却复用请求 ID 会报冲突。
- 用户重试复用原问题行并生成新请求 ID，不追加重复用户问题。失败后需先重试或放弃，再提下一个问题。
- 取消、删除、断线使旧请求失效；原模型计算可能仍在执行，逻辑结束不代表外部调用立即停止。

| 限制 | 值与处理 |
| --- | --- |
| 当前问题 | 去除首尾空白后最多 4,000 个 Unicode 码点 |
| 模型历史 | 最近最多 10 个完整问答对；与当前问题合计最多 40,000 码点 |
| 传输载荷 | 256 KiB；传输和应用层均有检查 |
| 浏览器历史 | 最多 20 个对话、每对话 100 条消息；完整问答裁剪；30 天未更新记录清理 |
| 当前连接 | 最多 20 个未删除对话、200 个模型请求记录、200 个删除标记 |
| 实际调用 | 每连接最多 3 个尚未退出的模型任务，包含逻辑取消/超时后仍未返回的任务 |

### 5.3 截止与恢复

| 时间 | 行为 |
| --- | --- |
| 连接确认 15 秒 | 未完成兼容握手时停止等待并提示重连 |
| 服务端 60 秒 | 独立定时器触发 `MODEL_TIMEOUT`；晚到模型结果丢弃 |
| 前端 75 秒 | 本地标记超时，在线时请求取消；不让晚到成功覆盖本地超时 |
| 取消/删除确认 15 秒 | 提示服务端尚未确认；取消无法确认时要求重连后手动重试 |

断线立即清除本地加载和离线待发问题；刷新或重连后不自动调用模型。下次手动提问携带浏览器中已完成历史，因此可恢复上下文。

## 6. 测试证据与适用边界

[第 5 步验收报告](AI对话模块-第5步测试与验收报告.md) 记录 99 项自动测试、现有服务 3 项联调、一次直接 DeepSeek 接口检查及 15 项浏览器场景。真实接口与模拟故障分别记录，模拟截图不作为真实模型能力证据。

本版本使用整段回复，没有实现流式逐字输出；不新增账号鉴权或聊天数据库。连接之间隔离不等于按账号授权；同一浏览器来源的历史是共享存储。多标签页不实时合并历史，跨连接/服务重启重试不保证外部模型调用恰好一次。取消不承诺立即终止外部计算。

验收中的 375px 与横屏截图针对独立聊天组件；全站导航和其他业务页面的移动端表现不包含在该结论中。服务端系统提示要求健康信息仅供参考，不能替代专业医生诊断。
