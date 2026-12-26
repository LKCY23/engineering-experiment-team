# 流程精简

> **草案 1.0，2026 年 12 月 6 日。本文规定源于 `project tia` 第 2 阶段复盘（`D-558`、`D-561`、`D-582`、`D-589`、`D-590`、`S2-T4`、`S2-T5`、`S2-T7` 与 `S2-T8`）的 `v0.18.3` 缺陷补丁与 `v0.19.0` 流程精简重设计。**
> 关联规范：`docs/DESIGN_ZH.md`、`docs/checking-protocol_ZH.md`、`docs/task-workflow_ZH.md`、`docs/field-hardening_ZH.md`、`docs/coordination.md`、`docs/commands-and-modes.md`、`docs/maintenance_ZH.md`、`docs/deployment_ZH.md` 与 `docs/decision-log.md`。
> 英文版是 `docs/workflow-slimming.md`，本文与它逐节、逐表对应。

## 1. 背景、实证基线与不变式

### 1.1 来自 `project tia` 的实证基线

| 来源 | 在 `project tia` 中观察到的测量数据或事件 | 对流程设计的启示 |
|---|---|---|
| `D-558` | 第 2 阶段合并 4 个任务耗时约 4.4 小时：约 930 行代码与 1,800 行测试对应约 52,000 字记录与 43 条日志（单任务从简报到合并需 2 至 3.5 小时） | 在常规与串行任务上，流程手续与传话中转占据了主要墙钟时间 |
| `S2-T4`（`D-561`） | 在写任何代码前，审查者的契约检查抓出求解器默认容差（`1e-4`）会让暴力测试放过次优解，并提前暴露求解限制的待定规则 | 契约检查在改动数值或主张的任务上确实产生回报，必须保留 |
| `S2-T5` | 实现 44 分钟、内部检查 14 分钟、报告 20 分钟、审查 24 分钟（首轮通过）；内部检查抓出三项语义缺口（安全裕度漏检、缺反向流测试、缺端到端测试），而单写 `report-1.md` 就耗时 20 分钟 | 报告必须精简；取消内部检查会把真实测试缺口移入首轮审查，因此首轮打回往返必须足够轻量 |
| `S2-T7` | 两轮内部检查连同修复耗时约 1 小时，却双双没有发现：没有任何测试能区分按相电压与按线电压计算的不平衡度限值；独立审查者在内存中替换公式后发现了这一点。当时没有任何数字出错（2026 年 12 月 26 日更正，D-81） | 能找出测试会放过什么的，是检查方法独立的跨角色审查（对照基准值、重新推导、替换公式），而非同角色的二次阅读 |
| `S2-T8`（`D-589`、`D-590`） | 零缺陷的阶段核查工作在第 4 轮撞上硬上限（`MAX_ROUNDS = 3`）被阻塞，只因简报在单任务内规划了五个移交点，迫使 PR 60 未合并关闭并搬运至 `S2-T15` | 一个任务只能有一次移交；跨多阶段的核查应拆成独立小任务，而非增加检查点判定状态 |
| `D-582` | 当 `project tia` 仍处于 `0.15.0` 时运行 `/team-deploy settings`，提前将 `review-gate`（`0.16.0`+）设为分支必过项，卡住了在途的 `0.15.0` 拉取请求 | `/team-deploy settings` 必须匹配项目默认分支当前实际安装的版本 |

### 1.2 研究依据

