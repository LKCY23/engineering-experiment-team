# 双宿主会话运行时与信令总线

> **版本 1.1，2026 年 12 月 10 日。本文规定双宿主（`desktop` 与 `cli`）多智能体会话运行时与持久化信令总线架构规范（`#133`、`#138`、`#145`）。**
> 关联规范：`docs/DESIGN_ZH.md`、`docs/status_ZH.md`、`docs/deployment_ZH.md`、`docs/protection_ZH.md`、`docs/task-workflow_ZH.md`、`docs/checking-protocol_ZH.md`、`docs/maintenance_ZH.md`、`docs/workflow-slimming_ZH.md`、`docs/coordination.md`、`docs/commands-and-modes.md`、`docs/decision-log.md` 与 `docs/dependencies.md`。
> 英文版是 `docs/session-bus.md`，本文与它逐节、逐表对应。

## 1. 背景、约束与非目标

### 1.1 `v0.22.1` 中的结构性瓶颈

上层研究治理协议（角色分离、文件交接、Git 分支接力棒、钩子守卫与独立审查）已经成熟，但底层的会话创建与跨会话通信仍强绑定在 Claude Desktop 的私有会话机制上，造成三项瓶颈：

| 瓶颈 | `v0.22.1` 现行行为 | 运行影响 |
|---|---|---|
| Desktop 回合与槽位限制 | 启动会话依赖 Desktop 内部工具（`mcp__ccd_session__start_session`），客户端会拒绝在非作者直接发起的回合中新建会话，并限制单回合并发拉起数量（`skills/team-coordinate/reference/autopilot.md`） | 自动驾驶首回合必须硬性预热角色与空转 `spare` 会话；夜间无人值守期间无法动态替换崩溃或上下文膨胀的会话，也无法按需拉起配对子会话 |
| 易失且无确认的跨会话信令 | 交接依赖面向 `local_<id>` 的 Desktop 内置 `SendMessage`，缺少团队级持久化投递台账与重试看门狗 | 一旦目标回合触发 `StopFailure`、外部占用冲突或漏发消息调用，全队即进入静默停摆，只能等待人工介入或整点定时唤醒 |
| 割裂的 SDK 运行时 | `status/server/sdk_runtime.py` 已通过 `claude-agent-sdk`（`ClaudeSDKClient`）为 `/team-dashboard` 驱动原生会话，但团队角色本身无法调用它来管理生命周期或跨会话发信 | 两套会话运行时彼此割裂：角色协作走 Desktop `local_<id>`，状态服务走原生 CLI UUID `.jsonl` 会话 |

### 1.2 硬性约束

| # | 约束 | 保障方式 |
|---|---|---|
| 1 | 业务协议零分叉：七个角色文件（`agents/*.md`）与技能（`skills/team-*/`）绝不分裂成 Desktop 与 CLI 两套业务规则；交接文件（`brief.md`、`report-<n>.md`、`review-<n>.md`）、`check.py` 与全部守卫保持完全共用 | 宿主相关的通信方式由 `hooks/mode_line.py` 在回合入口动态注入薄提示 |
| 2 | 部署侧纯标准库：部署到项目 `.claude/team/` 与 `.claude/hooks/team/` 下的所有脚本仅使用 Python 3.12 标准库，绝不导入 `claude-agent-sdk` 或污染项目的科研 `.venv` | `tools/bus.py` 通过 `127.0.0.1` 与运行在 `<installed>/.venv` 中的 `status.server` 通信 |
| 3 | 可视化层宿主无感：`/team-dashboard`（`status/ui/`）对 Desktop 与 CLI 会话采用完全一致的渲染逻辑，前端不写任何宿主分支 | 所有宿主均产出统一的 `.git/team-roles/*.json`、`team-status/events.jsonl`、原生 `~/.claude/projects/<slug>/<uuid>.jsonl` 与 `status/server/broker.py` 审批记录 |
| 4 | 单规划者与防裂变边界：保持 `docs/coordination.md` 不变；仅 `coordinator`（及作者）有权创建、轮换或退役角色会话，并受硬性并发上限与速率熔断器约束 | 由 `hooks/command_guard.py`（调用者角色核验）与 `status/server/bus_store.py` 双重强制 |
| 5 | 框架项目无关性：绝不硬编码任何具体科研项目名、机器名或 `main` 等分支字面量 | 由 `tests/repo/` 与代码审查保障 |

