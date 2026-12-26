# 部署

> **版本 2.0，2026 年 12 月 26 日。由作者下令（D-80）。由 Claude 起草（AI-drafted）。**
> 相对 1.15 的变化：项目不再持有团队的任何文件。团队是一个插件（`docs/plugin.md`），此处原先关于项目中副本、锁文件、`CLAUDE.md` 中文本块、工作流和 `/team-deploy` 的内容随之删除。版本 1.15 见本仓库的标签 `v0.27.1`。
> 这是针对 `docs/DESIGN_ZH.md` 中决定 6 的完整设计：如何让一个项目为团队做好准备，以及它自己持有什么。
> 第 11 节列出各项决定。
> 英文版为 `docs/deployment.md`，两者逐节、逐表对应。

## 1. 部署做什么

团队在本仓库中定义，并作为 Claude Code 的插件发布。一个发布在一台计算机上安装一次，会话从那里加载它。项目持有属于它自己的内容：它的记录、它的映射，以及它在 GitHub 上的检查。一个脚本 `tools/deploy.py` 写出这些文件中缺少的部分，把项目放到某个发布上，并说明项目的状况。它绝不把团队的代码文件写进项目。

## 2. 一个发布包含什么

本仓库在该发布标签处的内容：

```
.claude-plugin/  plugin.json
agents/        coordinator.md  developer.md  experimenter.md  reviewer.md
               mathematician.md  librarian.md  analyst.md
skills/        team-protocol/  team-coordinate/  team-mode/  team-approve/  team-update/
               team-worker-parallel/
               team-review-code/  team-review-runs/  team-review-results/
               team-review-math/  team-review-card/
author/skills/ team-dashboard/
hooks/         hooks.json
               write_guard.py  sealed_guard.py  command_guard.py  worker_guard.py  worker_life.py
               lessons.py  status_recorder.py  status_bridge.py  author_command.py
               autopilot_guard.py  session_guard.py  mode_line.py
bin/           eet
tools/         deploy.py  installed.py  selfupdate.py  check.py  role.py  bus.py  slots.py
               delivery.py  deliver.py  teamlib.py  authorlib.py
status/        the server and the page (docs/status.md)
templates/     project.json  board.md  delegations.md  research-plan.md
               decision-log.md  experiment-log.md  lessons.md  models.json  project-ci
VERSION        CHANGELOG.md
```

`write_guard.py` 同时承担设计中的受管文件守卫（`docs/DESIGN_ZH.md` 第 4.3 节）：两者都判断编辑操作。`teamlib.py` 存放钩子与工具共用的代码：项目映射、角色标记、路径模式和记录的头部。钩子和工具运行在 Python 3.12 或更高版本上，只使用标准库。

## 3. 什么归谁所有

| 位置 | 那里有什么 | 归谁 |
|---|---|---|
| `~/.local/share/engineering-experiment-team/versions/<version>/` | 一个发布：角色、技能、钩子、工具和服务器 | 团队的。放好之后绝不改动 |
| 项目 git 文件夹中的 `team-roles`、`team-author`、`team-status` 和 `team-bus` | 谁持有哪个角色、作者键入过什么，以及消息 | 团队的，只在这台计算机上 |
| 项目默认分支上的 `team/`、计划和日志 | 工作的记录，以及项目映射 | 项目的。各角色按映射写入 |
| `.claude/settings.json` | 项目自己的设置，其中有封存路径的拒绝规则 | 项目的 |
| `.github/workflows/project-ci.yml`、`ci/integrity.py`、`ci/integrity.json` | 项目的检查（`docs/project-ci.md`） | 项目的 |
| `.github/CODEOWNERS`，当团队有自己的账号时 | 作者是 `reserved` 下每个路径的所有者 | 项目的。由作者手工写出，并与 `reserved` 一起改动 |

## 4. 项目映射

`team/project.json` 是通用团队与具体项目相接的唯一位置。角色和钩子都读取它；角色文件从不写具体路径。