| 结论 | 原始出处 | 设计推论 |
|---|---|---|
| 没有外部可执行信号的自我纠错并不可靠 | Huang 等人，ICLR 2024；Kamoi 等人，TACL 2024 | 负责人的自检应依靠运行测试、`Done when` 命令、`check.py --task` 及通读 `git diff`，而非额外做纯文本挑刺 |
| 同一模型的多个副本共享盲区并偏爱熟悉表述 | Knight 与 Leveson，IEEE TSE 1986；Panickssery 等人，NeurIPS 2024；`docs/checking-protocol_ZH.md` 第 9 节 | 靠独立验证方法（基准值、重新推导）做强一层审查，优于串行跑两遍同模型评审（`inner` + `outer`） |
| 生成者在自身循环内自检后再交由单一独立黑盒评估者验收；复杂任务在开工前先对齐冲刺契约 | Anthropic，*Harness design for long-running application development*（2026）；Anthropic，*When to fold subagents into your main agent loop* | 将常规自检收回负责人本会话；对改动数值的任务保留契约检查，对不改数值的任务采用轻量审查 |
| 仅靠低层检查（能编译、测试通过）会漏掉目标级错误 | Cemri 等人，*Why Do Multi-Agent LLM Systems Fail?*（`MAST`，2025） | 只要差异可能改变数值或主张，审查者就必须对照基准值或独立推导直接核查科学目标 |
| 中央协调能抑制错误放大（`4.4x` 对比 `17.2x`），但串行链条会承受严重的交接损耗（`39%`–`70%`） | Kim 等人，*Towards a Science of Scaling Agent Systems*（2025）；`docs/coordination.md` | 保留协调者作为唯一规划者与异常/合并关口，同时去掉其在常规首轮交接中的传话中转；保留 `D-43` |
| 单一目标的小改动快速审查优于多检查点大任务 | Sadowski 等人，ICSE-SEIP 2018；Forsgren 等人，*Accelerate*（2018） | 贯彻一任务一移交，不发明新的 `checkpoint` 判定，也不调高 `MAX_ROUNDS` |

### 1.3 版本排期与不变式

| 版本 | 范围 | 规则 |
|---|---|---|
| `v0.18.3` | 独立缺陷补丁：感知项目版本的 `/team-deploy settings`（`author/skills/team-deploy/act.py`）与 `CHANGELOG.md` 的 `"manual"` 笔误修正 | 在 `v0.19.0` 之前独立先行发布；不改变任何工作流规则或记录格式 |
| `v0.19.0` | 跨 `tools/check.py`、`agents/`、`skills/` 与成对 `docs/` 的流程精简升级 | 仅在第 3.3 节所述兄弟会话直发唤醒前置验证通过后实施发布 |

| 不变式 | 要求 | 保障机制 |
|---|---|---|
| `/team-update` 零破坏升级 | 带有 `inner-<n>.md` 的历史已合并任务继续通过全项目 `check.py`（含提交顺序与答复完整性），而不带 `inner-<n>.md` 的新任务同时通过 `check.py` 与 `check.py --task` | `tools/check.py`（`protocol_problems` 与 `round_order_problems`）将 `inner-<n>.md` 作为可选记录处理 |
| 单一管线、零新增字段 | 不新增 `path: light` 头字段、不按 `kind` 豁免、不新增 `checkpoint` 判定；所有任务共用同一状态机与 `MAX_ROUNDS = 3` | `tools/teamlib.py` 中的 `VERDICTS`、`BOARD_STATES` 与 `MAX_ROUNDS` 保持不变 |
| 既有作者策略不变 | `D-43`（非必要不并行）、`R1`/`R4` 与 `sealed` 硬限制、`holder` 推送守卫以及私有仓双作业 CI 预算保持不变 | `hooks/write_guard.py`、`hooks/sealed_guard.py`、`hooks/command_guard.py` 与 `ci/team-ci.yml` 保持不变 |

## 2. 已定决策的修订与保留

本规范列出四项待作者签字确认的既有协议修订，其余治理规则全部保留：

