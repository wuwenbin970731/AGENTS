---
name: session-status
description: Maintain status icons for the current single-pane Orca Terminal using Codex, TraeX, Gemini CLI or Antigravity CLI hooks. Use for status transitions, explicit task outcomes, configuration previews and diagnostics.
---

# 会话状态

检查当前会话时，运行本 Skill 目录下的 `python3 scripts/status.py show`。仅处理当前执行环境的 Orca 单面板 Terminal，不操作 Chat、其他终端、审批、Task 或客户端会话存储。不要从标题推断任务进度。

- 有有效 Hook 状态时，优先用 `python3 scripts/status.py <状态名>` 明确当前语义状态。仅在满足验收条件时设 `done`。不要同时用另一条命令重写标签。客户端持久化会话名仍按已核验的专用协议维护。
- 进入等待、阻塞或交付前，根据真实任务选择 🔴 `decision`、🟠 `review`、🚧 `blocked`、⏳ `waiting`、⏸️ `paused`、✅ `done`。继续执行选 🤖 `working`。显式决定持续到下次用户输入，真实中断会优先显示暂停。
- 正常用户输入设为执行中，权限请求设为待决策。工具后检查间隔 15 秒，首次和解除权限等待时立即检查。Stop 优先识别异常终止，再按显式状态、后台等待、末段「📌 剩余任务」状态列表、首行状态判断。独立首行如「✅ **S5.4.2 实现验收通过。**」或「✅ 任务已完成」可自动标记完成。测试通过和正文中的示例仍回落到待验收。Antigravity 的可用事件不同，见 Core README。
- 只替换开头的一个约定状态符号及其分隔空格。人工或编排修改标签正文后，下次状态更新沿用新正文，无需重新绑定。布局仍为默认 Terminal 或编号形式（如 Terminal 5）时，优先沿用已有状态前缀的正文。同一会话已确认标题后，可接受连续两次读到的普通新名称。首次只有无前缀运行名或无法判定来源时跳过，可在 Orca 标签名开头加一次约定状态和空格。动画期间不写入默认名，仅在两次采样首帧字符变化、其余文字稳定且正文与上次摘要一致时恢复该正文。默认布局下遇到 `[ ! ] Action Required | ` 提示时，只有去掉提示和项目标记后的正文匹配本会话摘要，且两次读取一致，才恢复状态前缀。
- `verified` 表示布局和终端标题均匹配。`layout_only` 仅布局匹配。`rename_ack` 表示本事件的改名回执匹配。`running_only` 表示仅运行标题匹配，不能据此宣称布局已更新。Hook 在预算内追加一次只读核验。运行标题已匹配、正文与当前会话上次摘要一致，且标签为默认名（Terminal 或带编号）或同正文旧状态时，复核绑定和标题后允许修正一次。相同回执已确认的写入不重复，人工标题或身份不明时跳过。show 仅读取最后一条状态快照，含事件、时间、原因、回读结果和异常类型。`ambiguous_title`、`changed_before_write`、`changed_after_write`、`binding_changed`、`unavailable` 或读回不符时保留现状并说明原因，不切换工具重复写。`inactive`、无状态或 `ignored` 时核实 Hook 是否适用。没有安装时沿用原有命名协议。
- 用 `python3 scripts/status.py inspect` 只读对照已绑定终端的布局标签、面板、运行标题和 Agent 标题。各字段单独判断，不能据此断言桌面实际显示。
- 编排 worker 由协调者统一维护时，启动前在该 worker 环境设置 `AGENTS_STATUS_DISABLE=1`。不把自己的句柄绑定到远端任务。无法隔离写入者时优先保留人工标题。
- 仅限已核验的新建 Codex Worker。首次委派明确给出默认标签和已批准正文、Hook 独占且 show 返回活动的 ambiguous_title 时，由 Worker 通过同一 Hook 的 `python3 scripts/status.py init-worker --expected-title "<确切默认标签>" --title "<无状态前缀的正文>"` 初始化一次。命令复用状态锁并核对会话与单面板，保留人工标题。仅 verified 或 layout_only 能证明布局匹配。状态写入受限时遵循客户端权限流程，结果不明不得重复写或切换写入方。
- 安装使用可信 Core 源仓的 `scripts/install_status_hooks.py`，按 README 分客户端预览、核准、安装和卸载。不要直接从下游项目向用户目录注册脚本。不要自动写入 Hook 信任记录。
