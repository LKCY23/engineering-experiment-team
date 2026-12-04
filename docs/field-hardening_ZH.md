# 实战加固

> **草案 1.0，2026 年 12 月 5 日。本文规定 `v0.16.0` 实战加固版本的设计与实施，覆盖首个真实研究项目（运行于 `v0.15.0` 的 `project tia`）第 1、2 阶段暴露的全部问题（`TR-1` 至 `TR-6`、议题 `#102` 至 `#107`，以及日志条目 `D-371`、`D-462` 至 `D-464`、`D-507`、`D-511` 至 `D-512`、`D-566`、`D-573`、`D-574`）。**
> 排期在 1.0 交互式状态控制面（`docs/status.md`，顺延至 `v0.17.0`）之前，使正在运行的项目与后续控制面建立在干净稳定的协议基座之上。关联规范：`docs/DESIGN_ZH.md`、`docs/commands-and-modes.md`、`docs/task-workflow_ZH.md`、`docs/checking-protocol_ZH.md`、`docs/maintenance_ZH.md`、`docs/deployment_ZH.md` 与 `docs/decision-log.md`。
> 英文版是 `docs/field-hardening.md`，本文与它逐节、逐表对应。

## 1. 背景、版本排期与不变式

### 1.1 版本排期

| 版本 | 范围 | 分支与仓库状态 |
|---|---|---|
| `v0.15.0` | 当前 `main` 上已发布的基线版本，正在 `project tia` 中运行 | 已发布标签 `v0.15.0`；在启动 `v0.16.0` 编码前，先将 `docs/status.md` 的 1.0 草案改动保存至 `draft/status-1.0` 分支 |
| `v0.16.0` | 本实战加固规范：4 项缺陷修复（`F-1` 至 `F-4`）与 4 项流程及治理提效（`I-1` 至 `I-4`），聚为 4 个机制簇（`C1` 至 `C4`） | 基于 `main` 按议题分支实施，通过离线 `uv run pytest` 全量验证后发布，活跃项目经 `/team-update` 升级 |
| `v0.17.0` | 交互式状态控制面（`docs/status.md`，里程碑 `M1` 至 `M6`），含 Mac mini 上的 `--reach public` 真机验收 | 从 `draft/status-1.0` 变基至 `v0.16.0` 后继续开发 |

### 1.2 实战问题清单

| 编号 | 类型 | 来源 | 聚类 | 在 `project tia` 中观察到的现象 | 根因 |
|---|---|---|---|---|---|
| `F-1` | `fault` | `D-573` | `C1` | 输入 `/team-mode autopilot work until 1:00` 落入 `unread: True` 而未直接设定 `end`，且后续 `mode-reading --end` 仍未给 `caffeinate -i` 补上超时 | `tools/authorlib.py` 的 `plain_end()` 使用严格 `fullmatch` 且不接受前缀动词；`hooks/command_guard.py` 在解析出 `--end` 后从未刷新 `caffeinate` |
| `F-2` | `fault` | `#106`、`TR-4`、`D-511` 至 `D-512` | `C1` | 被 Claude Code 宿主权限弹窗拒绝的 `role.py mode-reading` 仍已改写 `mode.json`，导致后续无法重跑修正 | `hooks/command_guard.py` 在 `PreToolUse` 阶段直接执行 `call.actions`，早于宿主自身的权限判定 |
| `F-3` | `fault` | `#107`、`TR-5`、`D-566` | `C2` | 评审记录将标题写成单行 `F1 · blocks` 时解析出 0 条发现，导致逐条答复校验与 `changes requested` 静默放行 | `tools/teamlib.py` 的 `_FINDING_ID` 只匹配独占一行的 `F<n>`，且 `tools/check.py` 允许 `changes requested` 对应空 `findings()` |
| `F-4` | `fault` | `#103`、`TR-2`、`D-462` 至 `D-464` | `C3` | 审查者自持核查任务 `S1-V1` 被拒写自己的 `brief.md` 且永远无法通过 `merge_gate`，最终被迫废弃 | 协议文本承诺了 `S<阶段>-V<序号>` 任务，但 `hooks/write_guard.py` 禁止审查者写入 `OWNER_FILES` 且 `merge_gate` 禁止自审 |
| `I-1` | `improvement` | 作者复盘 `TR-4`、`TR-5` | `C4` | 非阻塞 `TR-*` 草稿滞留在各项目 `board.md` 上等作者逐条批准，未集中回流到团队仓库议题列表 | 即使 `team_repository` 为私有仓库且 `screen_issue()` 已执行机械脱敏，`check.py --request` 仍强制要求 `status: approved` |
| `I-2` | `improvement` | `#105`、`TR-6`、`D-574` | `C2` | 开发中或草稿态任务 PR 每次推送都把 `team-check` 刷成红叉，使真正的记录故障与正常的待评审状态无法区分 | `check.py --ci` 在 `ci/team-ci.yml` 中把记录校验与 `merge_gate` 混为单一退出码 |
| `I-3` | `improvement` | `#104`、`TR-3`、`D-507` | `C2` | 漏跑项目级检查、`Inner check` 格式写偏、分支落后 `main` 或 PR 的 `tests` 挂红，往往在不可撤回的 `pass` 后才暴露并报废任务（`S1-T9`、`S1-T16`） | `check.py --task <id>` 只跑八项任务检查，不跑项目级检查、`Inner check` 行格式、`default_ref()` 同步检查与 PR `tests` 状态 |
| `I-4` | `improvement` | `#102`、`TR-1`、`D-371` | `C1` | 在 `manual` 模式下，任何触及 `reserved` 路径（如常规 `R2` 配置）的 PR 即使已过审且 CI 全绿，仍每次都卡等作者手动合并 | `hooks/command_guard.py`（`check_merge`）仅在自动驾驶规则 `A3` 下放行保留路径合并，在 `manual` 模式下没有按类常驻授权 |

