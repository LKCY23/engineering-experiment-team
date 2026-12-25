# 部署

> **版本 1.15，2026 年 12 月 5 日。已由作者接受。由 Claude 起草（AI-drafted）。**
> 相对 1.14 的变化：在部署的钩子与设置片段中新增 `status_bridge.py`（`PreToolUse` 与 `PermissionRequest`，超时 600 秒）用于看板 1.0 手动模式兜底桥接，`team-status` 与 `team-author`、`team-roles` 一同对角色会话关闭，`installed.py` 通过 `uv sync --locked` 同步 `<installed>/.venv`（第 2、6 和 8 节；`docs/status.md`，D-72）。1.14 中的变化：映射的字段 `away` 改称 `autopilot`，映射中仍是旧字段时，更新把它列入需要手工添加的字段；守卫是 `autopilot_guard.py`（第 2、4 和 6 节，D-70）。1.13 中的变化：不写入沙箱设置，更新时移除早先版本写入的设置，拒绝规则只关闭封存路径（第 4、5、6、8、9、10 节，案例 15 至 19；`docs/protection_ZH.md`，D-66）。1.12 中的变化：部署的钩子中增加了状态记录器，设置中有它的条目（第 2 和 6 节；`docs/status.md`，D-49）。1.11 中的变化：部署的文件中增加了工作者生命周期钩子和技能 `team-worker-parallel`，`status` 会注明未被 git 忽略的 `.scratch/` 或 `.claude/worktrees/`（第 2、6、7 节，D-42）；设置在项目中关闭 Claude Code 的代理团队（第 5、6、7、10 节，D-44）。1.10 中的变化：任何会话启动之前先把主文件夹更新到最新，`status` 报告有差异的主文件夹，有差异时不设定任何角色（第 7 至 9 节，D-32）。1.9 中的变化：项目之内的封存路径在主文件夹和其他工作树中同样关闭（第 6 节，D-31）。1.8 中的变化：打开沙箱时已经存在的工作树（第 8 节，D-29）。1.7 中的变化：采用 `docs/protection_ZH.md` 的沙箱：它的边界是会话自己的工作树，九条 `git` 命令在它之外运行，所有主机开放，任何命令都不在它之外重试；用例 15 至 18（D-24、D-26）。1.6 中的变化：写入守卫拒绝任何会话改动设置，与项目映射一样（D-24）。1.5 中的变化：沙箱拒绝写入 Claude Code 自己的文件夹，所以维护者从沙箱之外把每次更新带进打开着的工作树（D-20）。1.4 中的变化：不论 `write` 怎样写，沙箱都拒绝的东西，即 `.git/config` 和工作树的文件夹，以及用例 27（D-18）。1.3 中的变化：第一次部署由项目之外的会话进行；对从未提交过的部署，`update` 和 `remove` 不因其未提交的文件而被拒绝；用例 20 至 26 测试真正安装出来的项目（`docs/decision-log.md`，D-16）。1.2 中的变化：脚本还根据项目映射写出 Claude Code 的沙箱和拒绝规则，项目映射为此增加了字段 `sandbox`（`docs/decision-log.md`，D-15）；锁文件记录脚本在设置中不得不新建的东西，`status` 不因映射中的缺口改变退出代码（D-11）。1.1 中的变化：`tools/teamlib.py`、Python 3.12，以及字段 `decision_log_form`（D-1、D-2 和 D-4）。
> 这是针对 `docs/DESIGN.md` 中决定 6 的完整设计：如何把团队放进一个项目。
> 第 11 节列出各项决定。
> 英文版为 `docs/deployment.md`，两者逐节、逐表对应。

## 1. 部署做什么

团队定义在本仓库中。项目通过一份副本来使用它：一个脚本 `tools/deploy.py` 把团队的文件复制到项目里，准确记录复制了什么，之后还可以检查、更新或移除这份副本。副本会提交到项目中，因此项目的历史能显示每个结果出自团队的哪个版本。

## 2. 部署哪些内容

本仓库中的来源：

```
agents/        coordinator.md  developer.md  experimenter.md  reviewer.md
               mathematician.md  librarian.md  analyst.md
skills/        team-protocol/  team-coordinate/  team-mode/  team-approve/  team-update/
               team-worker-parallel/
               team-review-code/  team-review-runs/  team-review-results/
               team-review-math/  team-review-card/
hooks/         write_guard.py  sealed_guard.py  command_guard.py  worker_guard.py  worker_life.py
               lessons.py  status_recorder.py  status_bridge.py  author_command.py
               autopilot_guard.py  session_guard.py  mode_line.py
               hooks.json  settings-fragment.json
ci/            team-ci.yml, team-ci-check.yml, team-ci-default.yml
tools/         deploy.py  selfupdate.py  check.py  role.py  bus.py  slots.py  delivery.py  deliver.py  teamlib.py  authorlib.py  installed.py
templates/     project.json  board.md  delegations.md  research-plan.md
               decision-log.md  experiment-log.md  CLAUDE.block.md  CODEOWNERS.block  lessons.md
               models.json  project-ci
VERSION        CHANGELOG.md
bin/           eet
.claude-plugin/  plugin.json
```

