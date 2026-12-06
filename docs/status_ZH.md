# 状态工具

> **1.0 版（M1 至 M6 已于 0.17.0 建成并在 Mac mini 完成真机验收），2026 年 12 月 5 日。基于作者决策建成（D-49 至 D-51、D-58、D-61、D-63、D-72）。**
> 用一个页面向作者展示什么在等待处理、各项目计划进行到哪一步、每个角色的会话此刻在做什么，并在 1.0 中拓展为面向原生 Claude Code 会话、GitHub 拉取请求、团队命令与 `--reach public` 远程访问的受鉴权控制面（参见 `docs/commands-and-modes.md`、`docs/protection_ZH.md`、`docs/deployment_ZH.md`、`docs/dependencies.md`、`docs/decision-log.md`）。
> 第 10 节定义四层测试架构与 `--reach public` 专项验证计划；第 11 节区分 0.2 已建部分与 1.0 实施里程碑。
> 英文版是 `docs/status.md`，本文与它逐节、逐表对应。

## 1. 目标、范围与不变式

### 1.1 页面回答什么、控制什么

| 问题或能力 | 版本 | 页面承载方式 |
|---|---|---|
| 什么需要我处理？ | 0.2 | 收件箱：跨全部项目汇总待合并或批准的拉取请求、看板作者清单条目，以及等待回答的会话 |
| 项目现在进行到哪里？ | 0.2 | 计划各阶段进度条，以及单个阶段的四栏任务看板 |
| 谁此刻正在做什么？ | 0.2 | 角色视图：每个角色的会话状态、所属任务、工作者与最新一条消息 |
| 刚刚发生了什么？ | 0.2 | 项目动态时间线，按时间倒序排列 |
| F1：原生会话全文与实时流 | 1.0 | 完整对话历史（用户消息、思考块、助手回复、可折叠的 `tool_use` 与 `tool_result` 块、Claude Desktop 自定义标题）及当前轮实时增量 |
| F2：GitHub 拉取请求与团队控制操作 | 1.0 | 查看 PR 改动文件、保留类别（`R1` 至 `R6`）、三项检查（`tests`、`team-check`、`review-gate`）与轻量差异；按 `headRefOid` 合并 PR；评论或关闭 PR；批准委托项（`G-<n>`）；切换 `manual` 与 `autopilot` 模式、开关手动常驻 `allow-reserved` 类别（`R2`、`R3`、`R5`、`R6`；`R1` 与 `R4` 锁定）并调整并行写工作者上限 |
| F3：统一的 Claude Code 授权与 `AskUserQuestion` 处理 | 1.0 | 无论当前轮次是从看板发起（`can_use_tool`）还是在电脑端发起（`hooks/status_bridge.py`），都在收件箱与会话面板统一处理待批工具权限及 `AskUserQuestion` 或 `mcp__ccd_turn__wrap_up` 提问 |
| F4：原生会话发消息、排队与中断 | 1.0 | 通过官方 Python `claude-agent-sdk`（`resume=session_id`）向任意原生角色会话发消息，忙碌时支持排队编辑与撤回，支持精确中断活跃 SDK 轮次，并可在链接工作树中新建原生角色会话 |

它把两类状态汇合到一起：一类是团队 git 记录与 GitHub 上的工作状态，另一类是运行在作者电脑上的 Claude Code 会话实时状态。

### 1.2 统一原生会话模型

借鉴 `LKCY23/claude-reach`（`unified-native-sessions.md`）已验证的 `Native Unified Mode` 思路，1.0 版本只暴露**单一类型的会话**——原生 Claude Code 会话——不再将会话割裂为“外部观察会话”与“看板托管会话”两类：

1. **磁盘单一真相源**：Claude Desktop、终端 `claude` CLI 与 `claude-agent-sdk` 读写同一套 `~/.claude/projects/<slug>/<session_id>.jsonl` 对话文件。Desktop 仅在 `~/Library/Application Support/Claude*/claude-code-sessions/local_*.json` 保存侧栏自定义标题等 UI 元数据。
2. **轮次级互斥取代永久分类**：任何处于空闲态的原生会话（无论在何处创建）都可由 `ClaudeSDKClient` 以 `resume=session_id` 原地续聊，保持同一 `session_id`、工作树 `cwd` 与 `.git/team-roles/<session_id>.json` 角色标记不变。续聊前同时检查记录器状态与 5 秒 `.jsonl` 修改保护（`is_busy_externally`）防止双进程写坏文件；若电脑端正处于输出中途，看板自动入队并在外部轮次结束后自动发出。
3. **统一审批覆盖**：看板发起的轮次经 SDK `can_use_tool` 处理权限与 `AskUserQuestion`；电脑端发起的轮次经 `hooks/status_bridge.py` 汇入同一个 `ApprovalBroker`。

否决的替代方案：

| 替代方案 | 否决原因 |
|---|---|
| 拆包并重签 Claude Desktop `app.asar` | Desktop 每次自动更新都会改变内部 chunk 哈希，无法稳定维护 |
| 对正在写入的 Desktop 会话盲目执行 `claude --resume <id> -p` | 存在并发写坏 `.jsonl` 或分叉出独立副本的风险 |
| AppleScript 或 macOS 辅助功能模拟键鼠注入 | 脆弱、抢占窗口焦点，锁屏或合盖即失效 |
| 单押 MCP Channels 推送 | Desktop App 支持不完善，且无法原生仲裁工具权限弹窗 |

### 1.3 工程不变式