| 事项 | 现行规则与出处 | `v0.19.0` 改后规则 |
|---|---|---|
| 每任务检查次数 | 每个任务固定三次检查：契约检查、内部检查、外部检查（`docs/checking-protocol_ZH.md` 第 9 节第 1、4 项） | 每个任务执行负责人本会话自检加审查者一次外部检查；开工前契约检查仅对改动数值或主张的任务执行，其余任务跳过 |
| 内部检查的新工作者 | 每次移交前，负责人启动同角色新工作者撰写 `inner-<n>.md`（`docs/checking-protocol_ZH.md` 第 9 节第 2 项） | 常规轮次取消：负责人在本会话自检，不启动新工作者、不写 `inner-<n>.md`；仅在第 2 次收到 `"changes requested"` 触发规则 `E1` 时启动写入工作者 |
| 协调者移交中转 | 每次移交都经过协调者，角色之间互不发消息（`docs/DESIGN_ZH.md` 第 5.4 节；`skills/team-protocol/SKILL.md` 第 2 节） | 常规提审（`Owner -> Reviewer`）与首轮打回修改（`Reviewer -> Owner`）按会话名称直接点对点发送；`pass`、第 2 轮 `E1`、第 3 轮 `blocked`、争议及第 2/3 类选择交回协调者 |
| 提前移交点 | 长任务可在同一拉取请求上设多个提前移交点并共用 3 轮上限（`docs/task-workflow_ZH.md`；`skills/team-coordinate/reference/task-flow.md` 第 3 节） | 取消：一任务一移交；依赖上游分批合并的多段工作拆成独立小任务（启动前与运行后的实验任务本就已是独立任务） |
| 并行与硬限制 | 并行工作仅在确有必要时作为例外启用（`D-43`）；最多 3 轮；`R1`/`R4`/`sealed` 仅限作者操作 | 原样保留不变 |

## 3. 改后架构与任务生命周期

### 3.1 协作拓扑

```
                       +-------------------------------------------+
                       |                作者 (Author)               |
                       |    阶段关口 · 第 3 类决策 · R1/R4/硬限制    |
                       +---------------------+---------------------+
                                             |
                                             v
+----------------------------------------------------------------------------------+
|                              协调者 Coordinator（中枢）                           |
|       拆解单次移交小任务 · 派发简报 · 记录真实决策 · 处理合并与 E1/阻塞升级        |
+-----------+----------------------------------------------------------^-----------+
            | 1. 派发简报（附审查者会话名）                             | 4. 仅在以下情况回中枢：
            |    仅在改动数值/主张时先做契约检查                        |    - verdict: pass
            v                                                          |    - 第 2 轮打回 (E1)
+-----------------------------------+     2. 直发审查请求               |    - 第 3 轮阻塞 (blocked)
|  负责人 Owner（开发/数学/实验/分析）| ------------------------------> |    - 第 2/3 类决策或争议
|  本会话内完成自检：                 |                                 +---+-----------------------+
|  pytest + Done when + check.py     | <------------------------------ |   审查者 Reviewer（单层）  |
|  逐行通读 git diff + 提交精简报告   |    3. 第 1 轮要求修改直回负责人 |  按实际 diff 决定审查深度  |
+-----------------------------------+       （直接返回，不经中转）      |  基准值重算 或 轻量通过    |
                                                                       +---------------------------+
```

### 3.2 契约检查与负责人本会话自检

1. **简报对数值与主张的一行判定**：每份 `brief.md` 用一行写明该任务是否可能改变实验数值或科学主张及其理由。若会改变，协调者先将简报草稿发给审查者完成契约检查，再派发给负责人；若不会改变（不运行方法的工具脚本、环境杂务、文档、记录或不改变输出的整理），协调者写清可执行的 `Done when` 命令后直接派发。
2. **负责人在本会话内自检**：移交前，负责人在自己的会话中运行测试套件、全部 `Done when` 命令与 `python3 .claude/team/check.py --task <id>`，逐行通读相对默认分支的 `git diff`，并提交精简版 `report-<n>.md`（仅列命令退出状态与关键摘要行、改动路径、引用的决策编号，以及第 2 轮起对前序审查意见的逐条答复）。不启动新工作者，也不写 `inner-<n>.md`。
3. **植入故障的边界（`docs/checking-protocol_ZH.md` 第 9 节第 6 项）**：故意在交付物中埋入缺陷去试探检查者能否发现的演练仍然禁止；但在测试套件内部通过在内存中替换错误公式或符号、断言另一条测试能捕获该故障的变异式单元测试完全允许且鼓励——它能以最低成本防止代码与测试同时出错，而不增加审查轮次。

### 3.3 会话名称寻址、路由表与构建前验证

`.git/team-state/roles/` 下的角色标记保存的是 Claude Code 内部会话 UUID，而非桌面应用寻址会话所用的会话名称或 `local_...` 标识。因此不引入 `role.py sessions` 命令，也不改动守卫，而是采用以下轻量寻址：