`write_guard.py` 同时承担设计中的受管文件守卫（`docs/DESIGN_ZH.md` 第 4.3 节）：两者判断的都是编辑。`teamlib.py` 存放钩子和工具共用的代码：项目映射、角色标记、路径模式和记录文件头。所有被部署的东西都运行于 Python 3.12 或更高版本，只使用标准库。

## 3. 每个部分放到哪里

| 来源 | 项目中的目标位置 | 种类 |
|---|---|---|
| `agents/<role>.md` | `.claude/agents/<role>.md` | 团队的 |
| `skills/team-*/` | `.claude/skills/team-*/` | 团队的 |
| `hooks/*.py` | `.claude/hooks/team/*.py` | 团队的 |
| `ci/team-ci.yml` | `.github/workflows/team-ci.yml` | 团队的 |
| `ci/team-ci-check.yml` | `.github/workflows/team-ci-check.yml` | 团队的 |
| `ci/team-ci-default.yml` | `.github/workflows/team-ci-default.yml` | 团队的 |
| `tools/check.py`、`tools/role.py`、`tools/bus.py`、`tools/slots.py`、`tools/delivery.py`、`tools/deliver.py`、`tools/teamlib.py`、`tools/authorlib.py`、`tools/installed.py`、`VERSION` | `.claude/team/` | 团队的 |
| `hooks/settings-fragment.json` | `.claude/settings.json` 中的若干条目 | 共享 |
| `templates/CLAUDE.block.md` | `CLAUDE.md` 中一个带标记的文本块 | 共享 |
| `templates/CODEOWNERS.block` | `.github/CODEOWNERS` 中一个带标记的文本块，只在机器账号模式下 | 共享 |
| `templates/project.json` | `team/project.json` | 项目的 |
| `templates/board.md`、`templates/delegations.md` | `team/board.md`、`team/delegations.md` | 项目的 |
| `templates/lessons.md` | 每个角色的 `team/lessons/<role>.md`，以及 `team/lessons/all.md` | 项目的 |
| `templates/models.json` | `team/models.json`，即模型策略（`docs/models_ZH.md` 第 4 节） | 项目的 |
| `templates/research-plan.md`、`decision-log.md`、`experiment-log.md` | 项目映射所写明的路径 | 项目的 |
| 由脚本写出 | `team/deploy-lock.json` | 锁文件 |

文件的种类说明它的内容归谁，是团队的还是项目的。这决定了脚本以后可以对它做什么：

| 种类 | 规则 |
|---|---|
| 团队的 | 内容完全属于团队，项目里放的是一份副本。整个文件归脚本所有，任何人都不在项目中编辑它，更新时会替换它 |
| 共享 | 文件属于项目，其中有一小部分属于团队。脚本只拥有它自己的条目或它带标记的文本块，其余部分绝不触碰 |
| 项目的 | 内容完全属于项目。脚本只在文件不存在时创建一次，此后绝不更改或移除它 |

`deploy.py` 和 `selfupdate.py` 不会被复制。它们从本仓库运行，或从某个发布的已安装副本运行（第 8 节）。

## 4. 项目映射

`team/project.json` 是通用团队与具体项目相接的唯一位置。角色和钩子都读取它；角色文件从不写具体路径。

| 字段 | 含义 |
|---|---|
| `paths` | 每种记录存放在哪里：`plan`、`decision_log`、`experiment_log`、`board`、`tasks`、`changes`、`delegations`、`math`、`references`、`configs`、`runs`、`results`、`lessons`、`requests`、`archive` |
| `writes` | 每个角色可以写入的路径模式。写入守卫和审查时的检查都读取它 |
| `sealed` | 任何角色都不得读取的路径模式，例如留出数据 |
| `guarded` | 除团队的文件之外，任何会话都不用 Claude Code 的编辑工具编辑的路径模式，不论会话有没有角色。shell 命令由合并之前的检查来约束，而不是由这个字段。作者自己的会话要编辑的内容放在 `reserved` 之下 |
| `reserved` | 按 R1 至 R6 分类的路径模式，对它们的改动只能由作者合并（任务流程第 13.2 节）。角色仍可在任务中编辑它们 |
| `github_identity` | 各代理如何登录 GitHub：`single` 为作者自己的账号，`machine` 为机器账号（任务流程第 13.4 节） |
| `author_account`、`machine_account` | GitHub 登录名。机器账号只在 `machine` 模式下使用 |
| `ci_tests` | 供 CI 使用的命令，运行那些既不需要许可证、也不需要 git 之外数据的测试 |
| `config_tests` | 可选的 CI 测试命令：当拉取请求仅改动 `paths.configs` 下的非可执行文件（及非代码的记录）时替代 `ci_tests` 运行；留空则运行 `ci_tests` |
| `delivery` | `checks`：团队交付所等待的 GitHub 检查名称，项目测试排在第一（没有该字段时：`tests`、`team-check`、`review-gate`；`[]`：不要求任何检查）。`since`：完整提交号；此后合并的每个任务都应由团队交付，手工合并的任务为未认证（为空时：带来 `.claude/team/delivery.py` 的那个提交；若项目从未有过该文件，则为把过桥状态带入 `team/deploy-lock.json` 的那个提交；若项目从一开始就使用插件，则为带来 `team/project.json` 的那个提交） |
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