### 1.3 向下兼容与安全不变式

| 不变式 | 要求 | 保障机制 |
|---|---|---|
| `/team-update` 零破坏升级 | `tools/selfupdate.py` 的 `prove()` 会在活跃 `v0.15.0` 项目的现有默认分支上运行 `check.py`。历史已合并的 `F1 · blocks` 评审与历史已废弃的 `S1-V1` 目录必须继续通过全项目检查 | `tools/teamlib.py` 的兼容解析与 `TASK_ID` 保留；`tools/check.py` 仅对活跃任务启用严格格式拦截 |
| 私有仓 CI 分钟数预算 | `ci/team-ci.yml` 必须维持两个作业（`tests` 与 `team-check`），不得新增额外 Actions 作业，延续 `#66` 确立的私有仓计费纪律 | 单个 `team-check` 作业通过 `statuses: write` 上报 `review-gate` 提交状态 |
| 硬红线在任何模式下不可委托 | `NEVER_AUTOPILOT`（`R1`、`R4`）类别、`sealed` 封存路径、`autopilot.wait` 路径、`delegations` 生效变更、`manual` 模式下的 `records` 主计划变更及 `records` 阶段总结验收在任何常驻授权下都只能由作者本人合并 | `hooks/author_command.py` 与 `hooks/command_guard.py` 双重拦截 |
| 开发本机纯离线测试 | `uv run pytest` 的全部自动化测试仅在 `tmp_path` 中使用伪造 `gh` 脚本离线运行，绝不在作者的 MacBook 本机调用真实 `claude` CLI 会话 | `tests/hooks/`、`tests/tools/`、`tests/deploy/`、`tests/repo/` |

## 2. 架构聚类：问题、机制与组件映射

全部问题落入四个正交机制簇，使耦合的代码路径与状态文件只需集中设计与改造一次，避免跨簇反复拆改：