1. **传递会话名称**：由于阶段内各角色会话均由协调者启动，协调者天然掌握每个会话的应用名称（如 `reviewer-s1` 或 `developer-s1`）。协调者在向负责人派发简报的消息中附上审查者会话名，负责人在发给审查者的审查请求中附上自己的会话名。
2. **构建前验证关口**：在编码实现 `v0.19.0` 之前，先在 Claude Desktop 中实测一次角色会话能否向并非由它启动的兄弟会话直接发送消息并在空闲状态下将其唤醒。若桌面宿主按预期送达并唤醒，则按下方直达路由实施；若宿主仅允许唤醒父会话启动的子会话，则移交消息退回协调者单行透传（不写摘要、不记日志）。
3. **审查完成后的精确路由**：

| 审查结果 | 审查者发消息给谁 | 原因 |
|---|---|---|
| `verdict: pass`（且 `Not checked` 为空） | 协调者 | 由协调者开启 `--auto --squash` 合并（或将保留路径 PR 列入 `For the author`）、清理工作树、更新 `board.md` 并派发后续任务 |
| `Not checked` 非空或存在未决契约争议 | 协调者 | 只有协调者有权写入日志书面接受 `Not checked` 或裁定契约争议 |
| 第 1 轮 `verdict: changes requested` | 直接发给负责人（使用审查请求附带的负责人会话名） | 既不需要 `brief-2.md` 也不需要改看板（`check_board` 与仪表盘均直接从任务文件夹读取超前于 `board.md` 的状态），省去两次协调者中转 |
| 第 2 轮 `verdict: changes requested` | 协调者 | 触发规则 `E1`：由协调者签发带 `workers: 1`（`Parallel: rule E1`）的 `brief-2.md` 并连同结论转交负责人 |
| 第 3 轮仍未 `pass`（`blocked`）或遇第 2/3 类问题 | 协调者 | 满 3 轮上限（`MAX_ROUNDS = 3`）进入 `blocked` 诊断，或需写入决策日志及呈报作者 |

### 3.4 由差异驱动的审查深度与反膨胀日志纪律

1. **审查深度取决于实际 `git diff`，而非仅看简报标签**：无论 `brief.md` 的一行判定怎么写，审查者都先核查相对默认分支的 `git diff`。只要实际差异可能改变数值、模型行为、数据选取或科学主张（例如改动数据加载器、指标计算或求解器封装的 `code` 任务），或对 `code` 而言可能改变热点路径的开销（D-81），审查者一律对照 `reference-values.json`、公开算例或独立重算按完整深度审查；仅当差异不可能改变其中任何一项时，才执行轻量通过（契约命令、目录边界与 CI 全绿；对 `code` 则只阅读差异、CI 和报告引用的输出，不运行任何命令，D-81）。
2. **决策日志纪律**：协调者仅对可能改变数值、主张、接口或研究计划的选择，以及第 2/3 类授权与学习 `Event` 标记（`defect after pass`、`blocked`、`escalation E3`）写入决策日志。常规派单、移交、审查结论、合并以及仅改措辞的简报微调只保留在 `board.md` 与任务文件夹内。

## 4. 如何验证 `v0.19.0` 是否奏效

对照 `D-558` 的第 2 阶段基线（单任务 2 至 3.5 小时；约 930 行代码对应约 52,000 字记录），在升级后下一阶段的首批任务上评估 `v0.19.0` 的四项指标：

| 指标 | 基线（`D-558`） | 在 `v0.19.0` 下的测量方式与预期表现 |
|---|---|---|
| 从简报派发到 `pass` 的墙钟耗时 | 单任务 2 至 3.5 小时 | 读取 `.git/team-status/events.jsonl` 与 git 提交时间戳；预期在轻量与完整任务上均显著下降 |
| 单任务轮次数 | 1 至 3 轮（另含第 1 轮内部的多轮内审） | 统计 `review-<n>.md` 数量；由于审查者承接了原内部检查捕获的测试缺口，首轮 `changes requested` 初期预计会有所上升，但由首轮直达返回保持低成本 |
| 记录字数与代码变更比 | 约 930 行代码配约 52,000 字记录 | 统计每个已合并任务在 `team/tasks/<编号>/` 下的总字数及新增决策日志条目数 |
| `pass` 之后暴露的逃逸缺陷数 | 通过 `Event: defect after pass, <编号>` 追踪 | 必须保持为零或不高于基线；这项协议已有的日志指标是取消新工作者内部检查的核心安全阀 |