| # | 不变式 | 保障机制 |
|---|---|---|
| I1 | **机器边界（MacBook 与 Mac mini 分离）** | MacBook 仅编辑源码/文档并运行离线 L1 至 L3 测试；`tests/conftest.py` 将 `HOME` 与 `TEAM_STATUS_HOME` 重定向至 `tmp_path` 并硬拦截对本机 `claude` 或 `~/.claude` 的调用。所有真实 `claude` CLI、`claude-agent-sdk` 与 `--reach public` 验收仅在 Mac mini 通过带主机名校验的 `scripts/verify_macmini_live.py --on-mac-mini` 执行 |
| I2 | **部署进业务项目的文件零第三方依赖** | `claude-agent-sdk>=0.1.46` 仅位于团队仓库的 `pyproject.toml` 供 `status.server` 使用；部署的 `hooks/*.py` 与 `tools/*.py` 保持 100% Python 3.12 标准库。已安装副本通过 `uv sync --locked` 准备 `.venv`，且 `status.server` 懒加载 `claude_agent_sdk`，缺少 SDK 时状态页、标准库读 `.jsonl` 与 GitHub PR 操作仍可优雅降级运行 |
| I3 | **网络写门禁与 CSRF 边界** | `local`（`127.0.0.1`）与 `public`（Tailscale `100.64.0.0/10` 或显式 `--public-origin`）允许写操作；明文 `lan` 默认只读，除非显式传入 `--allow-lan-writes`。每次 `POST` 与 `PATCH` 均强制校验 `Cookie`、`X-Team-CSRF` 与合法 `Origin` |
| I4 | **统一审计日志与 `team-status` 保护** | 看板执行的每次写操作追加写入 `<git-dir>/team-author/commands.jsonl`（标注 `"via": "dashboard"`）；`hooks/command_guard.py` 与 `hooks/write_guard.py` 对角色会话封锁 `team-status`（含 `token` 与 `bridge.secret`），与 `team-author` 和 `team-roles` 同级 |
| I5 | **多项目、按需开启与中英双语** | 一个常驻服务覆盖全部已接入项目，仅显示团队角色会话，未添加前保持关闭，在电脑和手机上均支持中英文切换 |

## 2. 系统架构与文件清单

```mermaid
flowchart LR
  subgraph Devices["访问端"]
    LocalBrowser["本机浏览器\n127.0.0.1 (--reach local)"]
    RemotePhone["手机 / 远程设备\nTailscale 100.64/10 或 HTTPS\n(--reach public)"]
  end

  subgraph Server["status/server/ (团队仓库常驻服务)"]
    Web["web.py\nReach门禁 + Cookie + CSRF + Origin"]
    Build["events.py 与 build.py\n看板、任务目录、PR 与实时状态"]
    Native["native_sessions.py\nlist_sessions + get_session_messages"]
    SDK["sdk_runtime.py\nClaudeSDKClient 池 + 5s保护 + 队列"]
    Broker["broker.py\n统一权限与提问队列"]
    Act["actions.py\nPR 合并/差异/评论 + 委托 + 模式"]
  end

  subgraph Env["作者电脑 / Mac mini (~/.claude 与目标项目)"]
    JSONL["~/.claude/projects/*.jsonl\n+ Desktop local_*.json (只读标题)"]
    Author["<git-dir>/team-author/\ncommands.jsonl 与 mode.json"]
    Rec["hooks/status_recorder.py"]
    Bridge["hooks/status_bridge.py\n电脑端发起轮次的审批兜底桥接"]
    ClaudeCLI["本机 claude CLI\nCLAUDE.md / Hooks / Skills / CC Switch"]
    GH["GitHub (gh CLI)"]
  end

  LocalBrowser & RemotePhone <-->|"GET / POST / PATCH"| Web
  Web --> Build & Native & SDK & Broker & Act
  Native -->|"只读"| JSONL
  SDK <-->|"resume=session_id\ncan_use_tool"| ClaudeCLI
  ClaudeCLI <-->|"读写同一 .jsonl"| JSONL
  SDK <--> Broker
  Bridge <-->|"127.0.0.1 /api/internal/wait"| Broker
  Rec --> Build
  Act --> Author & GH
```

| 部件 | 位置 | 版本 | 职责 |
|---|---|---|---|
| 状态记录器 | `hooks/status_recorder.py`，部署到每个项目 | 0.2 / 1.0 | 将会话事件追加到 `team-status/events.jsonl`，保留最新 `last/<session_id>.txt`，1.0 起额外在 `sessions/<session_id>.json` 记录 `transcript_path`；仅用 Python 标准库 |
| 审批兜底桥接 | `hooks/status_bridge.py`，部署到每个项目 | 1.0 | 将电脑端发起的 `PermissionRequest`、`AskUserQuestion` 与 `mcp__ccd_turn__wrap_up` 转发至 `127.0.0.1`，不可达或超时静默 `exit(0)` 回落原生弹窗；仅用 Python 标准库 |
| 共享作者库 | `tools/authorlib.py`，部署到每个项目 | 0.2 / 1.0 | 纯标准库实现 PR 查询/差异/合并/评论、委托批准、模式切换与工作者上限调整，统一写入 `commands.jsonl` |
| 状态构建器 | `status/server/events.py`、`status/server/build.py` | 0.2 / 1.0 | 聚合记录器事件、git 记录、角色标记、工作者记录与缓存的 GitHub PR，生成 `/status.json`（`RECORD_VERSION = 1`） |
| 原生会话与 SDK 运行器 | `status/server/native_sessions.py`、`status/server/sdk_runtime.py`、`status/server/broker.py`、`status/server/actions.py` | 1.0 | 读取原生 `.jsonl` 对话，运行带 5 秒写保护与消息队列的懒加载 `ClaudeSDKClient`，统一仲裁审批与提问，处理 GitHub 与模式写接口 |
| 服务端与守护进程 | `status/server/web.py`、`status/server/background.py`、`status/server/__main__.py` | 0.2 / 1.0 | Python `ThreadingHTTPServer`（`daemon_threads = True`）、可达范围控制、CSRF/Origin 校验、`/status.json`、`/api/*` 与前端静态文件 |
| 前端页面 | `status/ui/` | 0.2 / 1.0 | TypeScript + React + Tailwind + shadcn/ui 网页应用，视觉风格固定在 `status/ui/DESIGN.md` |

业务项目只接收状态记录器、审批兜底桥接与 `tools/authorlib.py`。构建器、服务端、SDK 运行器与网页留在团队仓库中，由本机一份安装副本服务所有项目。

### 2.1 1.0 文件改动清单