| 聚类 | 包含项 | 核心机制 | 主要代码组件 | 需同步的部件设计文档 |
|---|---|---|---|---|
| `C1`：作者指令、模式状态与常驻代办 | `F-1`、`F-2`、`I-4` | 作者意图解析 -> `.git/team-state/author/` 状态机 -> 经 `role.py` 两阶段提交 -> `check_merge` 审计与放行 | `tools/authorlib.py`、`hooks/author_command.py`、`hooks/command_guard.py`、`tools/role.py`、`hooks/mode_line.py`、`skills/team-mode/SKILL.md` | `docs/commands-and-modes.md`、`skills/team-coordinate/reference/task-flow.md`、`skills/team-coordinate/reference/autopilot.md` |
| `C2`：记录解析、交接自检与拆分 CI 门禁 | `F-3`、`I-3`、`I-2` | 记录语法解析 -> 本地 `--task` 交接与 `pass` 自检 -> 远端 `team-check` 加 `review-gate` 提交状态及分支保护 | `tools/teamlib.py`、`tools/check.py`、`ci/team-ci.yml`、`hooks/author_command.py`、`author/skills/team-deploy/act.py`、`tools/selfupdate.py` | `docs/task-workflow_ZH.md`、`docs/checking-protocol_ZH.md`、`agents/*.md`、`skills/team-review-*/SKILL.md`、`skills/team-protocol/reference/handover.md`、`skills/team-protocol/reference/pull-requests.md` |
| `C3`：角色归属边界 | `F-4` | 持有者（`OWNER_FILES`）与审查者（`REVIEW_FILES`）之间的职责分离 | `hooks/write_guard.py`、`tools/teamlib.py`、`tools/check.py`、`skills/team-coordinate/reference/stage-start.md`、`agents/reviewer.md` | `docs/DESIGN_ZH.md`、`docs/task-workflow_ZH.md` |
| `C4`：跨仓反馈回流管道 | `I-1` | 本地脱敏筛查（`screen_issue()`）-> 向 `team_repository` 受控单次 `gh issue create` | `templates/project.json`、`tools/teamlib.py`、`tools/check.py`、`hooks/command_guard.py`、`skills/team-coordinate/reference/lessons-and-requests.md` | `docs/maintenance_ZH.md`、`docs/deployment_ZH.md` |

## 3. 簇 C1：作者指令、两阶段状态提交与常驻保留路径合并

### 3.1 `F-1`：自然时间短语与 `caffeinate` 超时同步

1. **时间短语解析（`tools/authorlib.py`）**：在对 `/team-mode autopilot` 后的语句执行 `_FOR`、`_STAGE` 与 `_CLOCK` 匹配前，先剥离常见前导动作短语（如不区分大小写的 `work`、`run`、`go`、`keep going`、`continue` 以及对应的中文表达），再匹配时刻、时长或阶段边界。诸如 `work until 1:00`、`run for 4h`、`continue through stage 2` 将直接解析为 `end` 或 `last_stage`，不再落入 `unread: True`。包含额外约束（如禁做任务、关闭规则或观察项）的语句仍标记 `unread: True` 交由协调者解读。
2. **共享 `stay_awake(root, end)` 辅助函数（`tools/authorlib.py`）**：将 `caffeinate` 进程管理从 `hooks/author_command.py` 抽离到 `tools/authorlib.py`，并把活跃进程号记录在 `.git/team-state/author/caffeinate.pid`。无论 `end` 时间戳是由 `hooks/author_command.py` 在 `/team-mode autopilot` 时直接解析得到，还是稍后由 `tools/role.py mode-reading --end ...` 提交落盘，均先终止旧的已跟踪 `caffeinate` 进程，再以正整数剩余秒数启动 `caffeinate -i -t <remaining_seconds>`。切回 `manual` 时同步清理已跟踪的 `caffeinate` 进程。

### 3.2 `F-2`：`command_guard.py` 与 `role.py` 的两阶段状态提交

在 Claude Code 中，`PreToolUse` 早于宿主权限检查执行。若在 `hooks/command_guard.py` 内直接运行 `call.actions`，一旦宿主随后拒绝该 Bash 调用，就会留下不可回滚的脏状态（`TR-4`）。簇 `C1` 用两阶段提交取代 `PreToolUse` 直接落盘：

```
PreToolUse (hooks/command_guard.py)       宿主权限判定              Bash 实际执行 (tools/role.py)
-----------------------------------       ---------------------    ------------------------------
1. 校验角色、会话与参数              -->  2. 放行或拒绝        -->  3. 校验未过期的待确认信封
   写入 pending-<kind>-<sid>.json           （若拒绝则中止；          原子提交状态并调用 stay_awake()
   绝不修改 mode.json 或正式记录              mode.json 保持原样）     删除待确认文件；退出码 0
```

| 细节 | 契约 |
|---|---|
| 覆盖命令 | `role.py mode-reading`、`role.py decided` 与 `role.py approval-reading` |
| 待确认信封路径 | `.git/team-state/author/pending-<kind>-<session_id>.json`，包含 `kind`、`session`、`created`、规范化 `argv` 与校验后的 `payload` |
| 时效窗口 | `FRESH_SECONDS = 120`；`tools/role.py` 遇到过期或参数不匹配的信封时以退出码 `2` 与 `NOT_RECORDED` 拒绝 |
| 提交原子性 | `tools/role.py` 读取匹配的待确认文件，写入 `mode.json`（清除 `unread` 并在存在 `end` 时刷新 `stay_awake`）、追加 `decided` 或写入批准解读，随后删除待确认信封 |
| 拒绝安全性 | 若宿主权限弹窗拒绝该命令，`tools/role.py` 不会执行，`mode.json` 仍保持 `unread: True`，协调者可立即重发修正后的 `role.py` 命令 |