## 5. 分包实施计划与受影响模块清单

### 5.1 包 1：`v0.18.3` 缺陷修复补丁（独立 PR）

| 文件 | 改动内容 |
|---|---|
| `author/skills/team-deploy/act.py` | 在 `settings_differences()` 与 `settings()` 中检查 `project.installed`：仅在首次安装或 `project.installed >= 0.16.0` 时要求 `review-gate`；当 `< 0.16.0` 时仅要求 `tests` 与 `team-check`，并提示先运行 `/team-update` |
| `CHANGELOG.md` | 修正 `0.16.0` 条目将 `"request_filing": "author"` 写错的笔误，改为准确的 `"request_filing": "manual"`（与 `tools/check.py` 及 `skills/team-coordinate/reference/lessons-and-requests.md` 一致） |
| `tests/author/test_team_deploy_act.py` | 新增回归测试：验证在 `0.15.0` 项目上运行 `/team-deploy settings` 不要求 `review-gate`，而在 `>= 0.16.0` 项目上要求全部三项检查 |
| `VERSION`、`pyproject.toml`、`uv.lock` | 版本号从 `0.18.2` 升至 `0.18.3` |

### 5.2 包 2：`v0.19.0` 流程精简升级（前置验证通过后实施）

| 层级 | 文件 | 改动内容 |
|---|---|---|
| Python 检查工具 | `tools/check.py` | 在 `protocol_problems()`、`round_order_problems()` 与 `TASK_CHECKS[4]` 中将 `inner-<n>.md` 改为可选；当历史任务或 `E1` 任务存在 `inner-<n>.md` 时继续保持顺序与答复校验 |
| 角色定义文件 | `agents/coordinator.md`、`agents/reviewer.md`、`agents/developer.md`、`agents/mathematician.md`、`agents/experimenter.md`、`agents/analyst.md`、`agents/librarian.md` | 更新契约检查条件、负责人本会话自检、基于会话名的直达提审与首轮直回、差异驱动的审查深度、植入故障演练与变异测试区分、一任务一移交规则及反膨胀日志纪律 |
| 协议与审查技能 | `skills/team-protocol/SKILL.md`、`skills/team-protocol/reference/handover.md`、`skills/team-coordinate/SKILL.md`、`skills/team-coordinate/reference/stage-start.md`、`skills/team-coordinate/reference/task-flow.md`、`skills/team-coordinate/reference/decisions.md`、`skills/team-coordinate/reference/autopilot.md`、`skills/team-review-code/SKILL.md`、`skills/team-review-runs/SKILL.md`、`skills/team-review-results/SKILL.md`、`skills/team-review-math/SKILL.md`、`skills/team-review-card/SKILL.md` | 移除强制 `inner-<n>.md` / `check-<n>.md` 与多移交点指引；统一精简版 `report-<n>.md` 模板、首轮直达路由与差异驱动的审查清单 |
| 规范文档 | `docs/DESIGN.md`、`docs/DESIGN_ZH.md`、`docs/checking-protocol.md`、`docs/checking-protocol_ZH.md`、`docs/task-workflow.md`、`docs/task-workflow_ZH.md`、`docs/decision-log.md`（`D-73`）、`CHANGELOG.md`、`VERSION`、`pyproject.toml`、`uv.lock` | 中英文逐行同步更新正式规范文档并记录 `D-73` |
| 离线测试套件 | `tests/tools/test_check_task.py`、`tests/tools/test_check_project.py`、`tests/skills/`、`tests/repo/` | 覆盖无 `inner-<n>.md`（新任务）与含 `inner-<n>.md`（历史任务）的轮次及协议检查，并通过全部技能示例与双语文档对齐校验 |
| 项目侧清理（`project tia`） | `project tia` 中的 `CLAUDE.md`（`/team-update` 升至 `0.19.0` 后由作者操作） | 移除 `project tia` 中来自 `D-558`（PR 59）的临时轻量路径段落，避免与 `0.19.0` 正式规则重叠 |