### 1.3 非目标

| 非目标 | 理由 |
|---|---|
| 运行期跨宿主热迁移 | 单次活跃运行只选 `desktop` 或 `cli` 之一；跨阶段冷切换本就可通过 Git 记录自然完成（`docs/DESIGN_ZH.md` 原则 6） |
| 篡改 Claude Desktop `app.asar` 或伪造 `local_*.json` | Desktop 私有侧边栏元数据包含大量 Electron 内部状态字段，客户端升级即失效（`docs/decision-log.md`，`D-72`） |
| 去中心化共享抢单池 | 科研工作强依赖角色分离以及由唯一协调者规划互不冲突的 `may_write` 路径（`docs/coordination.md`） |
| 替代会话内短工 | 短生命周期的 `reading` 工作单元与规则 `E1` `writing` 工作单元继续在父会话内使用 Claude Code 原生 `Agent` 工具闭环，不接入跨会话总线 |

## 2. 三层架构与模块边界

### 2.1 分层隔离

```text
+-----------------------------------------------------------------------------+
| 第 3 层：研究治理与 Git 状态层（完全不变）                                  |
| 7 角色 · brief/report/review · Git 分支与 PR · check.py · 核心守卫钩子      |
+-----------------------------------------------------------------------------+
                                      |
                                      v
+-----------------------------------------------------------------------------+
| 第 2 层：调度与生命周期策略层（由 Coordinator 独占调度权）                  |
| 按需拉起角色 · 健康/上下文轮换 · 并行配对子会话 · D-73 路由规则             |
+-----------------------------------------------------------------------------+
                          |                       |
                          v                       v
+-------------------------------+   +-----------------------------------------+
| 第 1A 层：Desktop 适配器      |   | 第 1B 层：CLI 总线适配器                |
| （完整保留 v0.22.1 行为）     |   | • 部署侧纯标准库 .claude/team/bus.py    |
| • 内置 start_session          |   | • status.server 持久化邮局 + 看门狗     |
| • 内置 SendMessage            |   | • 执行模式（tui / headless）            |
+-------------------------------+   +-----------------------------------------+
                          |                       |
                          +-----------+-----------+
                                      v
+-----------------------------------------------------------------------------+
| 统一可视化与可观测层（对底层宿主完全无感）                                  |
| /team-dashboard · team-status/events.jsonl · 原生 .jsonl · broker.py        |
+-----------------------------------------------------------------------------+
```

### 2.2 模块边界

| 模块 | 运行环境 | 职责 |
|---|---|---|
| `tools/bus.py`（部署为 `.claude/team/bus.py`） | 目标项目（Python 3.12 标准库） | 面向角色的命令行接口，提供 `send`、`status` 以及仅限协调者的 `spawn`、`rotate` 与 `retire`；持守卫签发的短期票据访问本地回环 `status.server` |
| `hooks/command_guard.py` | `PreToolUse`（`Bash`） | 在 `bus.py` 执行前拦截命令，依据真实 `session_id` 从 `.git/team-roles/` 校验调用者角色，拦截非协调者的生命周期调用与 `/team-*` 注入，并写入防伪造待办票据（与 `tools/role.py` 同构） |
| `hooks/session_guard.py` 与 `hooks/mode_line.py` | `PreToolUse`、`SessionStart`、`UserPromptSubmit` | 强制活跃宿主互斥，并在 `host_mode` 为 `cli` 时向角色回合注入精简的 `[Transport: cli]` 通信指引；`desktop` 模式保持不变 |
| `status/server/bus_store.py`（新增） | 守护进程（`<installed>/.venv`） | 管理 `<git-common-dir>/team-bus/` 状态：`host.json` 活跃宿主锁、`registry.json` 逻辑槽位表、`mailbox.jsonl` 持久化投递台账、并发上限与裂变熔断器 |
| `status/server/sdk_runtime.py` | 守护进程（`<installed>/.venv`） | 抽象 CLI 执行模式（`tui` 与 `headless`），驱动异步邮箱队列消费、捕获回合异常并执行防停摆看门狗 |
| `status/server/terminal_ui.py` | 守护进程与客户端（`<installed>/.venv`） | 拉起原生交互式 `claude` CLI TUI 分屏，管理终端归属的 `tui-relay` 辅助进程，并在 iTerm2、Ghostty 1.3+ 或 `tmux` 中拆窗 |
| `status/server/native_sessions.py`（微调） | 守护进程（`<installed>/.venv`） | 将 CLI/SDK 会话标题（`rename_session`、`-n` 与 `team-status/sessions/<id>.json`）合并入 `desktop_titles()`，保证 `/team-dashboard` 跨宿主展示完全一致 |