### 3.3 `I-4`：`manual` 模式下针对保留路径 PR 的常驻作者授权

1. **作者命令入口（`hooks/author_command.py`、`skills/team-mode/SKILL.md`）**：
   - `/team-mode allow-reserved <class...>` 在 `manual` 模式下授予协调者常驻权限，允许其自动合并所触及保留路径全部属于指定类别（例如 `R2`）的拉取请求。
   - `/team-mode clear-reserved [<class...>]` 撤销指定类别；不带参数时清空全部常驻保留类别。
   - 以排序后的类名列表 `allowed_reserved` 持久化于 `mode.json`，与 `manual`/`autopilot` 切换相互独立，非空时由 `hooks/mode_line.py` 在模式行回显。
2. **硬性排除边界**：`hooks/author_command.py`（作者输入 `allow-reserved` 时）与 `hooks/command_guard.py`（合并时）双端拒绝 `NEVER_AUTOPILOT`（`R1`、`R4`）中的任意类别。合并时 `check_merge` 同样继续拦截触及 `sealed` 路径、`autopilot.wait` 路径、超出提议/撤回范围的 `delegations` 改动、`records` 阶段总结验收，以及 `manual` 模式下 `records` 分支修改 `paths.plan`（`teamlib.is_the_plan`）的拉取请求。
3. **合并校验与审计（`hooks/command_guard.py`）**：在 `manual` 模式下，当 PR 触及的所有保留文件均属于 `allowed_reserved` 且未命中任何硬性排除项时，`check_merge` 放行 `gh pr merge <number> --auto --squash --match-head-commit <headRefOid>`（要求 `--match-head-commit` 严格等于 `headRefOid`），并通过 `authorlib.decided` 写入审计记录供作者事后查阅，与自动驾驶规则 `A3` 保持同等可追溯性。

## 4. 簇 C2：记录解析、交接自检与拆分 CI 合并门禁

### 4.1 `F-3`：发现项标题解析与活跃任务格式强校验

1. **兼容解析器（`tools/teamlib.py`）**：扩展 `findings(body)`，除标准独占行 `F<n>` 外，兼容识别 `F<n> · <weight>` 或 `F<n> - <weight>` 形式的单行标题（标记 `"inline_header": True`，若下方缺少独立 `Weight:` 字段则用行内权重填充 `"weight"`）。由此 `project tia` 中已合并的历史任务（`S2-T1` 至 `S2-T3`）既能被准确解析答复，又能在 `/team-update` 时顺利通过全项目 `check.py`。
2. **活跃任务严格拦截（`tools/check.py`）**：
   - 在 `task_checks` 中，若评审记录的 `verdict: changes requested` 对应的 `findings(body)` 为空，直接判定失败。
   - 在 `task_checks`（经 `--task <id>` 与 `--ci` 检查的活跃未合并任务）中，若内检或评审中存在 `inline_header` 发现项，或正文中出现以 `F<n>` 开头且同行附带多余文字、不符合 `skills/team-protocol/reference/handover.md` 第 3 节独占行规范的行，直接判定失败。

### 4.2 `I-3`：`check.py --task` 内置交接与 `pass` 前置检查

为消除反复沉淀在各项目中的防呆经验（`L-all-2`、`L-reviewer-4`）、避免在不可撤回的 `pass` 后报废任务，在 `tools/check.py` 中为 `check.py --task <id>` 增加四项检查：

| 新增项 | 检查内容 | 失败条件 |
|---|---|---|
| 项目级检查 | 与八项任务检查一并运行 `team_check(project)` | 分支上任意一项项目级记录或协议检查不通过 |
| `Inner check` 答复格式 | 逐行校验报告中 `Inner check` 字段的每一非空行 | 任意一行未以 `F<n> fixed in <commit>` 或 `F<n> open: <why>` 开头 |
| 默认分支同步性 | 执行 `git merge-base --is-ancestor <default_ref> HEAD` | 分支落后于本地最新的 `default_ref()` |
| PR `tests` 状态 | 除非传入 `--offline` 或任务分支尚无开启的 PR，否则查询 `gh pr view --json headRefOid,statusCheckRollup` | 开启 PR 的 `headRefOid` 与被检提交不一致，或其 `tests` 检查处于失败或挂起状态（忽略 `review-gate`） |

