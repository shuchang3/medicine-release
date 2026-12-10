# AI 对话模块交互时序图

整理日期：2026-12-08。对应 [当前模块说明](AI对话模块-模块说明.md) 与已验收代码基线 `4224e5c8`。图表示当前实现，不表示新增或尚未实现的功能。

## 1. 文件与符号

每个场景提供 3 种格式：Mermaid `.mmd` 用于修改结构，SVG 用于缩放和排版，PNG 可直接插入课程报告或答辩展示。三种文件来自同一份 [diagrams.json](ai-chat-diagrams/diagrams.json)，步骤编号一致。

| 图号 | 场景 | 可编辑源码 | 矢量图 | 图片 |
| --- | --- | --- | --- | --- |
| 01 | 正常问答与历史快照 | [Mermaid](ai-chat-diagrams/01-normal-chat.mmd) | [SVG](ai-chat-diagrams/01-normal-chat.svg) | [PNG](ai-chat-diagrams/01-normal-chat.png) |
| 02 | 多对话等待与回复归属 | [Mermaid](ai-chat-diagrams/02-multiple-conversations.mmd) | [SVG](ai-chat-diagrams/02-multiple-conversations.svg) | [PNG](ai-chat-diagrams/02-multiple-conversations.png) |
| 03 | 重复请求与载荷冲突 | [Mermaid](ai-chat-diagrams/03-request-deduplication.mmd) | [SVG](ai-chat-diagrams/03-request-deduplication.svg) | [PNG](ai-chat-diagrams/03-request-deduplication.png) |
| 04 | 失败与手动重试 | [Mermaid](ai-chat-diagrams/04-failure-retry.mmd) | [SVG](ai-chat-diagrams/04-failure-retry.svg) | [PNG](ai-chat-diagrams/04-failure-retry.png) |
| 05 | 超时、取消和迟到结果 | [Mermaid](ai-chat-diagrams/05-timeout-cancellation.mmd) | [SVG](ai-chat-diagrams/05-timeout-cancellation.svg) | [PNG](ai-chat-diagrams/05-timeout-cancellation.png) |
| 06 | 等待中删除对话 | [Mermaid](ai-chat-diagrams/06-delete-conversation.mmd) | [SVG](ai-chat-diagrams/06-delete-conversation.svg) | [PNG](ai-chat-diagrams/06-delete-conversation.png) |
| 07 | 断线、刷新和上下文恢复 | [Mermaid](ai-chat-diagrams/07-disconnect-recovery.mmd) | [SVG](ai-chat-diagrams/07-disconnect-recovery.svg) | [PNG](ai-chat-diagrams/07-disconnect-recovery.png) |

实线表示请求或操作，虚线表示返回或通知。`alt/else` 表示不同条件分支；时间从上向下。为便于课程展示，“聊天前端”合并页面与 `ChatClient`，“聊天后端”合并 Socket.IO 入口、`ChatService` 与模型适配器；这些并不代表它们实际写在同一个类中。

“浏览器历史”包括控制器中已经装载的会话历史与 `localStorage` 持久化：正常发送从内存构造快照，刷新时从存储装载，不表示每次发送都重新调用 `localStorage.getItem()`。

## 2. 正常问答

关键点：先登记请求和额度再调用模型；`accepted` 不结束等待；模型返回后检查原任务仍有效，按原对话和请求标识落入一次。

![正常问答时序图](ai-chat-diagrams/01-normal-chat.png)

## 3. 多对话与去重

图 02 的示例是 B 先返回、A 后返回，强调当前页面的切换不改变结果归属。每个请求只携带自己的已完成历史，不共享连接内的模型对话文本。

图 03 省略原尝试完整成功过程，展示重发到达时的分支：同载荷只重发受理或缓存终态；变更载荷却复用标识会报冲突，不覆盖原任务。后端去重限定在当前实际连接，不承诺跨连接恰好一次。

## 4. 失败与重试

图 04 中的 R1、R2 是不同模型尝试，复用同一个前端问题行。服务端已给出失败终态时可按 `retryable` 决定是否允许手动重试；本地超时/取消但尚未确认时，需要先按图 05 取得旧任务终态。

## 5. 超时与取消

后端生产截止为 60 秒，前端为 75 秒。75 秒分支用于服务端终态没有送达的情况，并非服务端必须等到前端截止才处理。

取消可能返回取消确认，也可能重放原有成功/失败终态。前端已经决定超时或取消时，只用这些结果解除旧任务占用，不把旧回答追加到页面。15 秒未确认时提示重连后手动重试。

![超时取消时序图](ai-chat-diagrams/05-timeout-cancellation.png)

## 6. 删除与恢复

图 06 中 D1 是删除操作标识，不复用模型请求 R1。前端先删除，服务端再确认；后台迟到结果与更早已经在网络上的结果均不能恢复本地对话。

图 07 表示恢复显示与连接后，模型调用仍由用户手动触发。`history` 只含成功完整问答；重试的当前问题单独出现在 `content` 一次。连接结束会清理旧连接的缓存，不将其当成永久数据库。

## 7. 图源维护

修改 `diagrams.json` 后，在仓库根目录执行：

```powershell
node "docs/ai对话功能补充说明，时序图和验收材料/ai-chat-diagrams/build-diagrams.cjs"
```

该命令生成 Mermaid 和 SVG。需要重新导出 PNG 时，可通过 `--sharp-root` 指向本机已有的 sharp 包目录；本次使用应用已捆绑的运行库完成导出，没有安装依赖或修改环境。PNG 与 SVG 已随交付提供，查看和插入报告不要求运行渲染器。

渲染器检查参与者引用和分支配对；本步检查 SVG/PNG 输出及与代码的一致性，不将其称为运行了完整 Mermaid 引擎解析。