## 3. 数据结构与命令行契约

### 3.1 活跃宿主互斥锁（`<git-common-dir>/team-bus/host.json`）

每个已部署项目在同一时刻最多只激活一种宿主模式，防止 Desktop 与 CLI 会话同时写入同一工作树或 `records` 分支：

```json
{
  "host_mode": "cli",
  "project_root": "/path/to/project",
  "server_port": 8765,
  "server_pid": 48210,
  "driver": "tui",
  "max_active_sessions": 6,
  "max_per_role": 2,
  "started_at": 1796742000.12
}
```

- 启动 `cli` 模式前会检查 `team-status/events.jsonl`，若存在处于 `working` 或 `waiting` 的 `desktop` 会话则拒绝启动；待全部 `desktop` 会话处于 `idle` 或 `ended` 时，跨阶段切入 `cli` 模式即可干净接续（或显式传入 `--switch-host`）。
- 当 `host_mode` 为 `cli` 且守护进程在线时，`hooks/session_guard.py` 与 `hooks/command_guard.py` 会拦截未注册的旧 Desktop 会话调用桌面专属跨会话工具，避免双端撞车。

### 3.2 槽位：谁持有哪个角色（`<git-common-dir>/team-bus/registry.json`）

在两种宿主上，一个任务的一个角色同一时刻只由一个会话持有。角色标记是会话自称的身份，槽位是团队认可的身份；只有两者一致时，守卫才允许角色会话编辑、提交、推送、发消息、启动写入型 worker 或交付（`tools/slots.py`、`slots.standing`）。

| 要点 | 规则 |
|---|---|
| 一个会话一个工作树 | 两个持有槽位的会话绝不处在同一工作树中，无论角色和任务是什么。若另一个会话在该工作树中持有槽位，`role.py set` 会被拒绝，即使那个会话已经结束：只有同一角色、同一任务的会话可以接管（见下）。持有角色的会话留在自己的工作树中，改做另一项任务时也一样：在别处 `role.py set` 会被拒绝 |
| 谁来写 | 状态服务器，以及每个会话的命令守卫（在看到 `role.py set` 时）。Desktop 会话无需服务器即可占用槽位。每次改动都在操作系统锁（`registry.lock`）内进行；读取不加锁，因为文件是整体替换的 |
| 状态 | `starting`、`active`、`released`（0.25.0 之前的版本写作 `retired`） |
| 启动会话 | 服务器先预留槽位，放开锁，启动会话，然后确认。启动会话期间绝不持锁：新会话自己的钩子要取这把锁。启动失败则槽位空出 |
| 轮换 | 先释放旧会话，再启动新会话，因此无论中途哪里失败，都不会有两个会话持有同一槽位 |
| 已释放的会话 | 可以读取并说明它所知道的：`git` 与 `gh` 只限读取的命令，不得安排定时提示、使用应用的终端或启动角色的工作者。标记缺失、损坏或尚未被钩子看到的会话同样如此。它不再以任何角色持有槽位：新工作使用全新会话 |
| 已结束的会话 | 仍持有槽位，因为它可能被重新打开。在同一工作树中继续的会话（例如 `/clear` 或应用重启之后）用 `role.py set` 接管槽位，已结束的会话随即被释放。协调者的槽位不可接管：`/clear` 之后，或应用被强制结束时，作者须先输入 `/team-mode release coordinator`。应用以原有编号重新打开的会话两者都不需要 |
| 手动空出角色 | 协调者：`role.py release <role> <task> "why"` 或 `bus.py retire`。协调者自己的角色只能由作者空出：`/team-mode release coordinator`；`bus.py rotate` 与 `bus.py retire` 会拒绝它。在命令行模式下，随后由 `cli-start` 启动新的协调者 |
| 更换宿主 | 从 Desktop 执行 `cli-start`，以及执行 `cli-stop`，都会释放所有槽位 |
| 无法读取的注册表 | 不等于空注册表。团队会话不再为团队做任何事，团队之外的会话不受限制，也没有任何程序覆盖它。`/team-mode release all` 把它另存并新建一份，在此之前设置过角色的会话都不再被接纳 |

