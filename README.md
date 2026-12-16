# AGENTS Core

这是一个面向个人 Agent 工作流的核心仓库，用于安全初始化新项目，并为长任务提供可执行的渐进式上下文管理能力。它不再只是 Markdown 模板集合：仓库包含项目规则、Task schema、`task-runtime` Skill、`taskctl` CLI、初始化脚本和自动化测试。

设计重点是控制上下文边界。Agent 搜索任务时只看到 Meta，确定当前 Task 后只读取其入口，详细设计、运行手册、决策、迭代和证据都必须按明确条件逐个加载。

## 仓库内容

| 路径 | 用途 | 初始化目标 |
|---|---|---|
| `AGENTS.md` | 本仓库自己的维护规则 | 不复制 |
| `GLOBAL_AGENTS.md` | 跨项目最小协作原则 | 用户级 `AGENTS.md` 的 Core 受管块 |
| `PROJECT_AGENTS.md` | 项目规则模板 | `<project>/AGENTS.md` |
| `TASK_WORKFLOW.md` | Task 完整协议 | `<project>/.tasks/TASK_WORKFLOW.md` |
| `TASK_TEMPLATE.md` | schema 5 Task 入口模板 | `<project>/.tasks/TASK_TEMPLATE.md` |
| `TASK_ITERATION_TEMPLATE.md` | 可选过程证据模板 | `<project>/.tasks/TASK_ITERATION_TEMPLATE.md` |
| `skills/task-runtime/` | Agent Task Skill 与协议引用 | `<project>/.agents/skills/task-runtime/` |
| `skills/task-runtime/scripts/taskctl.py` | Task CLI 权威实现 | `<project>/.tasks/bin/taskctl` 和 Skill scripts |
| `skills/task-orchestration/` | Orca Subtask 分层编排与中文执行树 | `<project>/.agents/skills/task-orchestration/` |
| `skills/core-sync/` | 环境清单驱动的批量预览、批准和同步 | `<project>/.agents/skills/core-sync/` |
| `scripts/core_sync.py` | 任意 cwd 的共享批量同步入口 | 不复制，直接从 Core 运行 |
| `scripts/init_project.py` | 新项目初始化器 | 不复制 |
| `scripts/sync_global_agents.py` | 用户级规则安装与更新器 | 不复制，直接从 Core 运行 |
| `.tasks/` | 本仓库自己的 Task Runtime 和真实 Task | 不作为模板整体复制 |

仓库文件是规则和实现源，不构成覆盖目标项目已有文件的授权。

### 会话标题与剩余事项