| 字段 | 含义 |
|---|---|
| `record_format` | 项目记录的形式，一个数字。一个发布只读取一种形式，只有在它改变时，更新才需要改动项目（`docs/plugin.md`，第 2 节）。没有该字段时：1 |
| `paths` | 每种记录存放在哪里：`plan`、`decision_log`、`experiment_log`、`board`、`tasks`、`changes`、`delegations`、`math`、`references`、`configs`、`runs`、`results`、`lessons`、`requests`、`archive` |
| `writes` | 每个角色可以写入的路径模式。写入守卫和审查时的检查都读取它 |
| `sealed` | 任何角色都不得读取的路径模式，例如留出数据 |
| `guarded` | 任何有角色的会话都不用 Claude Code 的编辑工具编辑的路径模式。shell 命令由合并之前的检查来约束，而不是由这个字段。作者自己的会话要编辑的内容放在 `reserved` 之下 |
| `reserved` | 按 R1 至 R6 分类的路径模式，对它们的改动只能由作者合并（任务流程第 13.2 节）。角色仍可在任务中编辑它们 |
| `github_identity` | 各代理如何登录 GitHub：`single` 为作者自己的账号，`machine` 为机器账号（任务流程第 13.4 节） |
| `author_account`、`machine_account` | GitHub 登录名。机器账号只在 `machine` 模式下使用 |
| `ci_tests` | 供 CI 使用的命令，运行那些既不需要许可证、也不需要 git 之外数据的测试。项目的工作流运行同样的命令，两处一起改动。该字段还告诉各角色由 CI 运行测试：设置了它，任务书就可以在 `Runs on` 下写 `CI`，任何人都不再手工重跑整个测试套件。它为空时，由角色自己运行测试套件 |
| `delivery` | `checks`：团队交付所等待的 GitHub 检查名称，项目测试排在第一（没有该字段时：`project-tests`、`project-integrity`；`[]`：不要求任何检查）。`since`：完整提交号；此后合并的每个任务都应由团队交付，手工合并的任务为未认证（为空时：带来 `team/project.json` 的那个提交；若项目在 0.28.0 之前持有团队的文件，则为带来 `.claude/team/delivery.py` 的那个提交，否则为把过桥状态带入 `team/deploy-lock.json` 的那个提交，即使两者都已不在） |
| `commands` | `launch`：启动运行或向计算主机发送代码的命令，只允许在检出干净、且正是固定提交的启动工作树中运行（任务流程第 10 节）。`never`：始终被拒绝的命令 |
| `compute` | 可选的远程计算配置：`host`（SSH 主机名）、`scratch`（该主机上按会话隔离的临时根目录，`HOME` 与 `TMPDIR` 置于其内）、`heavy`（除非发往 `host` 或通过 `launch` 启动否则在本地拒绝的模块或命令模式），以及 `host_tests`（`ci_tests` 跳过或未包含的测试，触及时在 `host` 上运行） |
| `default_branch` | 拉取请求合并进去的分支 |
| `remote` | 项目自己的远端，任务分支推送到这里。其他任何远端都在本机边界之外 |
| `team_repository` | GitHub 上的团队仓库，写作 `owner/name`。协调者唯一可以在其中做事的其他仓库：打开一项请求的议题 |
| `project_label` | 在团队仓库的议题中用来称呼本项目的简短标签，代替项目的仓库名 |
| `setup` | 为一个新工作树做准备的命令：它的环境以及指向数据的链接。在创建工作树时运行 |
| `code_skill` | 开发者在改动实验代码之前要加载的技能（如果项目有的话） |
| `tools` | 外部工具的路径，例如 `math-proof` 插件所在的文件夹 |
| `learning` | `on` 或 `off`：各角色是否阅读它们的经验（学习设计，第 8 节） |
| `decision_log_form` | `default`：决策日志采用团队自己的形式，`team check` 检查其中的条目。`own`：项目保留它已有的形式；这些检查不运行，`team check` 会说明这一点（决策权第 8 节）对这样的日志，它只检查已写条目的正文保持原样：标题、表格和代码块可以改变，项目可能在其中保存状态或索引（D-53） |
| `autopilot` | 自动驾驶模式下适用的内容（`docs/commands-and-modes.md`，第 4 节）。`wait`：此期间拉取请求仍等待作者的保留路径模式；R1 和 R4 始终等待。`off`：在本项目中不适用的 A2 至 A6 规则。没有该字段的映射：每条规则都适用，且没有更多路径等待。较早的条目 `merge` 不起作用 |
| `request_filing` | `auto` 或 `manual`：协调者在 `check.py --issue-body` 筛查通过后是否直接向 `team_repository` 提交已起草的请求（`auto`，省略时的默认值），或等待作者批准后再提交（`manual`，适用于指向公开团队仓库的涉密项目；维护设计第 3.5 节） |