角色之间按逻辑角色、槽位或任务号寻址，不再传递 Desktop 私有的 `local_<id>` 标识：

```json
{
  "slots": {
    "coordinator": {
      "slot": "coordinator",
      "role": "coordinator",
      "session_id": "78b2f1e6-b0bf-4c8d-a212-24dd4bc4c625",
      "task": "records",
      "worktree": "/path/to/project/.claude/worktrees/coordinator-records",
      "title": "coordinator · records",
      "host": "cli",
      "status": "active",
      "turns": 14,
      "created_at": 1796742010.0
    },
    "developer": {
      "slot": "developer",
      "role": "developer",
      "session_id": "c95fc988-8b6d-4378-b8c4-bc3b77c567c4",
      "task": "S1-T2",
      "worktree": "/path/to/project/.claude/worktrees/developer-s1-t2",
      "title": "developer · S1-T2",
      "status": "active",
      "turns": 3,
      "host": "cli",
      "created_at": 1796742100.0
    }
  },
  "released": {
    "5b0c...": {"slot": "developer", "role": "developer", "task": "S1-T2", "at": 1796742090.0, "reason": "rotated: compaction"}
  }
}
```

| 解析优先级 | 目标参数 | 路由规则 |
|---|---|---|
| 1 | 显式槽位名（`--to reviewer-2` 或 `--to coordinator`） | 精确投递到该命名活跃槽位 |
| 2 | 角色名加任务号（`--to reviewer --task <任务号>`，未显式传入时从调用者标记推断） | 优先匹配绑定 `<任务号>` 的活跃 `<角色>` 槽位，否则回退到该角色的默认主槽位 |
| 3 | 目标无活跃槽位 | 返回退出码 `2` 并明确提示先由协调者执行 `spawn`，绝不静默丢信 |

### 3.3 角色侧命令行契约（`.claude/team/bus.py`）

```text
# 作者入口命令（`team-status`，经 `uv sync` 可编辑安装）：启动（默认 `tui` 或 `--headless`）或释放 CLI 宿主模式
team-status cli-start <project> [--prompt "<pointer>"] [--split [auto|ghostty|iterm|tmux|none]] [--no-split] [--headless] [--switch-host]
team-status cli-stop <project>
team-status resume <slot> [--project <folder>]

# 任意已注册角色：向搭档会话发送仅含文件指针的信令
python3 .claude/team/bus.py send --to <role_or_slot> [--task <task_id>] --message "<pointer>"

# 任意已注册角色：查看当前活跃槽位与排队信令
python3 .claude/team/bus.py status

# 仅协调者可调（由 command_guard.py 通过真实会话标记强制校验）：
python3 .claude/team/bus.py spawn --role <role> [--slot <name>] --task <task_id> [--prompt "<pointer>"]
python3 .claude/team/bus.py rotate --slot <name> --task <task_id> --reason "<compaction|failed|stale>" [--prompt "<pointer>"]
python3 .claude/team/bus.py retire --slot <name> --reason "<task-merged|stage-closed>"
```

