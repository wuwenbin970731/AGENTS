---
name: session-status
description: Maintain status icons for the current single-pane Orca Terminal using Codex, TraeX, Gemini CLI or Antigravity CLI hooks. Use for status transitions, explicit task outcomes, configuration previews and diagnostics.
---

# 会话状态

检查当前会话时，运行本 Skill 目录下的 `python3 scripts/status.py show`。仅处理当前执行环境的 Orca 单面板 Terminal，不操作 Chat、其他终端、审批、Task 或客户端会话存储。不要从标题推断任务进度。

- 有有效 Hook 状态时，优先用 `python3 scripts/status.py <状态名>` 明确当前语义状态。仅在满足验收条件时设 `done`。不要同时用另一条命令重写标签。客户端持久化会话名仍按已核验的专用协议维护。
- 进入等待、阻塞或交付前，根据真实任务选择 🔴 `decision`、🟠 `review`、🚧 `blocked`、⏳ `waiting`、⏸️ `paused`、✅ `done`。继续执行选 🤖 `working`。显式决定持续到下次用户输入，真实中断会优先显示暂停。
- 正常用户输入设为执行中，权限请求设为待决策。工具后检查间隔 15 秒，首次和解除权限等待时立即检查。Stop 只采纳明确状态或「📌 剩余任务」末段带状态的列表，缺少证据时显示待验收。Antigravity 的可用事件不同，见 Core README。
- 只替换开头的一个约定状态符号及其分隔空格。人工或编排修改标签正文后，下次状态更新沿用新正文，无需重新绑定。布局仍为默认 Terminal 或编号形式（如 Terminal 5）时，优先沿用已有状态前缀的正文。同一会话已确认标题后，可接受连续两次读到的普通新名称。首次只有无前缀运行名或无法判定来源时跳过，可在 Orca 标签名开头加一次约定状态和空格。动画期间不写入默认名，仅在两次采样首帧字符变化、其余文字稳定且正文与上次摘要一致时恢复该正文。
- `verified` 表示标签匹配。`running_only` 表示仅运行标题匹配，不能据此宣称布局已更新。`ambiguous_title`、`changed_before_write`、`changed_after_write`、`binding_changed`、`unavailable` 或读回不符时保留现状并说明原因，不切换工具重复写。`inactive`、无状态或 `ignored` 时核实 Hook 是否适用。没有安装时沿用原有命名协议。
- 编排 worker 由协调者统一维护时，启动前在该 worker 环境设置 `AGENTS_STATUS_DISABLE=1`。不把自己的句柄绑定到远端任务。无法隔离写入者时优先保留人工标题。
- 安装使用可信 Core 源仓的 `scripts/install_status_hooks.py`，按 README 分客户端预览、核准、安装和卸载。不要直接从下游项目向用户目录注册脚本。不要自动写入 Hook 信任记录。