| 层级 | 文件路径 | 操作 | 核心职责 |
|---|---|---|---|
| 依赖与版本 | `pyproject.toml`、`uv.lock`、`VERSION`、`CHANGELOG.md` | 修改 | 为 `status.server` 锁定 `claude-agent-sdk>=0.1.46`；代码落地时将 `VERSION` 升至 `0.17.0` 并补变更日志 |
| 共享工具（随发布部署） | `tools/authorlib.py`、`tools/installed.py`、`tools/teamlib.py` | 修改 | 下沉 PR/委托/模式/工作者上限操作到 `authorlib.py`；在 `installed.py` 增加 `.venv` 的 `uv sync --locked` 准备逻辑；在 `teamlib.py` 增加 `STATUS_FOLDER`（`team-status`）保护常量 |
| 项目侧钩子（随发布部署） | `hooks/author_command.py`、`hooks/status_recorder.py`、`hooks/status_bridge.py`、`hooks/command_guard.py`、`hooks/write_guard.py`、`hooks/settings-fragment.json` | 修改 / 新增 | 斜杠命令委托给 `authorlib.py`，经团队 `.venv` 启动 `status.server` 并透传 `--public-origin` 与 `--allow-lan-writes`；记录 `transcript_path`；新增 `status_bridge.py`（`tools/deploy.py` 自动打包 `hooks/*.py`）；在 `command_guard.py` 与 `write_guard.py` 中对角色封锁 `team-status` |
| 作者命令技能 | `author/skills/team-dashboard/SKILL.md`、`tests/author/test_team_dashboard.py` | 修改 | 将命令描述从只读更新为控制面，并补充 `--public-origin` 与 `--allow-lan-writes` 参数说明 |
| 看板后端（团队仓库） | `status/server/web.py`、`status/server/background.py`、`status/server/__main__.py`、`status/server/build.py` | 修改 | 新增 `do_POST` 与 `do_PATCH`、CSRF/Origin 校验、`--reach public` 双拓扑、`--public-origin`、`--allow-lan-writes`、`daemon_threads = True` 及向后兼容的 `RECORD_VERSION = 1` 字段 |
| 看板后端（团队仓库） | `status/server/native_sessions.py`、`status/server/sdk_runtime.py`、`status/server/broker.py`、`status/server/actions.py` | 新增 | 带标准库降级的原生会话读取器、强制链接工作树建会话与带队列的 `ClaudeSDKClient` 池、统一 `ApprovalBroker` 及 GitHub/模式写接口 |
| 看板前端（团队仓库） | `status/ui/package.json`、`status/ui/src/api.ts`、`status/ui/src/conversation.tsx`、`status/ui/src/pr-sheet.tsx`、`status/ui/src/panel.tsx`、`status/ui/src/views.tsx`、`status/ui/src/App.tsx`、`status/ui/src/model.ts`、`status/ui/src/record.ts`、`status/ui/src/words.ts` | 修改 / 新增 | 开发依赖引入 `jsdom` 与 `@testing-library/react`；实现收件箱动作卡、统一对话流与队列输入框、PR 差异抽屉、模式切换器与双语 `WORDS` |
| 测试与真机验收 | `tests/conftest.py`、`tests/status/test_public_reach.py`、`tests/status/test_actions.py`、`tests/status/test_native_sessions.py`、`tests/status/test_sdk_runtime.py`、`tests/status/test_broker.py`、`tests/hooks/test_status_bridge.py`、`tests/hooks/test_settings_fragment.py`、`status/ui/src/interaction.test.ts`、`scripts/verify_macmini_live.py` | 修改 / 新增 | 在 `conftest.py` 加 MacBook 禁 Claude 防呆门禁、补齐 L1/L2 离线测试、`public` 离线测试、更新钩子片段测试及 Mac mini 真机验收脚本 |
| 设计文档 | `docs/status.md`、`docs/status_ZH.md`、`docs/commands-and-modes.md`、`docs/deployment.md`、`docs/deployment_ZH.md`、`docs/DESIGN.md`、`docs/DESIGN_ZH.md`、`docs/dependencies.md`、`docs/decision-log.md` | 修改 | 保持 `docs/status.md`（`_ZH.md`）、`docs/deployment.md`（`_ZH.md`）与 `docs/DESIGN.md`（`_ZH.md` 第 4.3、10 和 11.4 节）同步；在 `docs/dependencies.md` 闭环第 76 条并登记 SDK 证据 |

## 3. 状态记录器与审批兜底桥接

### 3.1 状态记录器（`hooks/status_recorder.py`）

在会话的十类事件发生时，向 `<项目 git 目录>/team-status/events.jsonl` 追加一行 JSON。项目的所有工作树共享该目录（与角色标记相同），且其中内容绝不提交到 git。

| 事件 | 表达含义 | 保留内容 |
|---|---|---|
| SessionStart | 会话存在 | 启动来源；1.0 起同时向 `team-status/sessions/<session_id>.json` 记录 `transcript_path` 与 `cwd` |
| UserPromptSubmit | 一轮对话开始；后台任务唤醒会话时也会触发 | 会话标题（如有）；不保留 prompt 正文 |
| PostToolBatch | 会话仍在工作 | 无额外内容 |
| PermissionRequest | 会话请求权限 | 工具名称，不记录工具入参 |
| Notification | 会话等待或发出提示 | 通知类型与单行文本 |
| Stop | 当前轮次结束 | 在事件文件中记最后消息首行；将完整最新回复覆盖写入 `team-status/last/<session id>.txt` |
| StopFailure | 当前轮次报错终止 | 无额外内容 |
| SubagentStart, SubagentStop | 工作者启动或结束 | 工作者编号与类型 |
| SessionEnd | 会话结束 | 结束原因 |

| 规则 | 原因 |
|---|---|
| 仅在 `team-status` 目录存在时写入 | 该目录在作者添加项目时创建；此前工具保持关闭 |
| 单行不超过 3,500 字节并追加写入 | 两个会话同时写入时不会交错破坏行结构 |
| 异步后台运行、从不拒绝、任何异常均返回 0 | 会话完全无感知 |
| 最新回复截断上限为 64 kB | 控制磁盘与传输体积 |

### 3.2 审批兜底桥接（`hooks/status_bridge.py`，1.0）

在 `hooks/settings-fragment.json` 中注册于 `autopilot_guard.py` 之后的 `PermissionRequest` 与 `PreToolUse`（`AskUserQuestion|mcp__ccd_turn__wrap_up`），超时设为 `timeout: 600`。

| 情形 | 行为 |
|---|---|
| 项目处于 `autopilot`、`team-status` 不存在，或 `~/.claude/team-status/server.json` 无存活本机服务 | 立即以 `0` 空输出退出，绝不拖慢日常工作（`docs/protection_ZH.md` 原则 1） |
| 处于 `manual` 模式且本机看板存活 | 携带 `X-Team-Bridge` 向 `POST http://127.0.0.1:<port>/api/internal/wait` 发起最长 540 秒阻塞等待 |
| 作者在看板点击允许或拒绝 | 输出 `PermissionRequest` 的 `hookSpecificOutput` 决策 JSON（`allow` 或带理由的 `deny`） |
| 作者在看板回答 `AskUserQuestion` | 输出 `PreToolUse` 的 `permissionDecision: "allow"` 并附 `updatedInput: {**input, "answers": answers}` |
| 作者在看板回答 Desktop 专属 `mcp__ccd_turn__wrap_up` 提问框 | 以退出码 `2` 向 `stderr` 输出 `[Author via Dashboard] The author answered your question: <answer>. Proceed accordingly.`，将作者原话直接送回会话继续本轮（复用 `autopilot_guard.py` 已验证的拦截通道） |
| 作者点击 `fallback_local`、服务停止或满 540 秒超时 | 以 `0` 空输出退出，由 Claude Desktop 立即弹出原生提示框 |