- **调用者身份防伪造**：在 `bus.py` 执行前，`hooks/command_guard.py` 从钩子 `stdin` 读取不可伪造的 `session_id`，校验 `.git/team-roles/` 中的角色标记并检查 `/team-*` 注入规则，随后在 `<git-common-dir>/team-bus/pending/<随机数>.json` 写入有效期 30 秒的一次性票据。
- **本地回环传输**：`bus.py` 消费该票据并携带 `bridge.secret` 鉴权调用 `POST http://127.0.0.1:<端口>/api/internal/bus/<动作>`；若后台服务未启动，则通过 `tools/installed.py` 自动拉起 `status.server`。

## 4. 持久化信令邮箱、投递状态机与看门狗

### 4.1 邮箱状态机（`<git-common-dir>/team-bus/mailbox.jsonl`）

每条信令在持久追加至 `mailbox.jsonl` 之后，`bus.py send` 才会返回退出码 `0`，彻底消除「发信即忘」：

```text
[*] -> queued（bus.py send 落盘确认）
queued -> delivering（目标槽位空闲，驱动拉起新一轮 Turn）
delivering -> delivered（回合以 Stop 或 ResultMessage 正常结束）
delivering -> retry_wait（发生 StopFailure 或进程崩溃，且 retries < 2）
retry_wait -> delivering（指数退避 5s、20s 后自动重投）
delivering -> dead_letter（重试耗尽或不可恢复错误）
dead_letter -> escalated（自动向协调者入队告警；若协调者自身失败则置入面板 waiting）
```

### 4.2 端到端交接时序

```text
1. Coordinator -> bus.py spawn --role reviewer --task S1-T2 --prompt "Contract check team/tasks/S1-T2/brief.md"
2. Daemon      -> 创建 linked worktree 与角色标记并启动审查者第 1 轮
3. Reviewer    -> 提交契约检查，调用 bus.py send --to coordinator --message "S1-T2 contract check ready"
4. Coordinator -> bus.py spawn --role developer --task S1-T2 --prompt "Build team/tasks/S1-T2/brief.md"
5. Developer   -> 实现、自检并开 PR，调用 bus.py send --to reviewer --task S1-T2 --message "report-1.md ready"
6. Reviewer    -> 推送 review-1.md (pass)，调用 bus.py send --to coordinator --message "S1-T2 passed"
7. Coordinator -> 合并并关闭任务，按策略调用 bus.py retire 或复用槽位
```

### 4.3 看门狗与防裂变护栏

| 故障场景 | 强制护栏机制 |
|---|---|
| 会话失控裂变烧穿额度 | `command_guard.py` 与 `bus_store.py` 双重限制仅 `coordinator` 可调 `spawn` 与 `rotate`；硬上限强制约束 `max_active_sessions`（默认 `6`）与 `max_per_role`（默认 `1`，获批并行任务时提至 `2`）；速率熔断器在 `10` 分钟内达到 `6` 次创建或 `60` 秒内连续 `2` 次崩溃时立即熔断并在面板置顶 `waiting` 告警 |
| 夜间静默停摆 | 守护进程每 15 秒巡检一次：若某槽位存在 `queued` 信令且目标已 `idle` 超过 `> 5` 秒（`not is_busy_externally`）立即排空投递；若活跃槽位进入 `stale`（超过 `> 15` 分钟无 `PostToolBatch` 心跳且无活跃远端启动进程），自动向 `coordinator` 发送诊断信令 |
| 人类交互与总线发信并发撞车 | 复用 `status/server/sdk_runtime.py` 中的 `is_busy_externally`（5 秒 `.jsonl` 写入守卫）：当作者正在通过原生 TUI 分屏、`claude --resume` 或 `/team-dashboard` 交互时，新到总线信令安全停留在 `queued` 队列直至人类回合结束 |
| 操作审计 | 每次 `spawn`、`rotate` 与 `retire` 均向 `<git-common-dir>/team-author/commands.jsonl` 追加审计记录，标注 `"via": "coordinator-bus"` 或 `"cli"` |