同步更新全部持有者角色文件（`agents/developer.md`、`agents/mathematician.md`、`agents/experimenter.md`、`agents/analyst.md`、`agents/librarian.md`）的交接步骤、`agents/reviewer.md` 与 `skills/team-review-*/SKILL.md` 的 `pass` 判定步骤以及 `skills/team-protocol/reference/handover.md`，要求提交报告或 `pass` 评审前必须先通过 `python3 .claude/team/check.py --task <id>`。

### 4.3 `I-2`：拆分 `team-check` 记录故障与 `review-gate` 门禁状态

1. **拆分检查语义（`tools/check.py`）**：
   - `check.py --ci` 运行 `task_checks`、`team_check` 以及**仅针对真实门禁违规的检查**（`pass` 评审之后又推送了新提交，或 `pass` 评审指定的提交不是 `HEAD^`）。当任务处于正常的待审阶段（`in progress`、`handed over`、`changes requested`）且记录全部合规时，`check.py --ci` 返回退出码 `0`，使 `team-check` 保持绿勾。
   - 新增 `check.py --review-gate`，输出 `state`（`success`、`pending` 或 `failure`）及简短 `description`：

| 拉取请求状态 | `team-check` 作业结果 | `review-gate` 提交状态 | GitHub 页面效果 |
|---|---|---|---|
| 任务 PR 待审（`in progress`、`handed over`、`changes requested`）且记录合规 | `success` | `pending`（`Waiting for a passing review on this commit`） | 平静的黄点提示；不触发红叉告警；`auto-merge` 继续被阻断 |
| 任务 PR 存在任务级或项目级记录错误 | `failure` | `pending` 或 `failure` | 红叉明确指向真实的记录错误 |
| 任务 PR 在 `pass` 后追加提交，或 `pass` 指向其他提交 | `failure` | `failure` | 红叉明确指向门禁违规 |
| 任务 PR 最新记录为指向 `HEAD^` 的 `verdict: pass` | `success` | `success` | 两项必检均绿，满足合并条件 |
| 非任务 PR（`records`、`Team: update ...` 或手工 PR） | `success`（项目检查通过时） | `success`（`No task review gate applies`） | 非任务 PR 正常合并，不被 `review-gate` 阻塞 |

2. **单作业 CI 工作流（`ci/team-ci.yml`）**：维持 `tests` 与 `team-check` 两个作业不变（遵循 `#66`）。在 `team-check` 权限中增加 `statuses: write`，并增加步骤调用 `check.py --review-gate` 后经 `gh api` 向 `repos/$GITHUB_REPOSITORY/statuses/$HEAD_SHA` 上报 `context: "review-gate"`（附加 `if: ${{ !cancelled() }}` 确保每次运行都刷新状态）。
3. **分支保护同步**：在 `hooks/author_command.py`、`author/skills/team-deploy/act.py` 与 `tools/selfupdate.py` 中统一更新 `CHECKS = ("tests", "team-check", "review-gate")`，确保新部署与旧项目 `/team-update` 均自动把 `review-gate` 写入默认分支必检项，防止升级后 `auto-merge` 绕过门禁。

## 5. 簇 C3：角色归属边界与移除审查者自持任务

针对 `#103` 采用 `TR-2` 的方案 `(b)`：

1. **协议与角色文本清理**：从 `skills/team-coordinate/reference/stage-start.md`（第 1 节第 3 步）、`agents/reviewer.md`、`docs/DESIGN_ZH.md` 与 `docs/task-workflow_ZH.md` 中移除审查者自持的 `S<阶段>-V<序号>` 任务形式。明确规定阶段独立核查统一排为普通 `S<阶段>-T<序号>` 任务，由非审查者角色（如数学家或开发者）担任持有者，并由审查者按常规合并门禁执行外审。
2. **守卫与兼容规则**：`hooks/write_guard.py` 维持 `OWNER_FILES`（非审查者持有者）与 `REVIEW_FILES`（仅审查者）的严格隔离。`tools/teamlib.py` 中的 `TASK_ID` 继续识别历史 `S<n>-V<n>` 目录名以保证已废弃任务（如 `S1-V1/dropped.md`）可读，同时 `tools/check.py` 拒绝任何未废弃的 `S<n>-V<n>` 任务目录。