## 4. 会话状态、原生会话历史与 SDK 运行器

### 4.1 从事件到会话状态

| 状态 | 进入条件 |
|---|---|
| working | 一轮开始或收到心跳；或本轮结束但仍有工作者在运行 |
| waiting | 会话或其工作者发出权限请求，或发出需要权限/回答的通知；随后任意其他事件结束该状态 |
| idle | 当前轮次结束且没有运行中的工作者 |
| failed | 当前轮次因错误终止 |
| ended | 会话已结束，保留展示 1 天 |
| stale | 处于 working 且超过 15 分钟无新事件（崩溃会话不会发结束事件） |

会话通过 `role.py set` 写入的角色标记关联到角色与任务；其工作者包括未结束的写入工作者记录，以及已开始未结束的只读工作者。

### 4.2 原生会话发现与对话读取（`native_sessions.py`，1.0）

1. **会话发现**：调用 `claude_agent_sdk.list_sessions(directory=str(root), include_worktrees=True)`（缺少 SDK 时降级扫描 `team-status/sessions/*.json`），按 `session_id` 关联 `.git/team-roles/*.json`，并只读扫描 `~/Library/Application Support/Claude*/claude-code-sessions/local_*.json` 补齐 Desktop 自定义标题。
2. **安全路径定位**：客户端只传 `(project, session_id)`，绝不接受任意文件路径。服务端从 SDK 索引或 `team-status/sessions/<session_id>.json` 解析出 `.jsonl` 路径并校验其位于 `~/.claude/`（或测试夹具根目录）内。
3. **消息投影与缓存**：调用 `get_session_messages(session_id, directory=str(cwd))`（无 SDK 时由 Python 标准库直接解析 `.jsonl`），按 `(mtime_ns, size)` 缓存；投影为 `user`、`assistant`、`thinking`、`tool_use` 与 `tool_result` 块，过滤 `isMeta` 及 `<local-command-*>` / `<task-notification>` 噪音，剥离 base64 图片，对超过 `16 KB` 的 `tool_result` 自动折叠并提供按需展开接口。
4. **外部写忙检测**：`is_busy_externally(session_id, last_sdk_write_ms, busy_window_ms=5000)` 在 `.jsonl` 最近 5 秒内被外部进程修改时返回 `True`。

### 4.3 统一 Agent SDK 运行器与消息队列（`sdk_runtime.py`，1.0）

`status/server/sdk_runtime.py` 运行独立常驻 `asyncio` 守护线程，通过 `asyncio.run_coroutine_threadsafe` 承接同步 HTTP 处理器调用：

1. **会话槽位（`SessionSlot`）**：保存 `project_root`、原生 `session_id`、工作树 `cwd`、`role`、懒加载 `ClaudeSDKClient`、`active_op_id`、`last_sdk_write_ms`、有界 `live_events` 环形缓冲（`maxlen=500`）、单调 `seq` 与待发 `queue`。
2. **SDK 启动选项**：显式将 `cli_path` 绑定至经核验的本机 `claude` 可执行文件，传入 `resume=session_id`（新建会话传 `agent=role`）、`setting_sources=["user", "project", "local"]`、`permission_mode="default"`、`include_partial_messages=True` 与 `can_use_tool=broker.await_sdk_approval`。若未安装 `claude_agent_sdk`，运行器接口返回 `503 sdk_unavailable`，不影响只读状态、标准库历史查看与 GitHub 操作。
3. **新建角色会话（强制链接工作树规则）**：续聊已有会话沿用原工作树 `cwd`；从看板新建角色会话时**绝不使用项目主目录作为 `cwd`**（`docs/protection_ZH.md` 第 7 节）：服务端先确认 `teamlib.team_differences` 为空，在 `.claude/worktrees/<role>-<task>`（Coordinator 为 `records`）创建或选用链接工作树后启动 `ClaudeSDKClient(agent=role, cwd=worktree)`，并登记 `role.py set <role> <task>`。
4. **提交、幂等、排队与中断**：每次发送携带 `operation_id` 经 `OperationLedger` 去重；以 `/team-` 开头的行不进模型，直通 `actions.py`；槽位运行中或 `is_busy_externally` / 记录器显示电脑端忙碌时自动进入 `slot.queue`（支持编辑与取消），待外部轮次结束且 `.jsonl` 静默满 5 秒后自动出队；`interrupt()` 调用 `await client.interrupt()` 并关闭该轮实例，空闲回收器会关闭 10 分钟无活动的 `ClaudeSDKClient`。

### 4.4 统一授权与 `AskUserQuestion` 仲裁器（`broker.py`，1.0）

`status/server/broker.py` 将 SDK `can_use_tool` 轮次与 `status_bridge.py` 电脑端轮次统一归入 `PendingApproval` 状态机（`pending` -> `allowed` / `denied` / `answered` / `fallback_local` / `expired`）：

1. **输入完整性与去重**：拒绝超过 `100 KB` 的工具输入，防止截断参数被误批；按 `(operation_id, tool_use_id)` 指纹去重。
2. **工具决策**：放行返回 `PermissionResultAllow(updated_input=original_input)`（单次 `allow` 或将 `tool_name` 加入 `slot.allow_tools` 的 `allow_session`），拒绝返回 `PermissionResultDeny(message=...)`。
3. **结构化提问**：针对 `AskUserQuestion`，逐项核验 `input["questions"]` 键完整后返回 `PermissionResultAllow(updated_input={**original_input, "answers": answers})`（多选序列化细节在 Mac mini M6 实测锁定）；针对 Desktop 专属 `mcp__ccd_turn__wrap_up`，将作者回答交由 `status_bridge.py` 以 `exit(2)` + `stderr` 回传。

## 5. 状态记录、GitHub 操作与 HTTP 接口

### 5.1 状态记录（`/status.json`）

`build.project_record` 为每个项目生成一条状态记录，服务端汇总在 `/status.json` 返回。1.0 保持 `RECORD_VERSION = 1` 并以向后兼容的可选字段扩展，确保未刷新的旧页面平稳渲染。