## 5. CLI 执行模式与可视化等效性

### 5.1 执行模式（`tui` 与 `headless`）

在持久化邮箱之下，`status/server/sdk_runtime.py` 定义精简的 4 方法 `SessionDriver` 接口（`start_turn`、`interrupt`、`is_running`、`close`），支持两种 CLI 执行模式（内部兼容旧名 `sdk` 作为 `headless` 别名）：

| 维度 | 模式 A：`tui`（交互多窗格默认） | 模式 B：`headless`（无窗口后台模式） |
|---|---|---|
| 底层机制 | 每个终端分屏直接运行原生交互式 `claude` CLI TUI（支持 iTerm2、Ghostty 1.3+ 或 `tmux`），`spawn` 自动拆窗，`send` 在目标空闲时自动投递 | 在 `status.server` 内无窗口后台运行，内部由 `ClaudeSDKClient`（`--output-format stream-json` 管道）驱动 |
| 终端 CLI 可观测性 | 每个分屏即 100% 原生 Claude Code CLI 界面（原生权限确认、Diff、斜杠命令补全与 `team-status resume <slot>`） | 处于 `idle` 时支持 `team-status resume <slot>` 完整原生界面；运行中通过 `/team-dashboard` 实时观察与发信 |
| `/team-dashboard` 可观测性 | 经由共享 `.jsonl` 与 `hooks/status_recorder.py` 完全同步（本地 TUI 提示零延迟绕过 `status_bridge.py`） | 实时 Token 级流式展示、远程发信与 `ApprovalBroker` 权限/`AskUserQuestion` 审批 |
| 启用策略 | 交互终端下执行 `team-status cli-start` 默认启用，提供原生多窗格 CLI 体验 | 通过 `--headless` / `--detach` 启用，或在无交互终端执行 `cli-start` 时自动选用 |

### 5.2 宿主无感的可视化层

`/team-dashboard`（`status/ui/`）无需编写任何宿主条件分支，因为所有可观测数据源在 `desktop` 与 `cli`（`tui` 与 `headless`）之间天然统一：

| 可观测通道 | 统一数据源 | 所需改动 |
|---|---|---|
| 活跃角色与并行槽位 | `status/server/build.py` 中 `roles_of` 读取 `.git/team-roles/*.json`（已支持同角色多并发会话并排展示） | 无 |
| 实时状态与活动时间线 | `hooks/status_recorder.py` -> `team-status/events.jsonl` | 无 |
| 对话历史与工具输出 | `status/server/native_sessions.py` 读取原生 `~/.claude/projects/<slug>/<uuid>.jsonl` | 后端将 CLI/SDK 会话标题合并进 `desktop_titles()` |
| 排队信令与待批事项 | `status/server/broker.py` 与 `/status.json` 中的 `queued_count` | 通过现有 `queued_count` 字段透出 `bus_store.py` 排队数 |

## 6. 已否决的替代方案

| 替代方案 | 否决原因 |
|---|---|
| 在同一次活跃运行中混跑 `desktop`（`local_<id>`）与 `sdk`（`<uuid>`）会话 | Desktop 内置 `SendMessage` 无法寻址纯 SDK 会话，SDK 会话缺少 Desktop `SendMessage` 工具，且并发写入同一 `.jsonl` 会造成状态撕裂 |
| 篡改 Desktop `app.asar` 或伪造 `local_*.json` 侧边栏文件 | 依赖未公开的 Electron 内部字段（`turnBoxMounted`、`bridgeSessionIds`），客户端升级即破坏（`docs/decision-log.md`，`D-72`） |
| 维护 Desktop 与 CLI 两套分叉的 `agents/*.md` 与 `skills/` | 提示词维护与测试面翻倍；在 `hooks/mode_line.py` 回合入口动态注入即可保持协议文件完全统一 |
| 无协调者的去中心化自由抢单池 | 违背独立审查分离与由协调者统一规划 `may_write` 路径的原则（`docs/coordination.md`） |
| 实验性 `claude --bg`（`cli-bg`）驱动与自绘 ANSI `team-status attach` 面板 | `claude --bg` 忽略 `--session-id`、遇未信任工作树卡死且回合间进程常驻；自绘 ANSI `attach` 面板与 `/team-dashboard` 重复，且体验远不如原生 `claude` CLI TUI |