`setup` 起草这个文件（第 7 节）。它查找项目已有的文件，填入找到的内容，无法判断的地方写上 `TODO`。由作者补全并批准。`status` 会报告每一个 `TODO` 以及每一个不存在的路径。

```json
{
  "record_format": 1,
  "paths": {
    "plan": "plan/research-plan.md",
    "decision_log": "plan/decision-log.md",
    "experiment_log": "plan/experiment-log.md",
    "board": "team/board.md",
    "tasks": "team/tasks",
    "changes": "team/changes",
    "delegations": "team/delegations.md",
    "math": "math",
    "references": "references",
    "configs": "configs",
    "runs": "runs",
    "results": "results",
    "lessons": "team/lessons",
    "requests": "team/requests",
    "archive": "archive"
  },
  "writes": {
    "coordinator": ["plan/decision-log.md", "plan/experiment-log.md", "team/board.md", "team/changes/**", "team/delegations.md", "team/lessons/**", "team/requests/**"],
    "developer": ["src/**", "tests/**"],
    "experimenter": ["configs/**"],
    "reviewer": ["tests/checks/**", "results/*/AUDIT.md"],
    "mathematician": ["math/**"],
    "librarian": ["references/**"],
    "analyst": ["results/*/NOTE.md", "results/*/analysis/**", "results/*/tables/**", "results/*/figures/**"]
  },
  "sealed": [],
  "guarded": ["team/project.json"],
  "reserved": {
    "R1": [".claude/**", ".github/**", "ci/**", "CLAUDE.md", "team/project.json", "team/models.json"],
    "R2": ["plan/research-plan.md"],
    "R3": [],
    "R4": [],
    "R5": ["data/**"],
    "R6": []
  },
  "github_identity": "single",
  "author_account": "",
  "machine_account": "",
  "ci_tests": "",
  "delivery": {"checks": ["project-tests", "project-integrity"], "since": ""},
  "commands": {"launch": [], "never": []},
  "compute": {"host": "", "scratch": "", "heavy": [], "host_tests": []},
  "default_branch": "main",
  "remote": "origin",
  "team_repository": "",
  "project_label": "",
  "setup": "",
  "code_skill": "",
  "tools": {"math_proof": ""},
  "learning": "on",
  "decision_log_form": "default",
  "autopilot": {"wait": [], "off": []},
  "request_filing": "auto"
}
```

每个角色还可以写入自己任务文件夹中的文件；这条规则内置在守卫中，无需在这里写条目。

## 5. 项目自己的文件

`setup` 在下列文件缺少时创建它们。已有的文件一个也不改动；此后除第 6 节的拒绝规则之外，团队的任何东西都不再写它们。