安装时由脚本起草这个文件。它查找项目已有的文件，填入找到的内容，无法判断的地方写上 `TODO`。由作者补全并批准。`status` 会报告每一个 `TODO` 以及每一个不存在的路径。

```json
{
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
  "guarded": ["team/project.json", "team/deploy-lock.json"],
  "reserved": {
    "R1": [".claude/**", ".github/**", "CLAUDE.md", "team/project.json", "team/models.json"],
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
  "config_tests": "",
  "delivery": {"checks": ["tests", "team-check", "review-gate"], "since": ""},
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

## 5. 锁文件

`team/deploy-lock.json` 记录一次部署。它由脚本写出，`status`、`update` 和 `remove` 都依据它工作。

| 字段 | 内容 |
|---|---|
| `team_version`、`source_tag` | 发布版本：其版本号，以及读取文件所用的标签 |
| `source_commit` | 该标签所指向的提交 |
| `deployed_on` | 日期 |
| `files` | 团队的每个文件的路径和 SHA-256 校验和 |
| `settings_entries` | 脚本添加到 `.claude/settings.json` 中的钩子条目、权限规则和设置，逐字记录。在 `created` 之下，记录它为此不得不新建的东西：这个文件本身，或文件里的某个列表，这样移除时正好把这些拿掉 |
| `claude_md_block` | 带标记文本块的校验和 |
| `bridge` | 仅见于会话以插件方式加载团队的项目：`true`。此时锁文件只列出 GitHub 检查所运行的文件，不含条目，也不含文本块（`docs/plugin.md`，第 7 节） |

```json
{
  "team_version": "0.1.0",
  "source_tag": "v0.1.0",
  "source_commit": "4f2c9e1",
  "deployed_on": "2026-12-01",
  "files": {
    ".claude/agents/developer.md": "sha256:9b1d...",
    ".claude/hooks/team/write_guard.py": "sha256:53aa..."
  },
  "settings_entries": {"hooks": ["..."], "deny": ["..."], "settings": {"autoMemoryEnabled": false}, "env": {"CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "0"}, "created": ["hooks"]},
  "claude_md_block": "sha256:c07e..."
}
```

## 6. 共享文件

**`.claude/settings.json`。** 片段中有钩子条目、权限规则、一项设置 `autoMemoryEnabled: false`（学习设计，第 9 节），以及 `env` 之下的一个变量：`CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS` 设为 `"0"`。这个变量在项目中关闭 Claude Code 的实验性代理团队：代理团队开启时，终端会话按名字启动的工作者会成为队友而不是子代理，也得不到其角色文件预加载的技能（`docs/dependencies.md`，第 70 和 71 条；D-44）。脚本把这个变量加在项目自己的变量之中，不触碰其他任何变量。其中十个钩子条目运行状态记录器：它为状态工具记下会话在做什么，而在作者没有开启该工具的项目中什么也不写（`docs/status.md`）。脚本添加其中尚不存在的每一条，并在锁文件中列出它添加了什么。更新或移除时，它只取出锁文件中列出的那些条目，别的一概不动。它绝不调整文件的顺序。如果该文件不是合法的 JSON，脚本就停下，不作任何改动。如果项目设置中已经给 `autoMemoryEnabled` 或那个变量设了另一个值，脚本同样停下，并指出它，由作者决定。钩子的命令从会话启动时所在的文件夹取得钩子；如果那个文件夹里没有，就从项目的主文件夹取得，脚本把主文件夹的路径写在 `<main folder>` 的位置：被移入项目的会话就是这样启动钩子的（`docs/protection.md` 第 7 节；D-56）。

**拒绝规则，在同一个文件里。** 对 `sealed` 之下的每条路径，脚本写出由 Claude Code 自己强制执行的 `Read(...)` 拒绝规则：它们把该路径对它自己的工具（包括 `Grep`、`Glob` 和 `Write`）以及它认得的 shell 命令关闭（`docs/protection_ZH.md`，第 5 节，规则 2）。项目之内的路径写三次：写成 `./`，即会话自己的工作树；以完整路径写出主文件夹中的位置，被 git 忽略的文件就放在那里；以及用一个模式写出 `.claude/worktrees` 之下的工作树。项目之外的封存文件夹用完整路径指明。以通配符开头、或者宽到主目录或整台计算机的模式被拒绝。这些规则记录在锁文件中，映射变化时由 `update` 重新写出；`status` 报告它们不再匹配，以及项目之内没有被 git 忽略的封存路径。对团队自己的文件不写规则：写入守卫拒绝编辑它们，其后还有检查 8。不写入沙箱设置：更新会移除 0.12.0 之前的版本写入的设置，映射的字段 `sandbox` 不起作用，`status` 会说明。项目自己的 `sandbox` 设置保持原样，`status` 指出处于开启状态的设置。没有规则管得到的：自行打开文件的脚本，以及已经进入 git 历史的文件。因此，在作者开放之前，留出数据既不放进文件夹，也不放进 git（第 9 节）。

片段的概要：

```json
{
  "autoMemoryEnabled": false,
  "env": {"CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "0"},
  "hooks": {
    "PreToolUse": [
      {"matcher": "Edit|Write|NotebookEdit", "hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/write_guard.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/write_guard.py; python3 \"$H\""}]},
      {"matcher": "Read|Bash", "hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/sealed_guard.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/sealed_guard.py; python3 \"$H\""}]},
      {"matcher": "Bash", "hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/command_guard.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/command_guard.py; python3 \"$H\""}]},
      {"matcher": "Agent|Task|TeamCreate|TeamDelete", "hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/worker_guard.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/worker_guard.py; python3 \"$H\""}]},
      {"matcher": "SubagentHandback", "hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/worker_life.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/worker_life.py; python3 \"$H\""}]},
      {"matcher": "AskUserQuestion|mcp__ccd_turn__wrap_up", "hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/autopilot_guard.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/autopilot_guard.py; python3 \"$H\""}]},
      {"matcher": "AskUserQuestion|mcp__ccd_turn__wrap_up", "hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/status_bridge.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/status_bridge.py; python3 \"$H\"", "timeout": 600}]},
      {"matcher": "SendMessage|SendToProject|CronCreate|RemoteTrigger|ScheduleWakeup|mcp__ccd_session__start_session|mcp__ccd_session__hand_off_to_session|mcp__ccd_session_mgmt__send_message|mcp__scheduled-tasks__.*|mcp__terminal__.*|mcp__computer-use__.*|mcp__Claude_Browser__.*|mcp__claude-in-chrome__.*", "hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/session_guard.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/session_guard.py; python3 \"$H\""}]}
    ],
    "SessionStart": [
      {"matcher": "resume|compact", "hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/lessons.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/lessons.py; python3 \"$H\""}]},
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/mode_line.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/mode_line.py; python3 \"$H\""}]},
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/status_recorder.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/status_recorder.py; python3 \"$H\""}]}
    ],
    "SubagentStart": [
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/lessons.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/lessons.py; python3 \"$H\""}]},
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/worker_life.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/worker_life.py; python3 \"$H\""}]},
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/status_recorder.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/status_recorder.py; python3 \"$H\"", "async": true}]}
    ],
    "SubagentStop": [
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/worker_life.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/worker_life.py; python3 \"$H\""}]},
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/status_recorder.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/status_recorder.py; python3 \"$H\"", "async": true}]}
    ],
    "UserPromptExpansion": [
      {"matcher": "team-mode|team-approve|team-worker-parallel|team-dashboard|team-update", "hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/author_command.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/author_command.py; python3 \"$H\"", "timeout": 600}]}
    ],
    "UserPromptSubmit": [
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/mode_line.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/mode_line.py; python3 \"$H\""}]},
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/status_recorder.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/status_recorder.py; python3 \"$H\"", "async": true}]}
    ],
    "PostToolBatch": [
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/status_recorder.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/status_recorder.py; python3 \"$H\"", "async": true}]}
    ],
    "PermissionRequest": [
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/autopilot_guard.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/autopilot_guard.py; python3 \"$H\""}]},
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/status_bridge.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/status_bridge.py; python3 \"$H\"", "timeout": 600}]},
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/status_recorder.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/status_recorder.py; python3 \"$H\"", "async": true}]}
    ],
    "Notification": [
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/status_recorder.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/status_recorder.py; python3 \"$H\"", "async": true}]}
    ],
    "Stop": [
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/status_recorder.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/status_recorder.py; python3 \"$H\"", "async": true}]}
    ],
    "StopFailure": [
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/status_recorder.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/status_recorder.py; python3 \"$H\"", "async": true}]}
    ],
    "SessionEnd": [
      {"hooks": [{"type": "command", "command": "H=\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/team/status_recorder.py; [ -f \"$H\" ] || H=<main folder>/.claude/hooks/team/status_recorder.py; python3 \"$H\"", "async": true}]}
    ]
  }
}
```

**`CLAUDE.md`。** 脚本在文件末尾的两行标记之间插入一个文本块；如果没有这个文件，就创建它。更新时它替换两行标记之间的文字。标记之外的文字绝不触碰。

```
<!-- engineering-experiment-team: begin (the team's block; do not edit between these lines) -->
## Engineering Experiment Team

This project is worked by the Engineering Experiment Team. Its version is in `team/deploy-lock.json`.

- Your role is the one that your brief or the author names. Its rules are in `.claude/agents/<role>.md`; read that file before you start. Without a role you are not part of the team: change nothing under `team/` and none of the deployed files.
- Where things live in this project, and who may write where: `team/project.json`.
- `role.py set` and the team's hooks give you your role's lessons. Follow them: a lesson only adds to the rules. If one seems to conflict with a rule, follow the rule and tell the Coordinator.
- How work is handed over, checked and recorded: the skill `team-protocol`.
- A role does its work in its own session. It checks its own work there before handing over, and starts a worker of its own kind for wide reading: this is the author's standing instruction. Work runs in parallel only where a task's brief turns it on.
- The files under `.claude/agents/`, `.claude/skills/team-*`, `.claude/hooks/team/` and `.claude/team/` come from the team repository. Never edit them here.
<!-- engineering-experiment-team: end -->
```

**`.github/CODEOWNERS`，只在机器账号模式下。** 脚本写入一个带标记的文本块，把 `reserved` 中的每一条路径指派给 `author_account`；如果没有这个文件，就创建它。文本块之外的文字绝不触碰。当文本块与 `reserved` 不再一致时，`status` 会报告，`update` 会重新写出它。在 `single` 模式下，脚本不写入文本块；如果已有，就移除它。

## 7. 脚本

它只使用 Python 标准库，运行于 Python 3.12 或更高版本。每条命令都带 `--project <path>`。

在任何会写入的命令之前，脚本检查三件事，有一件不满足就拒绝执行：

| # | 条件 | 原因 |
|---|---|---|
| 1 | 项目是一个 git 仓库 | 副本必须被提交 |
| 2 | 对 `install` 和 `update`：所指定的发布标签存在于本仓库中。对 `setup`、`bridge` 和 `switch`：该发布版本已安装且完整 | 前两者从 git 中该标签读取文件，绝不从工作文件夹读取，因此文件夹处于什么状态都无关紧要。其余的从已安装的发布版本取文件（`docs/plugin.md`，第 2 节） |
| 3 | 项目中脚本将要写入的文件没有未提交的改动 | 这样就不会覆盖任何未保存的内容 |

脚本不关心项目在哪个分支上，它也从不提交或推送。在默认分支受保护的项目里，会话在提交之前把这些未提交的文件转到一个新分支上，改动再通过拉取请求进入。

各条命令：

| 命令 | 做什么 | 何时拒绝 |
|---|---|---|
| `plan` | 列出它将触及的每个路径及其动作：创建、替换、合并、保留或跳过。不写入任何内容 | 从不 |
| `install` | 复制团队的文件；项目中与其中某个文件同名的文件会被替换，`plan` 会事先显示这一点。合并设置片段。插入文本块。创建项目的文件中缺少的那些，并起草项目映射。写出锁文件 | 锁文件已经存在，过桥后的锁文件也算；或者项目以插件方式加载团队 |
| `status` | 重新计算每个校验和并与锁文件比较。报告已部署版本与本仓库版本的对比、团队的文件中被手工改动或缺失的、共享文件中已经不在的团队条目，以及项目映射中的缺口。若主文件夹的锁文件与这个工作树的、或与上次获取的默认分支的不同，则加以注明；把团队的变量设成别的值的本地设置文件也加以注明；未被 git 忽略的 `.scratch/` 或 `.claude/worktrees/` 也加以注明：各角色把试验输出放在前者之中，Claude Code 在后者之中建立工作者的工作树，否则在主文件夹中运行 `git add -A` 会把它作为链接放进提交 | 从不。发现差异时以代码 2 结束。项目映射中的缺口会被列出，但不改变退出代码 |
| `update` | 替换团队的文件中每一个校验和仍与锁文件一致的。删除新版本不再包含的那些。更换共享文件中团队的条目和文本块。重写锁文件 | 团队的某个文件被手工改动过。它列出这些文件，不作任何改动。或者该发布版本跨越了主版本而没有给出 `--migrate`：此时它显示迁移说明。或者项目以插件方式加载团队（锁文件中有 `bridge`） |
| `bridge` | 把一个持有团队文件的项目转到插件方式：除 GitHub 检查所运行的文件之外，团队的文件都离开，团队的条目和文本块也离开。封存路径的拒绝规则留下，成为项目自己的规则。加上 `--show` 则什么都不写。它从已安装的发布版本运行，文件也取自那里（`docs/plugin.md`，第 7 节） | 团队的某个文件被手工改动过；设置中有锁文件未列出的团队钩子；存在锁文件未列出的其他团队文件；项目所用的版本更新，或属于另一个主版本 |
| `remove` | 删除团队的文件、共享文件中团队的条目和文本块，以及锁文件。保留项目的所有文件和每一份记录。过桥之后，若团队使用自己的账号，代码所有者文本块保留 | 团队的某个文件被手工改动过 |

`install` 和 `update` 接受 `--to <tag>`，用以指定发布版本。没有它时，取最新的发布版本。没有发布标签的提交会被拒绝。

它如何写入：它先算出所有动作。只要有一个被拒绝，就什么都不写。每个文件先写到临时文件名，然后再改名。含有 git 尚未提交的改动的文件不会被覆盖：命令被拒绝，并指出该文件。唯一的例外是从未提交过的部署：这时 `update` 和 `remove` 会重写脚本自己写下的内容，这样项目映射可以在第一次提交之前补全并生效（第 9 节）。

写入守卫拒绝项目内的任何会话改动团队的文件、项目映射和设置：设置里有团队的钩子（D-24）。所以脚本由项目之外的会话运行，项目映射也由它补全，例如团队仓库中的会话，或由作者在终端中进行。

移除会把 CI 工作流一并带走，所以 GitHub 不会在移除团队的拉取请求上运行任何检查。作者在合并它之前，先把 `tests` 和 `team-check` 从默认分支的必需检查中取下。这一点尚未在 GitHub 上验证（`docs/dependencies.md`，第 42 条）。

它绝不做的事：

| 绝不 |
|---|
| 做提交、推送，或打开拉取请求 |
| 使用网络 |
| 读取数据文件夹，或第 3 节清单之外的任何文件 |
| 在创建了项目的某个文件之后再去改动它 |
| 往已有的项目映射里填入新字段。它把该字段报告出来，由作者添加 |

## 8. 版本与更新

| 要点 | 规则 |
|---|---|
| 版本号 | 三段，写在 `VERSION` 中。第三段在措辞改动时递增。第二段在新增一项不影响记录的能力时递增。第一段在某种记录格式或某条规则改变时递增；这样的发布版本附带一份迁移说明 `migrations/<from>-to-<to>.md`（维护设计第 6 节） |
| 一次部署写明什么 | 发布标签、其版本号及其提交，记在锁文件中 |
| 项目何时更新 | 只在作者发话时。没有任何东西会自行更新：作者在项目的任一会话中键入 `/team-update`。新会话会用一行说明已有更新的版本，依据是最近十二小时内向 GitHub 的询问；询问在会话之外进行，会话不等待 |
| `/team-update` 做什么 | 项目的钩子像软件包管理器那样，从 GitHub 取来最新发布的版本，放进这台电脑上的已安装副本 `~/.local/share/engineering-experiment-team`；只有当其标签位于默认分支上、且没有人改动过该副本时才使用它。其余的由新版本自己的 `selfupdate.py` 完成：在项目文件夹之外、自己的分支上的一个工作树，`deploy.py update`，各项检查，拉取请求，在 GitHub 的检查通过后合并恰好那一个提交，并在后台更新主文件夹。键入的命令就是作者的同意。在检查不通过、映射需要作者、或发布改变记录格式（`/team-update migrate`）时，它在拉取请求之前停下。`/team-update show` 只说明有什么新内容（D-63） |
| 什么需要团队的开发文件夹 | 项目及其作者所用的东西都不需要。状态页面连同构建好的页面，以及 `/team-deploy`，都来自已安装副本；作者的两个个人命令是指向它的链接 |
| 谁批准 | 作者。团队自己的规则属于决策权中的硬性界限，因此安装或更新只在作者发话时进行。在默认分支受保护的项目里，它通过由作者合并的拉取请求进入 |
| 每次更新之后 | 会话保持它启动时看到的设置：由应用创建工作树的，是主文件夹的设置；工作树已经存在的，是它的工作树的设置。因此，在合并之后、任何会话启动之前，作者把主文件夹更新到默认分支的最新状态（在那里运行 `git pull --ff-only`），每个已经存在的工作树，包括协调者的，合并默认分支。然后重启应用，或启动新的会话。否则会话会按较旧的规则运行，在更新到 0.12.0 之后则仍带着之前版本的沙箱。只要主文件夹和某个工作树中的团队内容不同，在那里执行 `role.py set` 就会被拒绝 |
| 每次更新之后，每个未关闭的任务分支 | GitHub 按被推送的分支所持有的工作流文件来运行一次推送。更新之前切出的任务分支仍持有较旧的工作流文件，向它推送时运行的就是那些文件，不论默认分支此时持有什么。因此，每个未关闭的任务分支在下一次推送之前先并入新的默认分支（`git fetch origin`，然后 `git merge origin/<默认分支>`）；有工作树的分支，上一行的合并就是这一步。在此之前，较旧的工作流仍可能以必需检查的名称报告结果 |
| 位于新位置的文件 | 更新的拉取请求由已经安装的检查工具来判断，因此一次发布只在前一次发布已认作团队所有的位置部署文件。新的位置由一次发布先让工具认识，由之后的发布使用。有一项测试比较两者（D-55） |
| 在项目中发现的改进 | 在本仓库中修改，获得一个版本号，再通过 `update` 回到项目。已部署的文件绝不就地编辑 |

## 9. 第一次部署：逐步说明

| 步骤 | 由谁 | 做什么 |
|---|---|---|
| 1 | 作者 | 项目自己的计划把这次部署写成一个步骤 |
| 2 | 项目之外、团队仓库中的一个会话 | 在默认分支受保护的项目里，在项目的文件夹中为这次部署创建一个分支 |
| 3 | 该会话 | 运行 `plan` 并展示清单 |
| 4 | 该会话 | 运行 `install` |
| 5 | 该会话，与作者一起 | 补全 `team/project.json`：把 `plan`、`decision_log` 和 `experiment_log` 指向项目已有的文件，并根据项目的规则填写 `writes`、`sealed`、`guarded` 和 `commands`。团队安装之后，项目内的任何会话都不得编辑这个文件 |
| 6 | 该会话，与作者一起 | 列出项目自动记忆文件夹中的笔记。作者把仍然有效的笔记移入 `CLAUDE.md`，或移入作者自己的用户级指令，然后合并才关闭自动记忆 |
| 7 | 该会话，与作者一起 | 确认项目的文件夹和它的 git 历史中都没有留出数据，也没有凭据。把留出数据日后所在的位置，以及存放凭据的文件夹（无论在项目之内还是之外），列在 `sealed` 之下；项目之内的封存文件夹由 git 忽略。|
| 8 | 该会话 | 运行 `status`。当它报告拒绝规则与项目映射不再一致时，运行 `update`（第一次提交之前允许这样做），再运行 `status`，直到它报告没有差异、也没有 `TODO` |
| 9 | 该会话 | 提交，并打开标题以 "Team: " 开头的拉取请求 |
| 10 | 作者 | 阅读项目映射和设置条目，合并，把主文件夹更新到默认分支的最新状态（第 8 节），并完成任务流程第 13.6 节的仓库设置 |
| 11 | 作者 | 启动协调者的会话 |

已有计划和日志的项目保留它们。脚本只在项目映射所写路径尚不存在的地方创建模板。

**作者的命令。** 以上各步是一条命令，作者可以在任何一个 Claude Code 会话中输入它，在项目本身之中或在其他任何地方：

```
/team-deploy [release | what to change in the map | merge | settings] ["<project folder>"]
```

它查看项目的状况，在主文件夹之外、团队仓库的 `.scratch/deploy` 中的一个项目工作树里准备安装或更新，运行检查，并打开拉取请求。作者用 `/team-deploy merge` 或在 GitHub 上合并它；随后主文件夹自动更新到最新，列出落后的工作树，并把项目接入状态页面。会话的 shell 在项目中不能做的步骤，由该命令自带的一个钩子完成（`author/skills/team-deploy/act.py`；D-62）：作者输入命令时 Claude Code 登记它，它只做六个固定的步骤。只有作者自己键入的那一行这样说了，它才合并或设置仓库。它不移动任何数据。只有会话不在项目中时才需要写出文件夹。它的文件在 `author/skills/team-deploy/`；这些文件属于作者，任何项目都不会得到它们。作者只需安装一次，在个人技能文件夹中建一个链接：

```
ln -s <team repository>/author/skills/team-deploy ~/.claude/skills/team-deploy
```

## 10. 脚本如何测试

测试在一个小型样例项目上运行，每个用例都重新构建该项目。用例 20 至 27 从 `install` 自己写出的项目出发，并运行该项目中的钩子和工具副本。

| # | 用例 | 预期 |
|---|---|---|
| 1 | 在空项目中 `install` | 第 3 节的每个文件都存在，`status` 报告没有差异 |
| 2 | 第二次 `install` | 被拒绝；没有任何变化 |
| 3 | 在 `CLAUDE.md` 和 `.claude/settings.json` 已有其他内容的项目中 `install` | 在文本块和新增条目之外，这些内容逐字节保持不变 |
| 4 | 手工改动团队的一个文件，然后 `status` | 该文件被点名，退出代码为 2 |
| 5 | 同上，然后 `update` | 被拒绝；没有任何变化 |
| 6 | `update` 到一个去掉一个文件、新增一个文件的版本 | 被去掉的文件不见了，新文件存在，锁文件与之相符 |
| 7 | `remove` | 团队的文件、条目和文本块一个都没有留下；项目的所有文件和每一份记录都未被触碰 |
| 8 | 在原本就有设置的项目中先 `install` 再 `remove` | 设置文件与安装之前的状态相同 |
| 9 | `install` 或 `update` 指定了不存在的标签，或指定了没有发布标签的提交 | 被拒绝 |
| 10 | 更新中途发生拒绝 | 没有任何文件被改动 |
| 11 | 以 `github_identity` 为 `single` 运行 `install`，再改为 `machine` 并运行 `update` | CODEOWNERS 文本块在 `single` 模式下不存在，在 `machine` 模式下存在，并与 `reserved` 一致 |
| 12 | 团队仓库的工作文件夹有未提交改动时运行 `update` | 部署的是该标签的文件，不受文件夹影响 |
| 13 | `update` 到一个跨越主版本的发布版本，先不带、再带 `--migrate` | 先被拒绝，并显示迁移说明；然后完成，锁文件与之相符 |
| 14 | 项目设置中已把 `autoMemoryEnabled` 设为 `true`，或已把变量 `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS` 设为 `"1"` 时运行 `install` | 被拒绝；指出这项设置，不作任何改动 |
| 15 | 用模板的映射运行 `install` | 设置中没有沙箱，也没有拒绝规则；部署的文件中没有一个提到沙箱 |
| 16 | 同上，且 `sealed` 之下有路径 | 每条封存路径都由拒绝规则关闭读取：项目之内的路径，在会话自己的工作树、主文件夹和其他工作树中都关闭，脚本在工作树上运行时也一样；项目之外的文件夹用完整路径。以通配符开头、或者宽到主目录或整台计算机的封存模式被拒绝 |
| 17 | 改动映射中的 `sealed`，或从设置中取出一条拒绝规则，然后运行 `status` 和 `update`；以及一条没有被 git 忽略的封存路径 | `status` 报告规则不再匹配，并以代码 2 结束；`update` 重新写出它们。`status` 指出没有被 git 忽略的封存路径。若主文件夹的锁文件不是这个工作树的、或不是默认分支的，它加以注明，代码为 0 |
| 18 | 对一个设置和锁文件中有早先版本的沙箱和 `Edit` 规则的项目运行 `update`；以及带有旧字段 `sandbox` 的映射 | 沙箱和 `Edit` 规则消失，`Read` 规则保留，映射保留它的字段，该字段不起作用；`status` 加以注明 |
| 19 | 项目的设置里有它自己的 `sandbox` 设置和拒绝规则时运行 `install` | 它们保持原样，排在团队的规则之前，运行 `remove` 之后也一样；`status` 指出处于开启状态的沙箱 |
| 20 | 其他测试手工构建的项目，与真正的安装相比 | 团队的文件相同，路径逐一相同，内容逐字节相同 |
| 21 | 第一次部署的拉取请求：`install` 创建了计划和日志的情形，以及项目自己已有它们的情形 | `check.py --ci` 两者都通过。对默认分支已有的日志的改动被拒绝 |
| 22 | `install`，然后在项目映射中填写 `sealed`，然后运行 `status`、`update` 和 `status`，其间不作任何提交 | `status` 要求运行 `update`，`update` 得以运行，随后 `status` 报告没有差异。`remove` 同样可以运行。提交之后，未提交的改动会再次使更新被拒绝 |
| 23 | 一次更新的拉取请求，以及一次移除的拉取请求 | `check.py --ci` 两者都通过；移除时使用默认分支上的工具。锁文件被手工删除而团队的文件仍在时，检查 8 不通过 |
| 24 | 一项任务，其任务书、内部检查、报告和审查意见就是技能 `team-protocol` 中的表单 | 任务的 8 项检查、项目的 11 项检查和离开检查都通过 |
| 25 | 在 Python 可以写出编译文件的环境中运行每一个已部署的钩子和工具 | 项目中不出现 `__pycache__` |
| 26 | 已安装的角色文件、技能和工作流给 `check.py` 的每一个选项 | 工具都具有 |
| 27 | 已安装的角色文件和技能给角色的每一条 `git push`、`git pull`，以及从 `origin/...` 创建分支的 `git switch -c` | 每一条都写明远程仓库和分支，没有一条使用 `-u`，从 `origin/...` 创建的分支加上 `--no-track` |

## 11. 决定

| # | 事项 | 设计 | 另一种做法 |
|---|---|---|---|
| P1 | 脚本可以在哪个分支上写入 | **已决定（2026 年 11 月 28 日）：** 任何分支，包括默认分支 | — |
| P2 | 项目何时更换版本 | **已决定（2026 年 11 月 28 日）：** 只在作者明确指示时。没有任何东西会自行更新 | — |
| P3 | 拉取请求模板 | **已决定（2026 年 11 月 28 日）：** 不在 `.github/` 下安装拉取请求模板。正文取自技能 `team-protocol` 内的模板，任务的正文由检查工具生成（`docs/task-workflow_ZH.md` 的 W6） | — |