## 7. 分阶段实施与验证路线图

全部开发均在分支 `feat/sdk-session-bus` 上推进，离线开发测试严格遵守 `TEAM_FORBID_LIVE_CLAUDE=1`，实机 CLI/SDK 验证仅在专用实机验证主机上通过 `scripts/verify_macmini_live.py` 与零 Token `FakeAnthropic` 服务执行。

| 里程碑 | 范围 | 验收标准 |
|---|---|---|
| 里程碑 0（驱动探针） | 在实机验证主机上运行零 Token `FakeAnthropic` 探针，实测 `claude --bg` 单轮退出语义、钩子触发与 `claude --bg --resume <会话ID>` 多轮队列续跑 | 产出实测结论，排除 `cli-bg` 并确立原生多窗格 `tui` 与 `headless` 两种模式 |
| 里程碑 1（总线核心） | 实现 `status/server/bus_store.py`（`host.json`、`registry.json`、`mailbox.jsonl`、退避重试、死信上报、并发硬上限、速率熔断器与 15 秒看门狗） | `tests/status/test_bus_store.py` 离线单测覆盖状态流转、配额拒绝、熔断触发与宿主锁冲突 |
| 里程碑 2（CLI 客户端与守卫） | 实现纯标准库 `tools/bus.py`、`deploy.py` 部署映射、`hooks/command_guard.py` 身份票据、`hooks/mode_line.py` 通信指引注入、`hooks/session_guard.py` 宿主拦截及 `native_sessions.py` 标题合并 | `tests/tools/test_bus_cli.py`、`tests/hooks/test_bus_guard.py` 与 `tests/status/test_native_sessions.py` 通过，且既有 `tests/` 零回归 |
| 里程碑 3（CLI 入口与协议解耦） | 新增 CLI 一键启动命令（`status.server cli-start <项目>`），将 `agents/*.md` 与 `skills/team-coordinate/` 中写死的 Desktop 表述平滑解耦为宿主无关表述，完整保留 `desktop` 模式原行为 | `tests/repo/`、`tests/roles/` 与 `tests/skills/` 100% 通过 |
| 里程碑 4（端到端实机验收） | 扩展 `scripts/verify_macmini_live.py`，跑通 `FakeAnthropic` 全链路多智能体交接（`Coordinator -> Spawn Reviewer & Developer -> Handover -> Review Pass -> Retire`）及一次有界真实模型冒烟验证 | 端到端闭环通过，且 `claude --resume` 与 `/team-dashboard` 双端展示完全一致 |

## 8. 已定策略默认值

以下两项第 2 层调度策略默认值已由作者在 `#133` 中敲定，不改变第 1 层总线契约：

| 事项 | 已定默认值 | 未采用的备选方案 |
|---|---|---|
| `P-1`：`cli` 模式默认会话生命周期粒度 | **按阶段角色常驻 + 自动健康轮换 + 并行按需配对**：阶段内首次需要某角色时懒启动 1 个常驻会话，遇异常/停滞/上下文压缩阈值自动 `rotate`，仅在并行任务时按需 `spawn`/`retire` 配对子会话（`developer-2`、`reviewer-2`） | **纯任务级瞬态会话**：仅 `coordinator` 常驻；每个任务均拉起全新的任务专属 `owner` 与 `reviewer`，合并即 `retire` |
| `P-2`：`cli` 模式多任务并发派发触发方式 | **协调者显式校验并发**：由协调者确认 `may_write` 路径无交集且未超 `max_active_sessions` 后显式并发派发，保持现有看板结构不变 | **看板 `Waits on` 依赖队列**：在看板增加显式依赖列，由运行时在上限内自动派发就绪且写目录不冲突的任务 |