| 字段 | 版本 | 来源 |
|---|---|---|
| `stages` | 0.2 | 计划的 `Stage <n>: <title>` 标题与看板：任务全合并/关闭/放弃则为 closed，有其他任务则为 open，无任务则为 ahead |
| `tasks` | 0.2 | 取最后变更看板的分支（`records` 或默认分支）；进行中任务优先以对应任务分支目录为准（状态、持有者、轮次） |
| `tasks[].pr`、`checks` | 0.2 | 通过两次 `gh pr list` 获取并缓存 60 秒（1.0 起看板执行 PR 写操作后立即失效该缓存） |
| `waiting` | 0.2 | 带 `needs-author` 标签的开放 PR（区分 `approve` 或 `merge`）、看板 `For the author` 清单条目及 `waiting` 状态会话 |
| `roles` | 0.2 / 1.0 | 各角色最新未久结束的会话，含状态、任务、完整最新回复与工作者；1.0 新增可选 `queued_count` 与 `pending_approval_id` |
| `events`、`problems` | 0.2 | 最近 60 条动态与非致命读取异常（如 GitHub 不可达），均带结构化代码与英文原文 |
| `csrf`、`can_write`、`reach`、`projects[].approvals` | 1.0 | 顶层 CSRF 令牌、连接可写标志、当前可达级别，以及完整待批权限与提问载荷 |

本地分支优先于远端副本：会话在同仓库的工作树中工作，服务端在推送前即可看到提交，且从不自动向远端拉取。

### 5.2 GitHub 拉取请求与团队控制操作（`authorlib.py` 与 `actions.py`，1.0）

将 `hooks/author_command.py` 核心逻辑下沉到纯标准库的 `tools/authorlib.py`，使斜杠命令与 `status/server/actions.py` 共用同一实现与审计记录：

- `inspect_pr(root, number)` 与 `diff_pr(root, number, max_bytes=131072)`：返回 PR 元数据、改动文件、保留路径类别（`R1` 至 `R6`）、CI 三项检查状态（`tests`、`team-check`、`review-gate`）、正文及限长 `gh pr diff`。
- `merge_pr(root, number, expected_oid, confirm_reserved=False, actor="dashboard")`：校验 PR 为 `OPEN` 且非草稿、校验 `headRefOid == expected_oid`、涉及 `R1` 或 `R4` 且 `confirm_reserved` 未置 `True` 时拒绝、执行 `gh pr merge <n> --squash --auto --match-head-commit <expected_oid>`、记入 `<git-dir>/team-author/commands.jsonl`（带 `"via": "dashboard"`），并清除 `Status._pulls[root]`。
- `comment_pr`、`approve_delegation_item`、`switch_mode`（切回 `manual` 返回期间决策报告）与 `change_worker_limit` 遵循相同的审计与清缓存契约。

### 5.3 HTTP 接口契约

| 接口路径 | 版本 | 用途 | 核心请求 / 响应字段 |
|---|---|---|---|
| `GET /status.json` | 0.2 / 1.0 | 全局状态轮询 | `v: 1`、`projects[]`，以及可选 `csrf`、`can_write`、`reach`、`approvals[]`、`queued_count` |
| `GET /api/projects/<p>/sessions/<s>/messages` | 1.0 | 会话历史分页 | `?before=<seq>&limit=60` -> `{messages, has_more, next_live_seq}` |
| `GET /api/projects/<p>/sessions/<s>/events` | 1.0 | 实时流式增量 | `?after=<seq>` -> `{events, next_seq, state, queue}` |
| `GET /api/projects/<p>/sessions/<s>/tool-output/<id>` | 1.0 | 展开折叠工具输出 | 完整未截断的 `tool_result` 文本 |
| `POST /api/projects/<p>/sessions` | 1.0 | 新建原生角色会话 | `{role, task, worktree?, prompt, operation_id}`（仅限链接工作树） |
| `POST /api/projects/<p>/sessions/<s>/messages` | 1.0 | 向原生会话发消息 | `{operation_id, text, queue: true}` |
| `PATCH /api/projects/<p>/sessions/<s>/queue/<op>` | 1.0 | 编辑或取消排队消息 | `{action: "edit" \| "cancel", text?}` |
| `POST /api/projects/<p>/sessions/<s>/interrupt` | 1.0 | 中断活跃 SDK 轮次 | `{}` -> `{status: "interrupted"}` |
| `POST /api/projects/<p>/approvals/<id>/resolve` | 1.0 | 处理权限或回答提问 | `{decision: "allow" \| "allow_session" \| "deny" \| "fallback_local", answers?, message?}` |
| `GET /api/projects/<p>/prs/<n>` | 1.0 | 查看 PR 详情与差异 | `{files, reserved_classes, head_oid, checks, body, diff}` |
| `POST /api/projects/<p>/prs/<n>/merge` | 1.0 | 批准并合并 PR | `{head_oid, confirm_reserved}` |
| `POST /api/projects/<p>/prs/<n>/comment` | 1.0 | 评论或关闭 PR | `{body, close: false}` |
| `POST /api/projects/<p>/delegations/<gid>/approve` | 1.0 | 批准委托项 `G-<n>` | `{}`（按原文 SHA-256 绑定） |
| `POST /api/projects/<p>/mode` | 1.0 | 切换 `manual` / `autopilot` 与常驻 `allow-reserved` | `{mode, end?, allowed_reserved?}`（切回 `manual` 返回期间决策报告；`R1` 与 `R4` 始终拒绝） |
| `POST /api/projects/<p>/worker-limit` | 1.0 | 修改写工作者上限 | `{limit}` |
| `POST /api/internal/wait` | 1.0 | 本机 `status_bridge.py` 等待 | 仅限 `127.0.0.1` + `X-Team-Bridge` |
| `GET /pair?c=<ticket>` | 0.18 | 一次性二维码配对跳转 | 消费 90 秒票据，签发 90 天 `HttpOnly` 设备 Cookie（HTTPS 附加 `Secure`），`303` 跳转至 `/?paired=1` 或 `/?pair_error=expired` |
| `GET /api/devices` | 0.18 | 配对信息与已授权设备列表 | `{routes[], ticket, devices[], last_paired_name}`（需鉴权且 `can_write`） |
| `POST /api/pair/new` | 0.18 | 重新生成一次性配对票据 | `{}` -> `{ticket}`（替换旧未消费票据） |
| `POST /api/pair/verify` | 0.18 | 核验 6 位数字配对码 | `{code}`（校验可达范围与 `Origin`；最多 5 次尝试；签发 90 天设备 Cookie） |
| `POST /api/devices/<id>/revoke` | 0.18 | 移除单台已绑定设备 | `{}` -> `{revoked, device}`（拒绝移除 `master` 或当前会话） |
| `GET /api/nodes` | 0.20 | 查询已连接机器与隧道端口建议 | `{machines[], next_tunnel_port, hub_host}` |
| `POST /api/nodes` | 0.20 | 在主节点登记远端机器节点 | `{name, url, token, tunnel_port?}` -> `{node, probe}`（仅允许回环、Tailscale 或 HTTPS 地址） |
| `PATCH /api/nodes/<id>` | 0.20 | 重命名主节点或远端节点名称 | `{name}` -> `{ok, id, name}` |
| `POST /api/nodes/<id>/test` | 0.20 | 探测远端节点连通性并刷新快照 | `{}` -> `{ok, rtt_ms, error, last_seen}` |
| `POST /api/nodes/<id>/remove` | 0.20 | 移除远端节点及其离线快照 | `{}` -> `{removed}`（拒绝移除主节点） |
| `PATCH /api/workspace/projects/<p>` | 0.20 | 更新仅看板层的项目元数据 | `{title?, pinned?, archived?}` 写入 `workspace.json`（绝不修改 git 仓库） |
| `POST /api/workspace/reorder` | 0.20 | 持久化拖拽后的项目顺序 | `{group, ordered_labels[]}` |
| `POST /api/machines/<m>/projects` | 0.20 | 在主节点或在线远端机器添加项目 | `{path, title?}`（经 `X-Team-Peer` 转发；远端离线返回 `409 machine_offline`） |
| `POST /api/machines/<m>/projects/<p>/forget` | 0.20 | 仅从看板列表中移除项目 | `{}`（记录路径以便重新发现添加；本地仓库与记录文件保持原样） |