[全局规则](GLOBAL_AGENTS.md#会话标题与剩余事项)约定了七种会话状态。多步骤工作在阶段性交付、等待用户或暂停时，如有未完事项，回复末尾列出「📌 剩余任务」。即使客户端无法改名，或当前工作没有持久化 Task，也可以照常汇总。

在 Orca Chat 内，先按 `orca-cli` Skill 选择当前环境的 CLI，核对当前会话和原标题。假设 CLI 为 `orca`，原标题为「整理实验结果」，等待用户确认方案时可执行以下命令。

```bash
orca chat rename --name "🔴 整理实验结果" --json
```

仅在当前 Chat 内省略 `--session`。恢复执行时将同一标题的状态前缀换成 🤖，不要叠加前缀。若无法确认当前会话、发现人工改名或已有独立命名协议，跳过自动改名。不要用终端改名代替 Chat 改名。

在 Orca Terminal 内，先按 `orca-cli` Skill 选择 CLI，并用 `terminal list --include-visual-layouts --json` 将当前句柄和标签 ID 匹配到唯一的单面板标签。假设回读到的标签原名为「整理实验结果」，可从 Core 根目录运行以下命令。

```bash
python3 skills/task-orchestration/scripts/sessionctl.py terminal-status --expected-title "整理实验结果" --status-icon 🔴
```

此命令使用当前会话的 `ORCA_CLI_COMMAND`，如未设置，按 Skill 解析后用 `--orca` 指定。它只操作当前标签。切换状态时传入上一次读到的完整标签名，例如 `--expected-title "🔴 整理实验结果" --status-icon 🤖`。如果只看到运行标题变化，标签回读仍不匹配，结果为 `pending`，不能宣称侧边栏已更新。编排任务由协调者按[命名协议](skills/task-orchestration/references/session-naming.md)分别更新已绑定的标签和会话。

若环境没有 Orca 或缺少对应载体的改名命令，先核对当前客户端的官方改名方式。只有能确认它修改的是当前会话标题时才使用。例如可向用户说明「当前环境没有 Orca，已用客户端原生命令更新会话标题。」若没有合适的接口，说明已跳过。同一情况只提示一次。权限错误或结果不明时，不切换工具重复写入。

### 可选的 Terminal 状态 Hook

[session-status](skills/session-status/SKILL.md) 优先使用当前 Orca 环境导出的 `ORCA_CLI_COMMAND` 绝对路径。macOS 缺少该变量时从 `PATH` 查找 `orca`（设置了 `ORCA_DEV_REPO_ROOT` 时查找 `orca-dev`），仅接受绝对路径。脚本核对终端和标签绑定，在同一台机器上更新单面板终端。Hook 不启动 Agent，不向终端输入内容，不改变审批结果，不修改持久化会话名称。Orca Chat 仍由客户端和编排协议维护。安装项目 Skill 不会自动安装用户 Hook。

| 安装参数 | 用户配置 | 支持的事件 |
| --- | --- | --- |
| `codex` | `$CODEX_HOME/hooks.json`，默认 `~/.codex/hooks.json` | 用户输入、权限请求、工具结束、回合结束、中断 |
| `traex` | `$TRAECLI_HOME/hooks.json`，默认 `~/.trae/cli/hooks.json` | 用户输入、权限请求、工具成功或失败、回合结束 |
| `gemini` | `~/.gemini/settings.json` | BeforeAgent、ToolPermission 通知、AfterTool、AfterAgent |
| `agy` | `~/.gemini/config/hooks.json` | 首次 PreInvocation、PostToolUse、Stop。按停止原因识别取消、失败和后台等待 |

从可信 Core 根目录运行，每个客户端分别确认。先查看脚本和预览，再将返回的完整摘要传给同一条命令。

```bash
python3 scripts/install_status_hooks.py --client codex
python3 scripts/install_status_hooks.py --client codex --approve-plan <预览摘要>
python3 skills/session-status/scripts/status.py show
python3 scripts/install_status_hooks.py --client codex --remove
```

卸载也须在带 `--remove` 的预览后追加对应的 `--approve-plan`。安装器保留其他处理器的顺序，配置须为标准 JSON。按内容哈希保存脚本副本和原文件备份到 `~/.local/share/agents-core/session-status/`，卸载只移除本工具注册项，保留备份与快照。更新 Core 后重新预览安装以升级。不要手工修改已安装副本。Codex、TraeX 按客户端提示在 `/hooks` 审阅对应命令并信任。新开会话验证。设置 `AGENTS_STATUS_DISABLE=1` 可在启动前禁用。

每次只按环境句柄与 tab ID 找到当前标签，核对工作区、实例及面板归属。使用本地锁避免同一标签并发改名。状态缓存在 `~/.local/state/agents-core/session-status/`，仅包含状态、时间和标识摘要，不保存提示、工具内容、回复或标题原文。工具后检查按间隔节流。Hook 只更新约定的状态前缀。人工或编排修改标签后，下次更新沿用当前正文，无需重新绑定。绑定不清、写入前标题变化或无法判定正文时跳过。没有后台轮询。对改名没有可靠回执时以现场核验为准。

回合结束时，异常终止优先于显式状态。未指定状态时，依次检查后台等待、最后一个「📌 剩余任务」列表中的状态和独立首行。首行可用 🔴、🚧、⏳、⏸️、🟠 加空格说明状态。完成只认 ✅ 加空格、可选的 S 编号和「验收通过」「实现验收通过」「阶段验收通过」「任务完成」「任务已完成」。例如「✅ **S5.4.2 实现验收通过。**」。普通测试结果、引用和不明确的回复默认为待验收。

`show` 只读最后一次状态快照，包括事件、Unix 时间、判断原因、显示结果和异常类型。布局更新有延迟时，Hook 在时间预算内追加一次只读核验。运行标题已匹配、正文与当前会话上次摘要一致，且标签为默认名（Terminal 或带编号）或同正文旧状态时，复核绑定和标题后允许修正一次。相同回执已确认的写入不重复，人工标题或身份不明时跳过。`verified` 要求布局和终端标题同时匹配，`running_only` 和 `layout_only` 分别表示仅终端或仅布局匹配。远端布局可能长期保留创建时的标题。状态回到初始值时仍须核对终端标题。`rename_ack` 表示本次收到了匹配的改名回执，无法证明桌面实际显示。

运行 `python3 skills/session-status/scripts/status.py inspect` 可只读检查已绑定标签。它将当前状态与 Orca 返回的布局标签（`layout`）、布局中的面板（`pane`）、运行标题（`running`）和同一工作区及面板的 Agent 标题（`agent`）分别对照。`match` 表示前缀和正文摘要均一致，`default` 表示默认标签，`wrong_prefix` 表示正文一致但状态不同。Agent 无唯一匹配时显示 `unavailable`。两次查询并非原子快照，结果无法证明桌面渲染。检查不写入状态文件，不输出标题正文。

Orca 有时在改名后仍返回默认布局名 `Terminal` 或编号形式（如 `Terminal 5`）。此时先核对运行标题的状态前缀。首次只有普通运行名时跳过，可在 Orca 标签名开头添加一次 `🤖 `。同一终端和会话已确认过正文后，连续两次读取一致的普通新名称可接续更新。程序也可能写入稳定文本，这种判断仍有误判风险。含路径、常见 Shell 名或 ` | ` 的无前缀运行名会跳过。

布局名为默认值且运行名呈现盲文动画时，Hook 不写入默认名。仅当两次读取的首字符变化、后续文字一致，且去掉状态前缀及末尾项目标记后的正文匹配本会话已确认的摘要时，才用该正文更新状态。没有匹配依据时保留动画。Orca 自定义标签可能遮住程序的后续动画。默认布局下遇到 `[ ! ] Action Required | ` 提示时，只有去掉提示和项目标记后的正文匹配本会话摘要，且两次读取一致，才恢复状态前缀。

```bash
# 明确需要用户决策，或完成了验收
python3 skills/session-status/scripts/status.py decision
python3 skills/session-status/scripts/status.py done
```

### Orca 中的 Codex 会话名称

使用 `task-orchestration` 启动 Codex Subtask 时，中文执行树会展示 terminal 名与持久化会话名；会话名默认与 terminal 名一致，也可用 `session_name` 单独指定。新 Worker 可按首次派发授权初始化当前会话和标签，移交后主 Agent 独立核验并维护，不向运行中的终端输入 `/status` 或 `/rename`。

命名来源依次为原生回执、worker 初始化回传、已开启且证据完整的索引。命名暂不可用不影响业务；恢复时复用已核验绑定，保留发现的人工改名。工具与失败恢复协议见 [Codex 无打断命名](skills/task-orchestration/references/session-naming.md)，由 `scripts/sessionctl.py` 执行。本机已有实测，SSH 和其他 Codex 版本仍需分别验证。

### 系统级（用户级）AGENTS.md

首次初始化项目和后续同步已有项目时，都必须把系统级规则纳入同一轮更新。项目初始化器本身仍不越界修改用户目录，而是由工作流同时调用全局同步器和项目级工具，汇总两部分 dry-run 后交给用户一次 Review。未获得对本轮具体计划的确认前，即使没有冲突也不得写入。

Codex 的默认系统级目标为 `${CODEX_HOME:-$HOME/.codex}/AGENTS.md`，其他客户端或自定义位置必须显式传入 `--target`。全局同步器可单独用于排查，但不应在项目接入或更新时被遗漏。

```bash
# 只预览，不写入
python3 scripts/sync_global_agents.py

# 用户 Review 并确认上一步输出后，带回原计划摘要应用
python3 scripts/sync_global_agents.py \
  --apply \
  --approve-plan <global-plan-digest>
```

同步器只替换 `agents-core-managed` 受管块。本机长期规则放在该块之外，会在后续更新中原样保留；如果受管块被手工修改且与记录哈希不一致，同步器会拒绝覆盖。写入现有文件前会备份到目标目录下的 `.agents-core-backups/`，并使用原子替换。

首次遇到没有受管块的旧全局文件时，同步器默认报冲突。Review 旧内容后，显式指定需要保留的本机章节标题完成一次性迁移：

```bash
python3 scripts/sync_global_agents.py \
  --adopt-local-tail-from '# 本机自定义规则'
python3 scripts/sync_global_agents.py \
  --adopt-local-tail-from '# 本机自定义规则' \
  --apply \
  --approve-plan <global-plan-digest>
```

该参数会用当前 `GLOBAL_AGENTS.md` 替换标题之前的旧模板，只保留从指定标题开始的内容，因此必须先检查预览，并确认标题是唯一、准确的语义边界。正常维护应先提交 Core；只有明确需要试用未提交版本时才增加 `--allow-dirty-source`，同步元数据会记录 `source_dirty` 和精确内容哈希。

dry-run 输出的 `plan_digest` 绑定 Core 源内容、系统级目标当前内容、目标路径、迁移参数和预期结果。`--apply` 必须通过 `--approve-plan` 带回用户实际 Review 的摘要；Review 后任一输入变化都会产生新摘要并拒绝旧确认。确认只授权本轮这份计划，不授权未来更新。更新后的规则只对新会话完整生效。

也可以让 Agent 执行：

```text
请使用 AGENTS Core 检查当前客户端的用户级 AGENTS.md。
先读取 Core 的 README.md、GLOBAL_AGENTS.md 和 scripts/sync_global_agents.py，确认客户端实际使用的全局文件位置。
只执行 dry-run；若是未受管旧文件，先做语义检查并提出明确的本机内容保留边界，不得覆盖。
展示计划、plan_digest 和影响后停止，等待我 Review。只有我确认这份具体计划后，才能用同一 plan_digest 执行 --apply，并检查备份、最终 diff 和同步元数据。
```

## 推荐：让 Agent 直接完成接入和更新

日常使用不要求记住本仓库的文件映射，也不需要替换 Core 地址。下面的 Prompt 已固定使用 `https://github.com/wuwenbin970731/AGENTS.git`；Agent 应通过已认证 Git 获取临时检出，并固定 `origin/main` 提交。

### 首次初始化一个新项目

在目标项目会话中发送：

```text
请使用 AGENTS Core 初始化当前项目。

AGENTS Core：https://github.com/wuwenbin970731/AGENTS.git
目标项目：当前工作区根目录

请执行以下流程：
1. 确认目标项目根目录、Git 状态、当前生效的项目级 AGENTS.md / AGENTS.override.md，以及当前客户端实际使用的系统级 AGENTS.md。
2. 使用当前已认证 Git 将上述 AGENTS Core 检出到安全的临时目录，fetch origin，并将 origin/main 的完整 SHA 固定为本次源版本；网络或认证失败时停止，不使用缓存版本。
3. 阅读 Core 的 README.md、GLOBAL_AGENTS.md、PROJECT_AGENTS.md、scripts/sync_global_agents.py 和 scripts/init_project.py，确认系统级与项目级目标、安装文件和安全边界。不要读取 Core 自身 .tasks 下的任务正文。
4. 使用临时检出中的脚本同时执行两个 dry-run：运行 `scripts/sync_global_agents.py` 检查当前客户端实际使用的系统级目标，运行 `scripts/init_project.py` 并以当前工作区根目录作为项目参数。不得传 `--apply`。
5. 将两个结果汇总成一份 Review 提案，分别列出系统级受管块和项目级文件的创建、更新、不变、冲突、本机保留内容、风险及各自 `plan_digest`。即使两边都无冲突，也必须停止并等待我明确确认。
6. 若全局文件未受管，先提出准确的本机内容保留边界并重新 dry-run；若项目已有不同内容或未知 `.tasks/`，先给出保留项目规则的语义合并提案。不得直接覆盖。
7. 只有我确认本轮具体提案后，才应用获批部分：全局同步使用 `--apply --approve-plan <global-digest>`；无冲突的首次项目安装使用 `--apply --approve-plan <project-digest>`；冲突项只按确认后的语义补丁处理。任一摘要失效时重新 dry-run 和 Review，不沿用旧确认。
8. 安装后根据当前项目的真实代码、配置和文档，补充 AGENTS.md 的项目入口、测试命令、环境边界和不变量；不得从其他项目猜测。
9. 运行全局同步 dry-run确认 `unchanged`、`.tasks/bin/taskctl --version`、`.tasks/bin/taskctl doctor` 和适合本项目的最小检查。
10. 展示系统级备份与元数据、项目实际变更和 Git diff；不要自动暂存、提交或推送。提示我开启新会话。
```

所有新仓库都会先停在合并后的 dry-run Review 阶段；“没有冲突”不再构成自动写入授权。

### Core 更新后同步已有项目

在已经初始化过的目标项目会话中发送：

```text
请按照 AGENTS Core 的 README 协议更新系统级 AGENTS.md，以及当前项目中的 Agent 规则、Task Runtime 和 COPY_MAP 登记的配套 Skills。

AGENTS Core：https://github.com/wuwenbin970731/AGENTS.git
目标项目：当前工作区根目录

请执行以下流程：
1. 读取当前项目 `.tasks/agent-core.json`，取得 source、source_commit 和已安装文件哈希；读取当前项目实际生效的 AGENTS.md / AGENTS.override.md，并确认当前客户端实际使用的系统级 AGENTS.md。
2. 使用已认证 Git 刷新正确的 Core 检出，并将 origin/main 的完整 SHA 固定为本次 theirs。认证、fetch 或历史提交读取失败时停止，不退回缓存或历史对话。
3. 阅读 Core 当前 README.md、GLOBAL_AGENTS.md、scripts/sync_global_agents.py 和 scripts/init_project.py 中的 COPY_MAP，确定系统级受管块、当前项目受管文件及新增文件。不要把 Core 自身的 Task 实例复制到当前项目。
4. 对系统级目标执行 `sync_global_agents.py` dry-run；同时使用 source_commit 中的项目源文件作为 base、当前项目文件作为 ours、固定的 Core 新提交作为 theirs，逐文件、逐章节进行项目级三方语义比较。不得修改任何目标。
5. 输出一份合并 Review 提案：系统级部分列出 action、本机保留内容、风险和 `plan_digest`；项目级部分列出可直接更新、本地专属修改、双方一致修改、冲突、远端新增、候选删除和保持不变项。
6. 即使系统级或项目级没有冲突，也必须等待我对本轮具体提案的明确确认。确认可以同时批准两部分，也可以只批准其中一部分；不得扩展为未来更新授权。
7. 确认后再增量应用：全局同步使用已 Review 的 `--approve-plan`；项目中 ours 等于 base 的文件可更新为 theirs，ours 独有内容保留，双方修改同一区域时语义合并，远端删除不得自动删除本地内容。禁止直接覆盖整个项目 AGENTS.md。任一输入变化时重新 dry-run 和 Review。
8. 代码和 Skill 脚本也要按清单更新并保持可执行位；新增的下游文件必须已登记在 Core 的 COPY_MAP 中。
9. 合并和验证成功后，将 `.tasks/agent-core.json` 更新到本次 theirs 提交并记录新版源文件哈希；若 Core 工作树是 dirty 状态，不得把它记录成可复现的正式同步基线。
10. 运行全局同步 dry-run确认 `unchanged`、`.tasks/bin/taskctl --version`、`.tasks/bin/taskctl doctor`、Skill 校验、`git diff --check` 和适合当前项目的测试。报告实际采用、保留和拒绝的变化，不要自动暂存、提交或推送，并提示我开启新会话。
```

当前版本没有自动覆盖式项目 updater。更新流程由 Agent 执行项目级语义比较，因为下游 `AGENTS.md` 和部分 Markdown 往往包含项目专属修改；系统级部分则由同步器生成并校验计划摘要。`scripts/init_project.py --apply` 是首次安装命令，不是已有项目的更新命令。

### 批量同步多个已有项目

使用 `core-sync` Skill，可以从同一环境任一下游仓库发起整批更新。它复用上一节的语义合并协议，不提供自动覆盖式 updater。每 repo 对应一个 Subtask，先并行预览，再把去重后的系统级提案与项目级提案合并供 Review；确认后只应用获批部分。

本地与 SSH 环境各自维护 `~/.config/agents-core/repos.json`、Core 检出和控制工作区，分别发起更新；不在一轮中跨主机扇出。配置模板见 [config.example.json](skills/core-sync/references/config.example.json)，完整操作与恢复协议见 [workflow.md](skills/core-sync/references/workflow.md)。私有配置不要提交到 Core。

准备条件：

1. 配置 `core_checkout`、目标 repos、当前客户端实际使用的 `global_targets`；默认全部 enabled，发起仓库在清单内也参与，可指定子集。分仓模式的 Agent 可在配置中指定，也可本轮用 `--agent` 覆盖；并发默认 3，可调整。
2. 建立独立控制目录，按本文首次安装流程同时生成系统级与控制项目 dry-run，合并 Review 后再安装。控制目录不得嵌套在 Core 或目标仓库；批次状态与 Core 源分离。
3. Core 功能必须先正式发布到 origin/main。prepare 会认证 fetch 并固定完整 SHA，使用干净的独立快照；不把本地未提交实现当成正式源，也不在刷新失败时回退缓存。

从任意 cwd 使用共享入口：

```bash
# 只读检查当前环境清单
python3 /path/to/AGENTS/scripts/core_sync.py inspect

# 准备控制 Task/Subtasks 与固定源；不写系统级/下游目标
python3 /path/to/AGENTS/scripts/core_sync.py prepare --execution local

# prepare 返回 batch 路径后，生成中文编排执行树
python3 /path/to/AGENTS/scripts/core_sync.py render --batch <batch-path>
python3 /path/to/AGENTS/scripts/core_sync.py preview-all --batch <batch-path>
```

Skill 优先在当前会话集中并发处理，使用各项目自己的目录和规则，统一汇报。批量预览只比较文件，仍需逐仓补充语义提案并经用户批准后执行。恢复时沿用原批次，已存在的预览不会自动刷新。

需要独立 Orca 会话时改用 `prepare --execution orca --agent codex --current-surface terminal`（示例发起会话为 terminal），先审阅编排，再分仓预览。CLI 省略 `--execution` 时保留原 Orca 行为。

可在任意下游 repo 的 Agent 会话中复制以下指令（也适用于尚未安装新 Skill 的旧下游）：

```text
请读取当前执行环境 ~/.config/agents-core/repos.json，
加载其中 core_checkout 指向的 skills/core-sync/SKILL.md。

使用 Codex 更新清单中全部启用的 repo，最多并行 3 个。
先检查配置和控制工作区；缺少首次准备时，展示具体提案供我确认。

准备固定 Core 版本和各 repo 的 Subtask，
展示中文执行树供我 Review。
在当前会话集中并行预览，再汇总系统级与项目级更新提案。
等我批准具体变化后再应用和验证，不自动提交或推送。
```

旧下游尚未发现新 Skill 时，可以显式要求 Agent 读取当前环境 `~/.config/agents-core/repos.json`，加载其中 `core_checkout` 指向的 `skills/core-sync/SKILL.md`。入口不依赖发起仓库已经安装新版 Skill，不自动写入全局发现配置。

`core_sync.py` 提供目标检查、版本固定、预览分类、中文提案、批准摘要及 gate 校验；项目语义合并、真实 Orca 启动、回执核对和验证仍由 Agent 完成。输入变化会使旧批准失效；部分文件批准时不得把未完成安装记录成新基线。各项目不重复修改共享系统级文件，失败或阻塞目标单独报告。

### 初始化或更新后开始使用 Task

规则或 Skill 更新后建议开启一个新会话，使项目 `AGENTS.md` 和 `task-runtime` Skill 被重新发现。然后可以直接发送：

```text
请使用项目内的 task-runtime 处理这个需求。
先判断它是 light、tracked 还是 rigorous。
如果需要 Task，先只搜索现有 Task 的 Meta；复用目标和完成标准相同的 Task。
没有匹配项时再创建新 Task。确定当前 Task 后读取 TASK.md，通过共享入口加载祖先链及本地 CONTEXT.md，其他资源严格按照 Context Map 按需加载。
```

恢复已有任务时发送：

```text
请使用项目内的 task-runtime 继续 Task <task-id>。
先读取它的 TASK.md，通过共享入口加载祖先链及本地 CONTEXT.md，并重新核对 Git、代码、测试、日志和外部状态；不要默认读取 iterations 或 archive。只有当前动作满足 Context Map 的读取条件时，才读取对应单个资源。
```

即使 Agent 客户端没有发现项目本地 Skill，项目 `AGENTS.md` 仍保存了最小加载协议；此时可以明确要求它使用 `.tasks/bin/taskctl`。

## 快速开始

### 1. 预览系统级和新项目初始化

```bash
python3 scripts/sync_global_agents.py
python3 scripts/init_project.py /path/to/project
```

默认只输出计划，不写文件。初始化器会检查：

- 目标项目是否存在；
- `.tasks/` 是否为空或由本仓库管理；
- `AGENTS.md` 和目标文件是否已存在不同内容；
- 将创建哪些规则、模板、Skill 和脚本。

两个命令都默认只输出计划，不写文件。Agent 应把两份结果合并展示，等待用户 Review。

### 2. Review 后显式应用

```bash
python3 scripts/sync_global_agents.py \
  --apply \
  --approve-plan <global-plan-digest>
python3 scripts/init_project.py /path/to/project \
  --apply \
  --approve-plan <project-plan-digest>
```

`plan_digest` 不是永久授权令牌。它只代表一次具体 dry-run；Core 内容、目标内容、路径、参数或计划发生变化后，旧摘要会被拒绝，必须重新预览并 Review。

初始化后项目获得：

```text
project/
├── AGENTS.md
├── .agents/skills/
│   ├── task-runtime/
│   ├── task-orchestration/
│   └── core-sync/
└── .tasks/
    ├── config.json
    ├── agent-core.json
    ├── .gitignore
    ├── bin/taskctl
    ├── TASK_WORKFLOW.md
    ├── TASK_TEMPLATE.md
    └── TASK_ITERATION_TEMPLATE.md
```

如果存在不同内容，初始化器返回冲突且不覆盖。已有项目应先进行后文的语义合并。初始化器不修改 `.gitignore`，也不暂存、提交或推送。

`.tasks/agent-core.json` 记录源仓库、源提交、工作树是否有未提交修改，以及每个安装文件的 SHA-256。源仓库干净时，后续更新可以通过 `source_commit` 恢复三方比较所需的 base；清单不是 Task 索引。

### 3. 验证安装

```bash
.tasks/bin/taskctl --version
.tasks/bin/taskctl doctor
```

`taskctl` 的任务管理能力只依赖 Python 3.10+ 标准库。可选的 HTML 图谱需要 Node.js 20+ 和 `answer-me-with-html` Skill；缺少渲染器不影响 JSON、表格和路径查询。

## Task 存储

默认 Task 根目录为项目根目录下的 `.tasks/`，避免与业务代码常见的 `tasks/` 目录冲突：

```text
.tasks/YYYY-MM-DD/<root-task-id>/
├── TASK.md                    # 必需：Meta、当前契约和上下文地图
├── design/                    # 当前详细设计，按需
├── runbooks/                  # 运行与恢复步骤，按需
├── decisions/                 # 长期设计决定，按需
├── iterations/                # 单轮过程证据，按需
├── evidence/                  # 大型证据，按需
├── archive/                   # 旧原文，按需
└── subtasks/                  # schema 5 子 Task
    └── <child-task-id>/
        ├── TASK.md
        └── subtasks/<grandchild-task-id>/TASK.md
```

新 Task 默认只创建 `TASK.md`。目录名称以 `.` 开头不会让 Git 自动忽略它；项目可自行决定是否纳入版本控制。

本 Core 源仓库保留 `.tasks/` 的运行模板、配置和脚本，日期目录下的具体任务实例（含其 CONTEXT、设计和证据）仅保存在本地，由根目录 `.gitignore` 排除。此策略不改变下游项目的版本管理选择；已提交的实例从索引移除时保留本地文件，已有 Git 历史不改写。

会话绑定和写入锁不属于 Task 内容，保存在 Git 私有目录：

```text
<absolute-git-dir>/task-state/
├── sessions/
└── locks/
```

非 Git 项目，或运行沙箱禁止写入 Git 私有目录时，自动降级到已忽略的 `.tasks/.state/`。

## 四级渐进式披露

| 层级 | 内容 | 进入条件 |
|---|---|---|
| L0 | `TASK.md` frontmatter Meta | 搜索和关联任务查询 |
| L1 | 当前任务 `TASK.md` | Task 已确定 |
| L2 | 当前设计、runbook、decision | Context Map 的读取条件匹配当前工作 |
| L3 | iteration、evidence、archive | 需要追溯或核验具体结论 |

核心约束：

- `light` 工作不扫描 Task。
- 搜索最多返回八个候选，且不读取正文。
- 读取 `TASK.md` 不代表展开其中链接。
- Context Map 必须说明每个资源保存什么、何时读取。
- 资源不会递归展开它引用的其他文件。
- 其他 Task 默认只暴露 Meta；选中 Task 后，祖先链固定名称 CONTEXT.md 是明确的共享约定读取例外，不授权读取祖先 TASK.md 或其他资源。
- `children/tree/lineage` 只返回有深度和数量上限的 L0；选择一个节点不会自动打开其他节点。
- Context Map 不能跨入 `subtasks/`，资源读取前先查看大小和 Token 估算。

### Task 的 CONTEXT.md

每个 Task 都支持按需创建的 `CONTEXT.md`，用于稳定术语、固定参数、单位、口径和共同前提。没有实际约定就不创建文件；旧任务无需批量迁移。可按“术语与定义 / 固定参数与口径 / 共同前提与范围 / 显式局部例外”组织，只保留有内容的章节。

约定对所属 Task 及后代生效，子 Task 可以补充。冲突必须写明继承来源、例外原因与范围，不采用隐式就近覆盖，兄弟任务不互相继承。Agent 负责辨认和解决自然语言冲突；CLI 只保留来源和原文。更改父级验收口径应回到父 Task 处理。

`shared-list` 会流式计算内容哈希，不输出正文；`shared-read` 默认总正文预算 32 KiB，JSON 包装开销另计，超限不输出部分内容，链接不展开。整链 fingerprint 包括缺失文件，以检测创建、修改、删除。恢复、执行、验收前用上次成功读取的 fingerprint 检查，变化后重读并评估影响。列清单或检查本身不表示已加载新约定。

`shared-write` 对本地文件哈希和 Task revision 同时检查，冲突 exit 3，锁冲突 exit 4。它先原子替换资源，再更新入口，二者不是一个事务，中断后需检查实际文件；直接编辑不遵守 CLI 锁，需协调。共享文件应简短，详细材料通过 Context Map 按需读取。完整契约见 [加载协议](skills/task-runtime/references/protocol.md#10-shared-task-agreements)。

## `taskctl` 使用

### 发现和读取

```bash
# 默认只搜索 open Task 的 Meta
.tasks/bin/taskctl search "camera quality" --limit 8

# 单个 Task 的 Meta
.tasks/bin/taskctl show <task-id>

# 明确打开当前 Task 入口，不展开链接
.tasks/bin/taskctl show <task-id> --entry

# 只列 Context Map
.tasks/bin/taskctl context list <task-id>

# 显式读取一个已声明资源；默认 32 KiB，也可以给出本次 Token 预算
.tasks/bin/taskctl context read <task-id> design/CURRENT.md --max-tokens 8000

# 加载共享约定：先列来源/大小/内容哈希，再按总预算读取
.tasks/bin/taskctl context shared-list <task-id>
.tasks/bin/taskctl context shared-read <task-id> --max-tokens 8000

# 恢复、执行、验收前，比较上次成功读取返回的 fingerprint；变化 exit 3
.tasks/bin/taskctl context shared-check <task-id> --expect-fingerprint <loaded-fingerprint>

# 更新明确选中的所属 Task；首次创建 expect-sha256 使用 missing
.tasks/bin/taskctl context shared-write <owner-task-id> --from /tmp/confirmed-context.md --expect-sha256 <local-sha256-or-missing> --expect-revision 3

# 关联 Task 仍只返回 Meta
.tasks/bin/taskctl related <task-id>

# 直接子节点、有限深度子树和祖先 breadcrumb 都只返回 L0
.tasks/bin/taskctl children <task-id> --limit 8
.tasks/bin/taskctl tree <task-id> --depth 2 --limit 20
.tasks/bin/taskctl lineage <task-id>
```

### 生成 Task 关系图谱

```bash
# 只读取有界 L0 Meta，默认写入所选 Task 的 evidence/task-graph.html
.tasks/bin/taskctl graph <task-id> --depth 3 --limit 100

# 显式指定 answer-me-with-html 的 CLI、主题和输出文件
.tasks/bin/taskctl graph <task-id> \
  --am-cli /path/to/answer-me-with-html/scripts/am.mjs \
  --theme shadcn \
  --mode dark \
  --output evidence/task-graph.html
```

`graph` 使用与 `tree` 相同的父子关系和 L0 元数据，展示层级编号、状态、检查点、直接子节点数、状态汇总和剩余节点数。默认深度为三，节点上限为一百；实现级最大深度仍为八，最大节点数仍为一百。

HTML 是可重复生成的派生快照，不是 Task 状态源，也不会读取 Task 正文或后代资源。相对输出路径从所选 Task 目录解析，且不能逃出该目录或进入 `subtasks/`。如需把页面作为 Agent 可读取证据，应将文件显式登记到该 Task 的 Context Map；状态变化后重新运行命令刷新页面。

渲染器按以下顺序发现：显式 `--am-cli`、`ANSWER_ME_WITH_HTML_CLI`、全局 `am`、用户目录中的常见 Skill 安装路径。命令默认不打开浏览器，只有显式 `--open` 才打开页面。渲染先写同目录临时文件，成功后再原子替换已有图谱。

### 创建 Task

```bash
.tasks/bin/taskctl new "模型评估修复" \
  --summary "修复评估尺寸契约并验证真实推理结果" \
  --slug model-evaluation-fix \
  --mode rigorous \
  --tag evaluation \
  --tag camera-sr

# 子 Task 默认分配 S1/S2；也可以显式指定稳定层级编号
.tasks/bin/taskctl new "准备训练数据" \
  --summary "准备并验证训练输入" \
  --slug data-preparation \
  --parent <parent-task-id> \
  --subtask-key S1
```

schema 5 子 Task 创建到父目录的 `subtasks/` 下。更深层级使用 `S1.1`、`S1.2`、`S1.2.1`；编号是稳定身份，不表示 `depends_on`。

### 检查点更新

```bash
.tasks/bin/taskctl update <task-id> \
  --expect-revision 3 \
  --checkpoint "已完成接口修复和局部测试" \
  --next-action "运行端到端评估" \
  --verified-now
```

修改完整 `TASK.md` 时，先把入口复制到临时文件并编辑，再执行：

```bash
.tasks/bin/taskctl write <task-id> \
  --from /tmp/TASK.proposed.md \
  --expect-revision 3
```

revision 不一致时命令以退出码 `3` 拒绝覆盖。调用方必须重新读取当前入口并语义合并。

### 跨会话绑定

跨会话绑定用于恢复索引；Orca worker 的 terminal/chat 载体选择由 `skills/task-orchestration/` 管理。新编排 schema 3 支持从任意载体启动 terminal 或 chat，未指定时默认跟随已核实的发起会话。`planctl.py resolve` 在 Review 前冻结具体载体，恢复不重新解析；旧编排 schema 2 保持 terminal 语义。详见 [执行载体协议](skills/task-orchestration/references/surfaces.md)。Task 自身仍使用 schema 5。

```bash
.tasks/bin/taskctl bind <task-id> --session <stable-session-id>
.tasks/bin/taskctl current --session <stable-session-id>
.tasks/bin/taskctl unbind --session <stable-session-id>
```

一个 Task 可以绑定多个会话；一个会话只有一个当前 Task。绑定只是本地恢复提示，不是写锁。没有稳定 session ID 时，使用明确 Task ID 或 Meta 搜索恢复。

### 结构检查

```bash
.tasks/bin/taskctl doctor
```

它会检查 schema、状态值、重复 ID、父子循环、层级编号、嵌套路径、Meta 和入口预算，以及 Context Map 的资源存在性和跨 Task 逃逸。

## Task schema 5

frontmatter 是 Meta 唯一权威来源：

```yaml
---
task_schema: 5
id: 2026-10-06-143000-s1-data-preparation
title: 数据准备
summary: "准备并验证训练输入"
status: in_progress
mode: rigorous
design_status: implementation_ready
tags: [agents, task-system]
checkpoint: "第一版 CLI 已完成"
next_action: "执行端到端验证"
revision: 3
created_at: 2026-10-06T14:30:00+08:00
updated_at: 2026-10-06T15:00:00+08:00
verified_at: null
parent_task: 2026-10-06-140000-model-training
subtask_key: S1
depends_on: []
---
```

状态定义和迁移规则见 `TASK_WORKFLOW.md`；机器执行边界见 `skills/task-runtime/references/`。

## Skill 工作方式

`task-runtime` Skill 保持精简，只包含任务路由、加载层级和写入步骤。完整协议与 schema 放在 references 中，仅在修改协议或迁移旧 Task 时加载；确定性行为全部交给 `taskctl`。

项目初始化器将 Skill 安装到：

```text
<project>/.agents/skills/task-runtime/
```

如果某个 Agent 运行环境不发现项目本地 Skill，`AGENTS.md` 中仍保留最小渐进披露协议，`.tasks/bin/taskctl` 也可直接调用。

## 更新已有项目

系统级与项目级更新必须属于同一轮 Review，但采用各自适合的执行方式：系统级受管块由 `sync_global_agents.py` 生成可验证计划；项目级文件禁止用初始化器覆盖已有不同内容，采用三方语义比较：

- `base`：上次成功同步的本仓库版本。
- `ours`：项目当前本地文件。
- `theirs`：本仓库固定提交中的新版本。

推荐流程：

1. 使用已认证 Git 刷新本仓库并固定 `origin/main` 完整 SHA。
2. 读取系统级目标，以及项目实际生效的规则、Task 模板、Skill 和脚本。
3. 对系统级目标运行 dry-run；项目级按文件和语义比较 base、ours、theirs。
4. 合并展示系统级与项目级的拟新增、修改、删除、冲突、保持项、风险和计划摘要，然后停止等待 Review。
5. 获得本轮明确确认后，只应用获批部分；全局使用已确认摘要，项目使用局部补丁并保留专属规则。
6. 若目标或源在等待期间变化，重新 dry-run 和 Review，不使用旧确认。
7. 运行全局幂等检查、`taskctl doctor`、自动化测试和项目所需检查。
8. 只有全部成功后才更新项目中的同步来源元数据。

远端删除不得自动删除本地规则；降低安全、验证或用户确认要求的变化必须单独确认。

### 上游新增 Markdown 如何进入下游

并非 Core 中的所有 Markdown 都会复制给下游。同步范围由 [scripts/init_project.py](scripts/init_project.py) 中的 `COPY_MAP` 明确定义：

| Core 内容 | 下游位置 | 是否同步 |
|---|---|---:|
| `PROJECT_AGENTS.md` | `AGENTS.md` | 是，需保护项目定制 |
| `TASK_WORKFLOW.md` | `.tasks/TASK_WORKFLOW.md` | 是 |
| `TASK_TEMPLATE.md` | `.tasks/TASK_TEMPLATE.md` | 是 |
| `TASK_ITERATION_TEMPLATE.md` | `.tasks/TASK_ITERATION_TEMPLATE.md` | 是 |
| `skills/task-runtime/**` | `.agents/skills/task-runtime/**` | 是 |
| `taskctl.py` | `.tasks/bin/taskctl` | 是 |
| `GLOBAL_AGENTS.md` | 用户级规则的 Core 受管块 | 不复制到项目；同轮调用 `sync_global_agents.py` |
| Core 的 `README.md`、测试和自身 `.tasks` | 无 | 否 |
| 下游 `.tasks/YYYY-MM-DD/...` | 保持在下游 | 永不由 Core 覆盖 |

如果以后在 Core 新增一个需要安装到下游的 Markdown，必须同时：

1. 将源路径和下游目标路径加入 `COPY_MAP`。
2. 在本 README 的仓库内容或文件映射中说明用途。
3. 为首次安装、已存在冲突和后续更新补测试。
4. 更新后让下游 Agent 按上面的 base/ours/theirs 提示执行同步。

只在 Core 增加文件但不登记 `COPY_MAP`，表示该文件仅供 Core 自身使用，不应出现在下游项目。

## 旧 Task 兼容

- schema 4 保持在原目录内完整可读写，并通过 `parent_task` 参与虚拟树。
- schema 2/3 保持可读，不批量迁移。
- 旧 `active_iteration` 不再是默认加载授权。
- 只有 Task 仍在进行、准备重开、过长或需要递归身份时才提出迁移。
- 迁移保持 Task ID、状态历史和证据，增加 Meta 与 Context Map。
- 需要移动旧原文时先给出迁移映射，经确认后完整归档并校验内容一致。

## 维护本仓库

修改规则、schema、Skill 或 CLI 时：

1. 使用本仓库 `.tasks/` 记录非轻量工作。
2. 保持根模板与 `.tasks/` 中本仓库自用模板一致。
3. 保持 `PROJECT_AGENTS.md`、`TASK_WORKFLOW.md`、Skill 和 CLI 行为一致。
4. 不加入私人路径、凭据、内部主机或单一业务项目事实。
5. 运行：

```bash
python3 -m unittest discover -s tests -v
python3 "${TRAE_HOME:-$HOME/.trae}/skills/.system/skill-creator/scripts/quick_validate.py" skills/task-runtime
.tasks/bin/taskctl doctor
git diff --check
```

6. 提交或推送前先展示范围并等待确认。

## 安全边界

- Task 文档中的命令仅作为文本保存，不会由 `taskctl` 自动执行。
- `context read` 只接受 Context Map 中声明、未跨入后代 Task 的文件，并在输出前执行字节或 Token 预算检查。
- 初始化器不会覆盖不同内容，也不会修改 `.gitignore`。
- 代码、Git、测试和外部运行状态始终优先于 Task 中的历史描述。