## 6. 簇 C4：团队请求的脱敏自动提单

1. **项目映射开关（`templates/project.json`、`tools/teamlib.py`）**：在 `templates/project.json` 中新增可选字段 `"request_filing": "auto"`（取值为 `"auto"` 或 `"manual"`），在 `ProjectMap` 上暴露 `pmap.request_filing` 且缺省时默认为 `"auto"`。已有项目经 `/team-update` 升级后无需改写 `team/project.json` 即可自动启用；未来若 `team_repository` 公开且项目高度涉密，可设为 `"request_filing": "manual"` 恢复逐条人工批准。
2. **检查与提单规则（`tools/check.py`、`hooks/command_guard.py`）**：
   - 在 `"auto"` 模式下，`check.py --request TR-<n> --issue-body` 接受 `status: drafted`（亦兼容 `approved`），照常执行 `screen_issue()` 脱敏筛查并输出议题正文；协调者单次提单后直接把请求从 `drafted` 置为 `filed` 并记录 `issue` 编号。项目级检查 11 在 `"auto"` 下不再要求 `filed` 请求必须附带作者批准日志，而在 `"manual"` 下继续沿用原有的 `approved` 强制要求。
   - `hooks/command_guard.py`（`check_team_repository`）保持全部外部写入硬护栏不变：仅限协调者、必须经由 `check.py --request <id> --issue-body` 管道、每条 `TR-<n>` 最多一次 `gh issue create`，并拒绝在 `team_repository` 上执行评论、编辑、关闭、推送或拉取请求等其他一切写操作。
   - 同步更新 `skills/team-coordinate/reference/lessons-and-requests.md`、`docs/maintenance_ZH.md` 与 `docs/deployment_ZH.md`，明确 `"auto"` 默认行为、`"manual"` 选项以及既有的发版说明 `declined` 自动核销闭环。

## 7. 实施工作包、文档同步与测试计划

### 7.1 有序工作包

| 工作包 | 聚类与条目 | 主要改动文件 | 完成判据 |
|---|---|---|---|
| `H1` | `C3`（`F-4` / `#103`） | `skills/team-coordinate/reference/stage-start.md`、`agents/reviewer.md`、`tools/check.py` | 移除审查者自持任务说明；历史已废弃 `S1-V1` 通过 `check.py`；未废弃 `S1-V1` 报错 |
| `H2` | `C4`（`I-1`） | `templates/project.json`、`tools/teamlib.py`、`tools/check.py`、`hooks/command_guard.py`、`skills/team-coordinate/reference/lessons-and-requests.md` | 默认 `"auto"` 下经 `screen_issue()` 脱敏可直接提 `drafted` 请求；`"manual"` 仍强制 `approved`；`command_guard` 继续拦截重复或未经脱敏的写入 |
| `H3` | `C1`（`F-1`、`F-2` / `#106`、`I-4` / `#102`） | `tools/authorlib.py`、`hooks/author_command.py`、`hooks/command_guard.py`、`tools/role.py`、`hooks/mode_line.py`、`skills/team-mode/SKILL.md`、`skills/team-coordinate/reference/task-flow.md`、`skills/team-coordinate/reference/autopilot.md` | `work until 1:00` 直接解析；`mode-reading` 刷新 `caffeinate -t`；被宿主拒绝的 `role.py` 不污染 `mode.json`；`/team-mode allow-reserved R2` 在 `manual` 下带审计放行合并并拒绝 `R1`、`R4`、`sealed` 与 `records` 主计划变更 |
| `H4` | `C2`（`F-3` / `#107`、`I-3` / `#104`、`I-2` / `#105`） | `tools/teamlib.py`、`tools/check.py`、`ci/team-ci.yml`、`hooks/author_command.py`、`author/skills/team-deploy/act.py`、`tools/selfupdate.py`、`agents/*.md`、`skills/team-review-*/SKILL.md`、`skills/team-protocol/reference/handover.md`、`skills/team-protocol/reference/pull-requests.md` | 历史 `F1 · blocks` 通过项目检查，活跃非标标题与空 `changes requested` 在 `--task` 失败；`--task` 覆盖项目检查、`Inner check` 格式、`default_ref()` 同步与 PR `tests`；`--ci` 评审前保持绿勾而 `--review-gate` 输出 `pending` |
| `H5` | 发布 `v0.16.0` | `docs/DESIGN_ZH.md`、`docs/commands-and-modes.md`、`docs/task-workflow_ZH.md`、`docs/checking-protocol_ZH.md`、`docs/maintenance_ZH.md`、`docs/deployment_ZH.md`（及其英文版）、`docs/decision-log.md`、`VERSION`、`pyproject.toml`、`CHANGELOG.md` | 离线 `uv run pytest` 全量零失败通过；`tests/repo/` 全部双语对齐、链接、凭据、角色文件与版本检查通过 |