## 6. 命令与安装运行环境

在团队仓库中运行：

```
uv run python -m status.server add <project folder>      turn the tool on for a project, and put it on the list
uv run python -m status.server forget <project folder>   take it off the list; what was recorded stays
uv run python -m status.server list                      the projects on the list
uv run python -m status.server text [<project folder>]   the status as text
uv run python -m status.server build [<project folder>]  the status record, as JSON
uv run python -m status.server serve [--port 8765] [--reach local|lan|public] [--public-origin https://...] [--allow-lan-writes]
                                                         the page; prints its address for each way in
uv run python -m status.server start [--port …] [--reach …] [--public-origin …] [--allow-lan-writes]
                                                         the same in the background; run again, it finds the page that runs
uv run python -m status.server stop                      end the page that runs in the background
uv run python -m status.server pair                      mint a 90s one-time 6-digit code and QR pairing links
uv run python -m status.server peer-info                 print this node's machine id, name, port and peer token as JSON
uv run python -m status.server peer-add --name … --url … --token …
                                                         register a remote peer status server on this hub
uv run python -m status.server node-name "<name>"        set this machine's display name on the dashboard
```

项目列表（`projects.json`）、浏览器密钥（`token`）、已绑定设备（`devices.json`，`0600`）、工作区偏好（`workspace.json`，`0600`）、远端节点登记与快照（`peers.json` 与 `peer_cache/`，`0600`）、回环桥接密钥（`bridge.secret`，`0600`）、运行状态（`server.json`）与日志（`server.log`，`0600`）全部保存在项目之外的 `~/.claude/team-status/`。`start` 将服务作为独立后台进程启动直到电脑重启，并会自动重启旧 `VERSION` 的后台进程。`serve` 提供由 `pnpm --dir status/ui build` 编译出的 `status/ui/dist`。

**作者命令与安装运行环境。** 在任意 Claude Code 会话中键入：

```
/team-dashboard ["<project folder>"] [local | lan | public | stop | forget] [--public-origin https://...] [--allow-lan-writes]
```

在 0.10.0 及以上的团队项目内由 `hooks/author_command.py` 执行；在项目外由个人技能链接 `~/.local/share/engineering-experiment-team/author/skills/team-dashboard`（`author/skills/team-dashboard/SKILL.md`）执行（`docs/deployment_ZH.md` 第 8 节；D-61、D-63）。1.0 起 `tools/installed.py` 与 `hooks/author_command.py` 在启动前自动通过 `uv sync --locked` 同步 `<installed>/.venv` 并以 `<installed>/.venv/bin/python` 运行 `status.server`；若缺少 `uv`，则降级用系统 `python3` 启动（状态页、标准库读会话历史与 GitHub 动作仍可用，SDK 发消息返回 `503 sdk_unavailable`）。

## 7. 服务可达范围、`--reach public` 与安全机制

| 要点 | 行为规则 |
|---|---|
| 响应范围 | 严格按 `--reach` 级别判定（见下表）；任何级别均拒绝来自公网裸 IP 的直接请求 |
| 访问密钥 | `serve` 打印的地址带 `?k=<secret>`。首次响应写入 `HttpOnly; SameSite=Strict` Cookie（HTTPS `--public-origin` 追加 `Secure`），前端剥离地址栏 `?k=`；无密钥返回 `403` |
| 刷新频率 | 状态记录最多每 2 秒重建一次；每项目最多每 60 秒请求一次 GitHub（看板执行 PR 写操作后立即失效缓存） |
| 优雅停机 | `ThreadingHTTPServer` 启用 `daemon_threads = True`，确保挂起的钩子长轮询线程不会卡住 `stop` 或 `SIGTERM` |
| 项目读取失败 | 标明失败项目及原因，其余项目正常展示 |

### 7.1 可达级别与 `--reach public` 双拓扑

| `--reach` | 响应对象 | 写操作权限（1.0） | 访问地址形式 |
|---|---|---|---|
| `local` | 仅本机（`127.0.0.1`） | 读写 | `http://127.0.0.1:8765/?k=<secret>` |
| `lan`（默认） | 局域网（`10.0.0.0/8`、`172.16.0.0/12`、`192.168.0.0/16`、`169.254.0.0/16`） | 默认只读（写请求返回 `403`，除非开启 `--allow-lan-writes`） | `http://<lan ip>:8765/?k=<secret>` |
| `public` | 私网内作者自有设备（`100.64.0.0/10`）或显式 HTTPS 隧道（`--public-origin`） | 读写 | `http://<tailscale ip or DNSName>:8765/?k=<secret>` 或 `https://<public-origin>/?k=<secret>` |