| 文件 | 来自 | 它是什么 |
|---|---|---|
| `team/project.json` | `templates/project.json` | 项目映射（第 4 节），为草稿 |
| `team/board.md`、`team/delegations.md` | `templates/` | 看板和委托 |
| `team/lessons/<role>.md`、`team/lessons/all.md` | `templates/lessons.md` | 每个角色的经验，以及所有角色共同的经验 |
| `team/models.json` | `templates/models.json` | 模型策略（`docs/models_ZH.md`，第 4 节） |
| `plan/research-plan.md`、`plan/decision-log.md`、`plan/experiment-log.md` | `templates/` | 计划和两份日志，位于映射所写的路径。已有它们的项目保留自己的 |
| `.github/workflows/project-ci.yml`、`ci/integrity.py`、`ci/integrity.json` | `templates/project-ci/` | 项目的检查（`docs/project-ci.md`） |
| `.claude/settings.json` | 映射的 `sealed` | 封存路径的拒绝规则（如果有封存路径，见第 6 节） |

## 6. 拒绝规则

对 `sealed` 下的每个路径，设置在 `permissions` 的列表 `deny` 中都有一条 `Read(...)` 规则。它们约束项目中 Claude Code 的每个会话，不论会话有没有团队（`docs/protection_ZH.md`，第 5 节，规则 2）。

| 封存路径 | 规则 |
|---|---|
| 项目之内，例如 `data/test/**` | 三条：在会话自己的工作树中（`./`）、在主文件夹中（用完整路径），以及在 `.claude/worktrees` 下的工作树中 |
| 项目之外，例如 `~/heldout/p1/**` 或 `/Volumes/vault/p1` | 一条，路径保持原样；完整路径以 `//` 开头 |
| 以通配符开头，或者宽到主目录或整台计算机 | 被拒绝：它没有说明要关闭哪个文件夹 |

脚本把缺少的规则加在项目自己的规则之后，文件中的其他内容一概不改：顺序不变，缩进也不变。某个路径离开 `sealed` 时，由作者取出它的规则。

## 7. 脚本

它只使用 Python 的标准库，运行在 Python 3.12 或更高版本上。每个命令都带 `--project <path>`，即一个 git 仓库的顶层文件夹。它从已安装的发布运行，由作者或由没有角色的会话运行。

| 命令 | 它做什么 | 何时拒绝 |
|---|---|---|
| `setup` | 没有映射时起草映射。创建第 5 节中缺少的文件，并加上拒绝规则。把尚未使用任何发布的项目放到它所在的发布上，并打印在每种宿主上如何启动团队的会话。映射补全之后再次运行，它会加上由此而来的内容 | 项目仍持有团队自己的文件；它要写的文件有未提交的改动；设置或映射无法读取；某个封存路径没有写明文件夹 |
| `switch` | 把项目放到 `--to <tag>` 指定的发布上（`docs/plugin.md`，第 2 节） | 该发布没有安装，或有人改动过它；有人在项目中持有角色；记录是另一种形式；项目仍持有团队自己的文件 |
| `status` | 说明所用的发布、映射中仍待填写的字段，以及映射写明却不存在的记录。缺少的拒绝规则、团队自己的文件，以及被人改动过的发布都算差异。它会注明 git 没有忽略的 `.scratch/`、`.claude/worktrees/` 或封存路径 | 项目仍持有团队自己的文件。发现差异或没有选定发布时，它以代码 2 结束 |

它先算出全部内容。只要有一项被拒绝，就什么都不写。每个文件先写到临时名称，再改名。

它绝不做的事：

| 绝不 |
|---|
| 提交、推送，或打开拉取请求 |
| 使用网络 |
| 读取数据文件夹 |
| 在创建之后改动项目的文件，它加上的拒绝规则除外 |
| 把团队的代码文件写进项目 |

## 8. 版本与更新