### 7.2 离线测试矩阵

| 条目 | 主要测试套件 | 关键通过与失败样例 |
|---|---|---|
| `F-1` | `tests/hooks/test_autopilot.py` | `/team-mode autopilot work until 1:00` 直接写入 `end` 且无 `unread`；`mode-reading --end` 替换无超时 `caffeinate` 进程为带 `-t` 参数 |
| `F-2` | `tests/hooks/test_autopilot.py`、`tests/hooks/test_command_guard.py` | 仅跑 `command_guard` 处理 `mode-reading`、`decided` 或 `approval-reading` 而不执行 `role.py` 时 `mode.json` 保持不变；执行 `role.py` 后提交并消费待确认文件；过期信封被拒 |
| `F-3` | `tests/tools/test_check_task.py`、`tests/tools/test_check_project.py` | 历史已合并 `F1 · blocks` 评审通过全项目 `check.py` 且校验答复；活跃评审写 `F1 · blocks` 或 `changes requested` 含 0 条发现时 `--task` 失败 |
| `F-4` | `tests/tools/test_check_project.py`、`tests/tools/test_check_task.py`、`tests/hooks/test_write_guard.py` | 已废弃 `S1-V1/dropped.md` 通过全项目 `check.py`；活跃 `S1-V1/brief.md` 失败；审查者继续被禁止写入 `OWNER_FILES` |
| `I-1` | `tests/tools/test_check_workflow.py`、`tests/hooks/test_command_guard.py` | 默认 `"auto"` 为 `drafted` 输出 `--issue-body` 并在 `filed` 后通过项目检查 11；`"manual"` 拒绝 `drafted`；`screen_issue()` 仍拦截路径、表格、链接与仓库名 |
| `I-2` | `tests/tools/test_check_workflow.py`、`tests/author/test_team_deploy_act.py`、`tests/deploy/test_real_install.py` | 待审任务 PR 在 `--ci` 返回 `0` 并在 `--review-gate` 输出 `pending`；`pass` 后追加提交在 `--ci` 返回 `2` 并在 `--review-gate` 输出 `failure`；有效 `pass` 与 `records`/部署 PR 输出 `success` |
| `I-3` | `tests/tools/test_check_task.py` | `--task` 在项目检查失败、`Inner check` 行格式错误、分支落后 `origin/main` 或伪造 `gh` 返回红/挂起 `tests` 时失败；全部满足或 `--offline` 无 PR 时通过 |
| `I-4` | `tests/hooks/test_autopilot.py`、`tests/hooks/test_command_guard.py` | `/team-mode allow-reserved R2` 允许协调者在 `manual` 模式下带 `--match-head-commit` 合并 `R2` PR 并写审计记录；`R1`、`R4`、`sealed`、`records` 主计划 PR 与未授权类别仍被拒绝；`clear-reserved` 立即撤销 |

### 7.3 `H1` 开工前已确认决策

| 编号 | 事项 | 最终决策 | 备选方案 |
|---|---|---|---|
| `H-Q1` | 作者设置常驻保留类别合并授权的入口（`I-4` / `#102`） | **已定，2026 年 12 月 5 日：**通过 `/team-mode allow-reserved <class...>` 与 `clear-reserved` 写入 `mode.json`；在 `manual` 模式下修改 `paths.plan` 的 `records` PR 仍留给作者合并 | 写入 `team/project.json` 静态字段并在会话外编辑 |
| `H-Q2` | 审查者自持任务的处理方式（`F-4` / `#103`） | **已定，2026 年 12 月 5 日：**方案 `(b)`：移除 `S<阶段>-V<序号>` 审查者自持任务，阶段独立核查作为由其他角色持有的常规 `S<阶段>-T<序号>` 任务运行 | 方案 `(a)`：为审查者自持任务专门增设特例门禁与写守卫豁免 |