| `public` 拓扑（1.0） | 套接字地址与请求头 | 服务端校验规则 |
|---|---|---|
| Tailscale IPv4 或 MagicDNS 直连 | `client` 与 `dialed` 同属 `100.64.0.0/10`（`kind == "public"`）；`Host` 与 `Origin` 可为 IPv4 或 `Self.DNSName` | `answers("public", ...)` 放行同属 `100.64.0.0/10` 的连接；`allowed_origins` 自动包含 `tailscale status --json` 中的 Tailscale IP 与 `Self.DNSName` |
| HTTPS Tailscale Serve 或反向隧道 | 套接字看到 `127.0.0.1`（`local`）；浏览器发送 `Origin: https://<host>[:port]` | `--public-origin https://<host>[:port]`（须为 `https://` 并存入 `server.json`）：对回环代理连接放行精确匹配的 `Origin` 并为 `Set-Cookie` 添加 `Secure`；绝不信任 `X-Forwarded-For` |

附加规则：`local` 之外禁止 `--no-token`；统一按 IPv4 判定使浏览器从 IPv6 自动回退；所有 `POST` 与 `PATCH` 均需校验 `Cookie`、`X-Team-CSRF`（`hmac_sha256(token, "team-status-csrf")[:32]`）与 `allowed_origins` 中的 `Origin`；`/api/internal/*` 仅限 `127.0.0.1` 与 `X-Team-Bridge`。

## 8. 前端页面与双语机制

| 视图 | 路由 | 内容（0.2 + 1.0） |
|---|---|---|
| 收件箱 | `/` | 跨项目汇总待作者处理项：PR 行含三项检查（`tests`、`team-check`、`review-gate`）、`R1`–`R6` 徽标、GitHub 外链、差异抽屉与绑定提交的批准合并（`R1`/`R4` 二次确认弹窗）；权限行展示完整命令/路径与允许/拒绝/交回本地按钮；`AskUserQuestion` 选项与输入；委托项 `G-<n>` 批准 |
| 全部项目 | `/all` | 每个项目的阶段进度条、当前阶段，以及工作中、空闲与等待中的会话计数 |
| 看板 | `/p/<project>` | 计划阶段条、项目顶栏 `manual` / `autopilot` 模式胶囊（含 `allow-reserved` 与并行上限控制）、`lan` 只读提示条、紧凑单行待办条与四栏任务看板 |
| 角色 | `/p/<project>/roles` | 纯净角色列表（不重复放待办区块）：每个角色一行，展示状态、任务、PR 与检查、排队数，以及内联琥珀色请求摘要或最新消息预览 |
| 动态 | `/p/<project>/activity` | 项目动态，最新在前 |
| 节点与设备 | `/devices` | 统一双页签视图：已连接的主节点与远端机器节点（状态、延迟探测、反向隧道接入向导）以及已授权的手机与浏览器访问设备 |

点击角色打开右侧统一 `RolePanel`（概览 + 完整原生对话时间线，含历史分页、实时 `text_delta` / `thinking_delta`、可折叠工具块、内联审批卡、消息输入框、中断按钮及可编辑/撤回的排队条）。页面每 5 秒轮询 `/status.json`，失联 15 秒提示断连，并支持 `?sample` 离线演示数据。

**双语机制（`status/ui/src/words.ts` 与 `status/ui/src/words.test.ts`）。** 侧栏（或手机顶栏）按钮可在中英文间切换并按设备本地持久化。全部界面词条集中维护在 `WORDS.en` 与 `WORDS.zh`；`words.test.ts` 要求两侧键路径完全一致、非空，且 `WORDS.zh` 中除 `GitHub` 与 `Claude` 外不得出现连续两位及以上英文字母（中文界面不裸写 `PR`、`Diff`、`ID` 或 `OK`）。

## 9. 隐私与安全边界

| 要点 | 规则 |
|---|---|
| 磁盘存储内容 | 项目 git 目录内仅存事件流（`events.jsonl`）、最新回复（`last/<id>.txt`）与会话路径索引（`sessions/<id>.json`）；完整对话记录留在 Claude Code 自有的 `~/.claude/projects/*.jsonl`，绝不提交入库 |
| 网络加密与写保护 | `lan` 流量为明文 HTTP，因此 1.0 默认只读；远程读写走 Tailscale（`100.64.0.0/10`）或 HTTPS（`--public-origin`）加密通道 |
| 角色隔离与审计 | `hooks/command_guard.py` 与 `hooks/write_guard.py` 对角色封锁 `team-status`（保护 `token` 与 `bridge.secret`），与 `team-author` 和 `team-roles` 同级；看板全部写操作记入 `team-author/commands.jsonl` 并在切回 `manual` 时汇总审阅 |
| 关闭方式 | `forget` 将项目移出看板；删除 `team-status` 目录即可同时停止 `status_recorder.py` 与 `status_bridge.py` |

## 10. 测试架构与 `--reach public` 专项验证

### 10.1 四层测试金字塔

| 层级 | 执行环境 | 覆盖内容 | 测试手段 |
|---|---|---|---|
| L1 后端离线单元与并发测试 | MacBook 与 CI（`uv run pytest`） | 安全/CSRF/`public` 门禁、GitHub 与模式动作、`.jsonl` 发现与折叠、SDK 运行器排队/幂等/中断、`ApprovalBroker`、`status_bridge.py` 回落、`team-status` 守卫 | `tmp_path` 真 Git 仓库、回环 `ThreadingHTTPServer`、`fake_gh`、注入式 `FakeSDKClient`、`conftest.py` 禁本机 `claude` 防呆锁 |
| L2 前端交互测试 | MacBook 与 CI（`pnpm --dir status/ui test`） | CSRF 头注入、`lan` 只读禁按钮、`R1`/`R4` 二次确认弹窗、审批防连点、`AskUserQuestion` 表单校验、排队编辑与取消、`words.test.ts` | `vitest` + `jsdom` + `@testing-library/react` + Mock `fetch` |
| L3 仓库一致性门禁 | MacBook 与 CI（`uv run pytest tests/repo`） | 双语文档逐行同构（含 `status.md` 与 `status_ZH.md`）、链接、`settings-fragment.json` 一致性、角色文件、凭证扫描、`VERSION` 与 `CHANGELOG.md` | 复用现有 `tests/repo/` 套件 |
| L4 真实 Claude Code、SDK 与 `--reach public` 测试 | **仅限 Mac mini**（`scripts/verify_macmini_live.py --on-mac-mini`） | 真实 `claude` CLI + `claude-agent-sdk` 闭环、真实 Tailscale / HTTPS `--reach public` 访问与写操作、真实模型冒烟 | 主机名与 `--on-mac-mini` 双重门禁、回环假 Anthropic 服务实现零成本确定性真 CLI 测试、远端真机测试 `public` |