| 事项 | 规则 |
|---|---|
| 版本号 | 由三部分组成，写在 `VERSION` 中。措辞改动时第三部分增加。新增能力而记录保持不变时第二部分增加。记录格式或规则改变时第一部分增加（维护设计，第 6 节） |
| 项目何时更新 | 只在作者这样说的时候。协调者的新会话会用一行说明有更新的发布，依据是过去十二小时内对 GitHub 的询问；询问在会话之外进行，会话什么都不等 |
| `/team-update` 做什么 | 它把最新发布的版本安装在其他版本旁边，只在其标签位于默认分支上时才使用它，并把项目放到它上面。项目的文件一个也不改变：没有提交，也没有拉取请求。`/team-update show` 只说明有什么新内容 |
| 何时被拒绝 | 有人在项目中持有角色时，以及该发布读取另一种形式的记录时（`record_format`）。这时先在项目的一个拉取请求中把记录改成那种形式 |
| 已经打开的会话 | 继续使用它开始时的发布；一旦加载了另一个发布，它就不再改动任何东西 |
| 在项目中发现的改进 | 在本仓库中完成，取得一个版本，再通过更新回到项目。团队的任何文件都不在项目中编辑 |

## 9. 第一次部署，逐步说明

| 步骤 | 谁 | 做什么 |
|---|---|---|
| 1 | 作者 | 项目自己的计划把部署列为一个步骤 |
| 2 | 作者 | 安装发布：`tools/installed.py install <tag> --repository <owner/name>` |
| 3 | 没有角色的会话，或作者 | 在项目中创建一个分支，并在那里运行 `setup` |
| 4 | 该会话，与作者一起 | 补全 `team/project.json`：把 `plan`、`decision_log` 和 `experiment_log` 指向项目已有的文件，并按项目的规则填写 `writes`、`sealed`、`guarded`、`reserved` 和 `commands` |
| 5 | 该会话，与作者一起 | 确认项目文件夹及其 git 历史中没有留出数据，也没有凭据。在 `sealed` 下列出留出数据以后存放的位置，以及存放凭据的文件夹，不论在项目之内还是之外；项目之内的封存文件夹由 git 忽略 |
| 6 | 该会话，与作者一起 | 把项目的测试命令写进 `project-ci.yml`，并把同样的命令写进 `ci_tests` |
| 7 | 该会话 | 再运行一次 `setup`，并运行 `status`，直到它报告没有差异、没有空缺。提交，并打开一个拉取请求 |
| 8 | 作者 | 阅读映射、设置和工作流，合并，并把主文件夹更新到最新。两项检查都报告过之后，按任务流程第 13.6 节设置仓库 |
| 9 | 作者 | 启动协调者的会话，在终端中或从应用里该项目的团队环境启动（`docs/plugin.md`，第 4 和 5 节） |

仍持有团队自己文件的项目（来自 0.28.0 之前的发布）按 `docs/plugin.md` 第 7 节所说的方式迁移过来。

## 10. 如何测试

| 内容 | 位置 |
|---|---|
| `setup` 写什么、不动什么，拒绝规则，映射的草稿，以及 `status` 说什么 | `tests/deploy/test_deploy.py` |
| 并排安装的各个发布、链接、更新，以及没有任何东西自行清除或更新 | `tests/plugin/test_versions.py` |
| 仍持有团队自己文件的项目、旧分支，以及重新出现的文件 | `tests/plugin/test_old_files.py` |
| 项目的检查 | `tests/templates/test_project_ci.py` |
| 技能 `team-protocol` 的表单能通过检查，并且要求各角色运行的命令确实存在 | `tests/skills/` |

## 11. 决定

| # | 事项 | 设计 | 另一种做法 |
|---|---|---|---|
| P1 | 脚本可以在哪个分支上写入 | **已决定（2026 年 11 月 28 日）：** 任何分支，包括默认分支 | — |
| P2 | 项目何时更换版本 | **已决定（2026 年 11 月 28 日）：** 只在作者明确指示时。没有任何东西会自行更新 | — |
| P3 | 拉取请求模板 | **已决定（2026 年 11 月 28 日）：** 不在 `.github/` 下安装拉取请求模板。正文取自技能 `team-protocol` 内的模板，任务的正文由检查工具生成（`docs/task-workflow_ZH.md` 的 W6） | — |
| P4 | 项目是否持有团队的文件 | **已决定（2026 年 12 月 26 日）：** 否。团队是一个插件，它在项目中的副本以及相应的安装程序都已删除（D-80） | — |