### 10.2 `--reach public` 专项验证计划

1. **离线契约套件（`tests/status/test_public_reach.py`，MacBook 与 CI 执行）**：验证 `answers("public", client, dialed)` 对 `100.64.0.0/10` 地址对放行、对公网裸 IP（`8.8.8.8`）及跨网段（`192.168.x` 到 `100.64.x`）拒绝、源自 `tailscale status --json` 的 MagicDNS `Host` 与 `Origin`、`--public-origin https://...` 回环放行与 `Secure` Cookie、缺 `?k=` 或伪造跨端口 `Origin` 返回 `403`，以及 `lan` 默认只读与 `--allow-lan-writes` 切换。
2. **Mac mini 真机 `--reach public` 实测（`scripts/verify_macmini_live.py --on-mac-mini --mode public-net`）**：
   - 在 Mac mini 启动 `status.server start --reach public`（若配置了 HTTPS Serve 或隧道则同时测试 `--public-origin`），核验 `tailscale status --json` 正确解析出 Mac mini 的真实 `100.x.y.z` 地址与 `DNSName`。
   - 从同一私网内的另一台设备发起访问：确认不带 `?k=` 返回 `403`、首次带 `?k=` 返回 `200` 并种下 `HttpOnly` Cookie 且剥离 `?k=`，确认源地址属于 `100.64.0.0/10`（或受信 `public-origin`）。
   - 在真实 `public` 链路上携带 `X-Team-CSRF` 实测写操作闭环（发消息、允许工具权限、回答 `AskUserQuestion`、执行测试 PR 动作），并确认伪造 `Origin` 返回 `403`。
   - 更新 `docs/dependencies.md`（将第 76 条从未试过推进为带日期与 Mac mini 证据的实测确认，并补充 SDK 条目）及下方第 11 节。

## 11. 已建状态（0.2）与 1.0 实施里程碑

### 11.1 0.2 已建状态

| 项目 | 0.2 当前状态 |
|---|---|
| 桌面端事件试测 | 已完成：`docs/dependencies.md` 第 73 条 |
| 记录器、构建器、服务端、文本输出及对应测试 | 已建成 |
| 只读前端页面（五视图、记录与双语词表测试） | 已建成；交互组件测试在 1.0（M4）补齐 |
| 三级可达范围（`local`、`lan`、`public`） | `local` 与 `lan` 已在电脑和手机实测；`public` 已在 1.0（M6：Mac mini 实测 `100.64.0.0/10` Tailscale + MagicDNS + `--public-origin`）真机验收 |
| 临时项目实时会话试用 | 已用单个桌面端角色会话验证；完整多角色团队实测待做 |
| 中英文切换、`/team-dashboard` 与后台守护进程 | 已建成并试用 |
| 收件箱展示开放变更请求 | 未建：变更请求尚无工具可读状态字段 |

### 11.2 1.0 实施里程碑

| # | 里程碑 | 交付物 | 验收门禁 |
|---|---|---|---|
| M1 | 安全防呆、`authorlib.py` 抽离与 `public` 网关（已于 0.17.0 建成） | `tests/conftest.py` MacBook 防呆锁；`tools/authorlib.py` 共享动作；`command_guard.py` / `write_guard.py` 封锁 `team-status`；升级 `status/server/web.py`、`background.py`、`__main__.py`（CSRF、写门禁、`--reach public` 双拓扑与 `--public-origin`）；`installed.py` `.venv` 同步 | `uv run pytest tests/status/test_public_reach.py tests/status/test_status.py tests/hooks/test_autopilot.py tests/hooks/test_command_guard.py tests/hooks/test_write_guard.py` |
| M2 | GitHub 动作与原生会话读取（已于 0.17.0 建成） | `status/server/actions.py`、`status/server/native_sessions.py`（带标准库降级）、`hooks/status_recorder.py` 补记 `transcript_path`、`build.py` 向后兼容的 `RECORD_VERSION = 1` 字段 | `uv run pytest tests/status/test_actions.py tests/status/test_native_sessions.py tests/hooks/test_status_recorder.py` |
| M3 | 统一 SDK 运行器与审批仲裁器（已于 0.17.0 建成） | `pyproject.toml` 接入 `claude-agent-sdk`、`status/server/broker.py`、`status/server/sdk_runtime.py`（含新建会话强制链接工作树规则）、`hooks/status_bridge.py`（`AskUserQuestion` + `mcp__ccd_turn__wrap_up`）、`hooks/settings-fragment.json`、`author/skills/team-dashboard/SKILL.md` | `uv run pytest tests/status/test_broker.py tests/status/test_sdk_runtime.py tests/hooks/test_status_bridge.py tests/hooks/test_settings_fragment.py tests/author/test_team_dashboard.py` |
| M4 | 前端交互升级与 L2 组件测试（已于 0.17.0 建成） | `status/ui/src/api.ts`、`conversation.tsx`、`pr-sheet.tsx`，更新 `views.tsx`、`panel.tsx`、`App.tsx`、`model.ts`、`record.ts`、`words.ts`、`interaction.test.ts` | `pnpm --dir status/ui test && pnpm --dir status/ui build` |
| M5 | 文档同步与 MacBook 全量回归（已于 0.17.0 建成） | 更新 `docs/status.md`（`_ZH.md`）、`docs/commands-and-modes.md`、`docs/deployment.md`（`_ZH.md`）、`docs/DESIGN.md`（`_ZH.md` 第 4.3、10 和 11.4 节）、`VERSION`、`CHANGELOG.md` | MacBook 上全量 `uv run pytest` 与 `pnpm --dir status/ui test && pnpm --dir status/ui build` 全绿且零 `claude` 调用 |
| M6 | Mac mini 真 SDK 与 `--reach public` 验收（2026 年 12 月 5 日实机通过） | `scripts/verify_macmini_live.py --on-mac-mini`（假模型真 CLI 闭环 + `public` 真私网 + 真模型冒烟）及双机跨设备 Tailscale 与 LAN 实测；更新 `docs/dependencies.md`（第 76 与 90 条）及 `docs/decision-log.md` | Mac mini 上 L4 全部通过（`Claude Code 2.1.306`、`claude-agent-sdk==0.2.190`、`Tailscale 1.106.4`）并将实测证据写入 `docs/dependencies.md` |
