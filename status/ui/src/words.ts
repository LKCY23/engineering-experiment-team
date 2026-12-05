// Every word the page itself says, in both languages. `zh` has the type of `en`, so a word that one of them lacks does
// not build. What the team wrote (titles, messages, branch names, the labels of projects) is shown as it was written.
// The Chinese terms are those of the team's own documents (docs/DESIGN_ZH.md, Sections 3 and 5).
import type { Asks, CheckState, Happening, PairRouteKind, Reach, ReservedClass, SessionState, Task, Waiting, WaitingKind } from './model'

export type Language = 'en' | 'zh'
export const LANGUAGES: Language[] = ['en', 'zh']
/** Each language by its own name, for the switch. */
export const LANGUAGE_NAME: Record<Language, string> = { en: 'English', zh: '中文' }
/** The language for the page's `lang` and for times of day. */
export const LOCALE: Record<Language, string> = { en: 'en', zh: 'zh-CN' }

type Named = Record<string, string>
const named = (names: Named, name: string) => names[name.toLowerCase()] ?? name
const plural = (count: number, one: string, many: string) => `${count} ${count === 1 ? one : many}`

const EN_KIND: Named = { code: 'Code', runs: 'Runs', results: 'Results', mathematics: 'Mathematics', card: 'Card' }
const ZH_ROLE: Named = {
  coordinator: '协调者', developer: '开发者', experimenter: '实验员', reviewer: '审查者', mathematician: '数学家', librarian: '文献管理员', analyst: '分析师',
}
const ZH_KIND: Named = { code: '代码', runs: '运行', results: '结果', mathematics: '数学', card: '方法卡片' }
const ZH_STATE: Named = {
  proposed: '已提出', approved: '已批准', 'in progress': '进行中', 'handed over': '已交接', 'in review': '审查中', 'changes requested': '要求修改',
  passed: '通过', merged: '已合并', closed: '已关闭', blocked: '受阻', dropped: '放弃',
}
const capital = (text: string) => (text ? text[0].toUpperCase() + text.slice(1) : text)

const en = {
  // the frame
  title: 'Team status', inbox: 'Inbox', allProjects: 'All projects', projects: 'Projects', noneYet: 'None yet.', main: 'Main',
  board: 'Board', roles: 'Roles', activity: 'Activity', viewsOfProject: 'Views of the project', switchProject: 'Switch project',
  searchAndJump: 'Search and jump', jumpTo: 'Jump to', jumpHint: 'Find a project, a role or a task', jumpPlaceholder: 'Jump to a project, a role or a task',
  nothingByThatName: 'Nothing by that name.', goTo: 'Go to', settings: 'Settings', toLight: 'Switch to light', toDark: 'Switch to dark', close: 'Close',
  needYou: (count: number) => `${count} need you`,
  asking: 'Asking the server…', noAnswer: 'No answer', noAnswerSince: (time: string) => `No answer since ${time}`,
  live: (seconds: number) => `Live · ${seconds}s ago`,
  downSince: (time: string) => `The status server has not answered since ${time}.`, down: 'The status server does not answer.',
  fromThen: 'What you see is from then.', checkServer: 'Check that your computer is awake and that the server is still running.',
  problem: {
    refused: 'The server refused this page: open it again with the address the server printed.',
    answered: (code: string) => `The server answered ${code}.`,
    form: (version: string) => `The server sent a status record in a form this page does not know (version ${version}).`,
  },
  sample: 'Sample data', sampleWhen: 'Sample data: show the page when',
  samples: {
    normal: 'Work is going on',
    review: 'Autopilot & high-risk review',
    readonly: 'LAN read-only mode',
    unpaired: 'Device not paired yet',
    quiet: 'Nothing needs you',
    down: 'The server does not answer',
    none: 'No project is on the list',
  },

  // reach and write gate
  reachLabel: { local: 'Local', lan: 'LAN', public: 'Remote' } as Record<Reach, string>,
  readOnlyBadge: 'LAN · Read-only',
  readOnlyBanner: 'Connected over local network in read-only mode. Write actions are disabled; use local, remote, or restart with write access enabled.',

  // times
  now: 'now', short: (minutes: number) => minutes < 60 ? `${minutes}m` : minutes < 1440 ? `${Math.floor(minutes / 60)}h` : `${Math.floor(minutes / 1440)}d`,
  justNow: 'just now', before: (span: string) => `${span} ago`,

  // what records and sessions are called
  role: (name: string) => capital(name), kind: (name: string) => EN_KIND[name.toLowerCase()] ?? capital(name), taskState: (name: string) => capital(name),
  sessionState: { working: 'Working', waiting: 'Needs you', idle: 'Idle', ended: 'Ended', stale: 'No sign', failed: 'Failed' } as Record<SessionState, string>,
  waitingKind: { merge: 'Merge', approve: 'Approve', answer: 'Answer', decide: 'Decide' } as Record<WaitingKind, string>,
  steps: ['Proposed', 'Approved', 'In work', 'In review', 'Merged'], columns: ['Not started', 'In work', 'In review', 'Done'],
  stepOf: (state: string, step: number, all: number) => `${state}: step ${step} of ${all}`,
  checks: { passing: 'Checks passing', failing: 'Checks failing', running: 'Checks running' } as Record<NonNullable<Task['checks']>, string>,
  checkState: { passing: 'Passed', failing: 'Failed', running: 'Running', pending: 'Pending' } as Record<CheckState, string>,
  holder: { owner: 'the owner', reviewer: 'the reviewer' } as Record<NonNullable<Task['holder']>, string>,

  // what waits for the author
  needsYou: 'Needs you', copied: 'Copied', copySession: 'Copy session name', openPull: (number: number) => `Open #${number}`,
  autopilot: (span: string, end: string | null, stage: number | null) => `Autopilot, for ${span} now${end ? `, until ${end}` : ''}${stage !== null ? `, to the close of stage ${stage}` : ''}. The Coordinator decides in your place and logs it; only the hard limits wait for you.`,
  reservedPath: 'Reserved path', inSession: (name: string) => `Session “${name}”`,
  asks: (asks: Asks) => asks.what === 'answer' ? 'Your answer' : `A permission${asks.worker ? ' for its worker' : ''}: ${asks.tool ?? 'a tool'}`,
  asksTitle: (role: string, asks: Asks) => asks.what === 'answer' ? `The ${role} asks for your answer` : `The ${role} asks for a permission${asks.worker ? ' for its worker' : ''}: ${asks.tool ?? 'a tool'}`,
  nothingNeedsYou: 'Nothing needs you',
  nothingNeedsYouMore: (working: number) => `${plural(working, 'role is', 'roles are')} working. This page tells you when one of them asks, or when something is ready to merge.`,
  noProject: 'No project is on the list yet', noProjectMore: 'Turn the tool on for a project, in the team’s repository:',
  projectFolder: '<project folder>',
  unknownProject: (label: string) => `No project named ${label} is on the list`,
  unknownProjectMore: 'It may have been taken off the list, or the address is not right.', seeAll: 'See all projects',

  // the board
  stage: (number: number) => `Stage ${number}`, stageOf: (number: number, all: number) => `Stage ${number} of ${all}`,
  plan: (closed: number, all: number) => `The plan · ${closed} of ${all} stages closed`,
  stageAhead: 'Not started', stageClosed: (merged: number) => `Closed · ${plural(merged, 'task', 'tasks')} merged`,
  tasksMerged: (merged: number, all: number) => `${merged} of ${all} tasks merged`, dropped: (count: number) => `, ${count} dropped`,
  stageTasks: (number: number) => `Stage ${number}: tasks`, noSession: 'No session on it', none: 'None',
  round: (round: number | undefined, holder: string) => `Round ${round ?? 1}, ${holder} holds`,
  noGitHub: 'GitHub did not answer; pull requests and checks are missing',

  // the roles, the projects and the activity
  noRoles: 'No session of this project has been seen', notTurnedOn: 'The status tool is not turned on for this project.',
  fromNextStart: 'A session is recorded from its next start; one that was already running sends nothing.',
  theRecords: 'The records', unreadable: (error: string) => `This project could not be read: ${error}`, team: (version: string) => `Team ${version}`,
  working: (count: number) => `${count} working`, idle: (count: number) => `${count} idle`, toMerge: (count: number) => `${count} to merge or approve`,
  today: 'Today', earlier: 'Earlier',
  happened: {
    started: 'started its session', resumed: 'took its session up again', question: 'asked you a question', error: 'stopped on an error',
    worker: 'started a worker', ended: 'ended its session',
    permission: (detail: string | null) => `asked for a permission: ${detail ?? 'a tool'}`, said: (detail: string | null) => `said: ${detail ?? ''}`,
  },

  // the side panel
  nothingYet: 'Nothing yet.', state: 'State', blockedBy: 'Blocked by', blockedOnBoard: 'Marked blocked on the board', owner: 'Owner', holdsBranch: 'Holds the branch',
  holdsRound: (holder: string, round: number | undefined) => `${capital(holder)}, review round ${round ?? 1}`,
  branch: 'Branch', lastPush: 'Last push', checksTitle: 'Checks',
  lastMessage: (when: string) => `Its last message · ${when}`, saidNothing: 'It has said nothing yet.',
  onlyNewest: 'Only the newest message is kept here. The rest of the conversation is in the session.',
  whereToAnswer: 'Where to answer', sessionInApp: (name: string) => `The session “${name}”, in the Claude app.`,
  itsTask: 'Its task', workers: 'Workers', recent: 'Recent activity', whereItIs: 'Where it is', whoIsOnIt: 'Who is on it now',
  worker: (writes: boolean, ended: boolean) => `One ${writes ? 'writing' : 'reading'} worker, ${ended ? 'ended' : 'running'}`, noBranch: 'reads and checks, no branch',

  // 1.0 interactive actions: approvals & questions
  allowOnce: 'Allow once',
  allowSession: 'Allow session',
  deny: 'Deny',
  fallbackLocal: 'Answer locally',
  reply: 'Reply',
  answerInSession: 'Reply',
  customAnswerPlaceholder: 'Or type another answer…',
  approveDelegation: (id: string) => `Approve ${id}`,
  delegationBounds: 'Bounds',
  permissionApproved: 'Permission granted; session resumed.',
  permissionDenied: 'Permission denied.',
  questionAnswered: 'Answer sent to session.',
  delegationApproved: (id: string) => `Delegation ${id} approved.`,

  // 1.0 interactive actions: pull requests & diff sheet
  inspectDiff: 'Inspect diff',
  mergePull: (number: number) => `Merge #${number}`,
  squashMerge: 'Squash & merge',
  mergeAtCommit: (sha: string) => `Squash & merge at ${sha}`,
  openOnGitHub: 'GitHub',
  prFiles: 'Changed files',
  prChecks: 'Required checks',
  prDiff: 'Unified diff',
  prComments: 'Comments',
  addComment: 'Add comment',
  commentPlaceholder: 'Leave a comment on this pull request…',
  postComment: 'Comment',
  closePull: 'Close pull request',
  prMerged: (number: number) => `Pull request #${number} merged.`,
  prClosed: (number: number) => `Pull request #${number} closed.`,
  prCommented: 'Comment posted.',
  prBody: 'Summary',
  confirmMergeTitle: (number: number) => `Confirm merge of #${number}`,
  confirmHardLimit: 'This pull request touches a hard-limit reserved path (team rules or held-out data). Verify the exact commit and files before merging.',
  confirmReservedNote: 'This pull request touches reserved paths. Merging applies the exact reviewed commit.',
  headCommit: 'Pinned commit',
  reservedClasses: 'Reserved classes',
  cancel: 'Cancel',
  confirmMergeButton: 'Confirm squash merge',
  reservedClassName: {
    R1: 'Team rules & guards',
    R2: 'Plan & claims',
    R3: 'Frozen items',
    R4: 'Held-out data',
    R5: 'External data & packages',
    R6: 'Manuscript',
  } as Record<ReservedClass, string>,
  hardLimitLocked: 'Always waits for author',
  prWaitingReviewGate: 'Waiting for passing review',

  // 1.0 unified native conversation & composer
  conversationTab: 'Conversation',
  overviewTab: 'Overview',
  loadEarlier: 'Load earlier messages',
  thinkingLabel: (seconds?: number) => seconds ? `Thought for ${seconds}s` : 'Thinking',
  showFullOutput: 'Show full output',
  collapseOutput: 'Show less',
  authorLabel: 'You',
  streamingReply: 'Streaming reply…',
  interrupt: 'Interrupt',
  interruptedNote: 'Turn interrupted.',
  externalBusyNote: 'Active in Claude app — new messages queue until this turn finishes.',
  queuedCount: (count: number) => `${count} queued`,
  queuedHeader: (count: number) => `Queued (${count}) · sends when idle`,
  edit: 'Edit',
  save: 'Save',
  send: 'Send',
  queueMessage: 'Queue',
  composerPlaceholder: 'Message this session…',
  composerBusyPlaceholder: 'Queue a message for when this turn finishes…',
  composerHint: 'Ctrl/Cmd + Enter to send',
  messageQueued: 'Message queued.',
  messageSent: 'Message sent.',
  queueUpdated: 'Queued message updated.',
  queueCancelled: 'Queued message removed.',

  // 1.0 project mode, standing allow-reserved, worker limit, new session
  manualMode: 'Manual',
  autopilotMode: 'Autopilot',
  modeControlsTitle: 'Project mode & limits',
  modeControlsDesc: 'Switch between manual and autopilot, manage standing reserved merge classes, and adjust parallel writing workers.',
  modeSwitchLabel: 'Operating mode',
  stopPhraseLabel: 'End or limit (optional)',
  stopPhrasePlaceholder: 'e.g. work until 1:00, stage 3, 2h',
  switchToAutopilot: 'Start autopilot',
  switchToManual: 'Return to manual',
  standingReservedLabel: 'Standing manual merge permission',
  standingReservedHint: 'In manual mode, the Coordinator may auto-merge checked PRs in selected classes (excluding records edits to the research plan).',
  workerLimitLabel: 'Parallel writing workers',
  workerLimitHint: 'Maximum concurrent writing workers across tasks in this project.',
  workerCount: (count: number) => `${count} workers`,
  allowedReservedCount: (classes: string[]) => `Auto: ${classes.join(', ')}`,
  lastAutopilotReport: 'Last autopilot summary',
  reportMerged: 'Merged',
  reportDecided: 'Decided',
  reportWaiting: 'Waiting',
  modeSwitchedManual: 'Returned to manual mode.',
  modeSwitchedAutopilot: 'Switched to autopilot.',
  newSession: 'New session',
  newSessionTitle: 'Start a native role session',
  newSessionDesc: 'Starts a new Claude session in a linked worktree of this project.',
  chooseRole: 'Role',
  chooseTask: 'Task (optional)',
  noTaskOption: 'No specific task (records / general)',
  worktreePreview: 'Linked worktree',
  initialPromptLabel: 'First message',
  initialPromptPlaceholder: 'Describe what this role session should start on…',
  startSessionButton: 'Start session',
  sessionStarted: (role: string) => `Started ${role} session.`,

  // 0.18 mobile device pairing & management
  devicesButton: 'Devices',
  pairMenuAction: 'Pair phone & manage devices',
  pairDialogTitle: 'Pair phone & manage devices',
  pairDialogDesc: 'Scan the code or enter the one-time 6-digit code on your phone. Each device gets its own revocable session.',
  pairRouteLabel: 'Mobile entry address',
  pairRouteKind: { local: 'This computer', https: 'Public encrypted', tailscale: 'Private network', lan: 'Local network' } as Record<PairRouteKind | 'local', string>,
  pairRecommended: 'Recommended',
  pairCodeHint: 'Scan with your phone camera, or open the address below and enter this 6-digit code (ideal for Home Screen icons):',
  copyAddress: 'Copy',
  refreshCode: 'New code',
  codeValidFor: (time: string) => `Valid for ${time} · single-use`,
  codeExpiringSoon: (time: string) => `Expiring in ${time} · single-use`,
  codeExpired: 'Pairing code expired',
  regenerateCode: 'Generate new',
  authorizedDevices: (count: number) => `Authorized devices · ${count}`,
  deviceSlidingNote: '90-day sliding session',
  thisDevice: 'This device',
  revokeDevice: 'Revoke',
  confirmRevokeAsk: 'Revoke?',
  noPairedPhones: 'No paired mobile devices yet. Devices appear here once paired.',
  devicePairedBanner: (name: string) => `Paired ${name}. A fresh code is ready.`,
  devicePairedToast: 'Device paired.',
  deviceRevokedToast: (name: string) => `Revoked ${name}.`,
  simulateScanDemo: 'Simulate phone scan',
  fastForwardExpiryDemo: 'Expire code',
  gateBadge: 'Device pairing',
  gateDesc: 'Open “Devices” in the top bar on your computer, then enter the 6-digit pairing code shown on screen.',
  gateOtpLabel: '6-digit pairing code',
  gateFillSample: (code: string) => `Fill sample code (${code})`,
  gateSubmit: 'Verify & pair this device',
  gateFooter: 'Your device session stays in a secure browser credential (90 days) without sharing the master secret, and can be revoked from your computer anytime.',
  gateInvalidCode: (left: number) => `Invalid or expired code (${left} attempts remaining).`,
  gateExpiredQr: 'This pairing link has expired or was already used. Refresh the code on your computer or enter a new 6-digit code below.',
  gateTestExpiredDemo: 'Preview expired link',
  exitUnpairedSample: 'Back to inbox sample',
}

export type Words = typeof en

const zh: Words = {
  title: '团队状态', inbox: '收件箱', allProjects: '全部项目', projects: '项目', noneYet: '还没有项目。', main: '主导航',
  board: '看板', roles: '角色', activity: '动态', viewsOfProject: '项目的各个视图', switchProject: '切换项目',
  searchAndJump: '搜索与跳转', jumpTo: '跳转到', jumpHint: '查找项目、角色或任务', jumpPlaceholder: '跳转到项目、角色或任务',
  nothingByThatName: '没有找到这个名称。', goTo: '前往', settings: '设置', toLight: '切换到浅色', toDark: '切换到深色', close: '关闭',
  needYou: (count) => `${count} 项等你处理`,
  asking: '正在询问服务器…', noAnswer: '没有回应', noAnswerSince: (time) => `自 ${time} 起没有回应`,
  live: (seconds) => `实时 · ${seconds} 秒前`,
  downSince: (time) => `状态服务器自 ${time} 起没有回应。`, down: '状态服务器没有回应。',
  fromThen: '你看到的是那时的内容。', checkServer: '请检查电脑是否处于唤醒状态、服务器是否仍在运行。',
  problem: {
    refused: '服务器拒绝了这个页面：请用服务器打印出的地址重新打开。',
    answered: (code) => `服务器返回了 ${code}。`,
    form: (version) => `服务器发来的状态记录是这个页面不认识的格式（版本 ${version}）。`,
  },
  sample: '示例数据', sampleWhen: '示例数据：显示以下情形',
  samples: {
    normal: '工作正在进行',
    review: '自动驾驶与高风险审查',
    readonly: '局域网只读模式',
    unpaired: '尚未绑定本设备',
    quiet: '没有等你处理的事',
    down: '服务器没有回应',
    none: '列表中没有项目',
  },

  reachLabel: { local: '本机', lan: '局域网', public: '远程' },
  readOnlyBadge: '局域网 · 只读',
  readOnlyBanner: '当前通过局域网以只读方式连接，写操作已禁用；如需操作请使用本机、远程加密地址，或显式开启局域网写入。',

  now: '刚刚', short: (minutes) => minutes < 60 ? `${minutes} 分钟` : minutes < 1440 ? `${Math.floor(minutes / 60)} 小时` : `${Math.floor(minutes / 1440)} 天`,
  justNow: '刚刚', before: (span) => `${span}前`,

  role: (name) => named(ZH_ROLE, name), kind: (name) => named(ZH_KIND, name), taskState: (name) => named(ZH_STATE, name),
  sessionState: { working: '工作中', waiting: '等你处理', idle: '空闲', ended: '已结束', stale: '无动静', failed: '出错' },
  waitingKind: { merge: '合并', approve: '批准', answer: '答复', decide: '决定' },
  steps: ['已提出', '已批准', '进行中', '审查中', '已合并'], columns: ['未开始', '进行中', '审查中', '已完成'],
  stepOf: (state, step, all) => `${state}：第 ${step} 步，共 ${all} 步`,
  checks: { passing: '检查通过', failing: '检查未通过', running: '检查进行中' },
  checkState: { passing: '已通过', failing: '未通过', running: '运行中', pending: '待审查' },
  holder: { owner: '负责人', reviewer: '审查者' },

  needsYou: '等你处理', copied: '已复制', copySession: '复制会话名称', openPull: (number) => `打开 #${number}`,
  autopilot: (span, end, stage) => `自动驾驶，已 ${span}${end ? `，到 ${end} 为止` : ''}${stage !== null ? `，到阶段 ${stage} 关闭为止` : ''}。协调者代你决定并记入日志；只有硬性界限等你。`,
  reservedPath: '保留路径', inSession: (name) => `会话“${name}”`,
  asks: (asks) => asks.what === 'answer' ? '需要你的答复' : `${asks.worker ? '为它的工作者' : ''}请求权限：${asks.tool ?? '某个工具'}`,
  asksTitle: (role, asks) => asks.what === 'answer' ? `${named(ZH_ROLE, role)}需要你的答复` : `${named(ZH_ROLE, role)}${asks.worker ? '为它的工作者' : ''}请求权限：${asks.tool ?? '某个工具'}`,
  nothingNeedsYou: '没有等你处理的事',
  nothingNeedsYouMore: (working) => `${working} 个角色正在工作。有角色提出请求、或有内容可以合并时，这里会告诉你。`,
  noProject: '列表中还没有项目', noProjectMore: '在团队的仓库中为一个项目打开此工具：',
  projectFolder: '<项目文件夹>',
  unknownProject: (label) => `列表中没有名为 ${label} 的项目`,
  unknownProjectMore: '它可能已从列表中移除，或者地址不正确。', seeAll: '查看全部项目',

  stage: (number) => `阶段 ${number}`, stageOf: (number, all) => `阶段 ${number}，共 ${all} 个`,
  plan: (closed, all) => `计划 · ${all} 个阶段中已关闭 ${closed} 个`,
  stageAhead: '未开始', stageClosed: (merged) => `已关闭 · 合并了 ${merged} 项任务`,
  tasksMerged: (merged, all) => `${all} 项任务中已合并 ${merged} 项`, dropped: (count) => `，放弃 ${count} 项`,
  stageTasks: (number) => `阶段 ${number} 的任务`, noSession: '没有会话在做', none: '无',
  round: (round, holder) => `第 ${round ?? 1} 轮，分支在${holder}手中`,
  noGitHub: 'GitHub 没有回应；缺少拉取请求和检查的信息',

  noRoles: '还没有看到这个项目的会话', notTurnedOn: '这个项目没有打开状态工具。',
  fromNextStart: '会话从下一次启动起才被记录；已经在运行的会话不发送任何内容。',
  theRecords: '记录', unreadable: (error) => `无法读取这个项目：${error}`, team: (version) => `团队 ${version}`,
  working: (count) => `${count} 个工作中`, idle: (count) => `${count} 个空闲`, toMerge: (count) => `${count} 项待合并或批准`,
  today: '今天', earlier: '更早',
  happened: {
    started: '启动了会话', resumed: '恢复了会话', question: '向你提了一个问题', error: '因错误停止',
    worker: '启动了一个工作者', ended: '结束了会话',
    permission: (detail) => `请求权限：${detail ?? '某个工具'}`, said: (detail) => `说：${detail ?? ''}`,
  },

  nothingYet: '还没有内容。', state: '状态', blockedBy: '受阻原因', blockedOnBoard: '看板上标为受阻', owner: '负责人', holdsBranch: '分支在谁手中',
  holdsRound: (holder, round) => `${holder}，第 ${round ?? 1} 轮审查`,
  branch: '分支', lastPush: '最近推送', checksTitle: '检查',
  lastMessage: (when) => `最后一条消息 · ${when}`, saidNothing: '它还没有说过话。',
  onlyNewest: '这里只保留最新的一条消息。其余对话在会话中。',
  whereToAnswer: '在哪里答复', sessionInApp: (name) => `Claude 应用中的会话“${name}”。`,
  itsTask: '它的任务', workers: '工作者', recent: '最近动态', whereItIs: '进行到哪里', whoIsOnIt: '现在谁在做',
  worker: (writes, ended) => `一个${writes ? '写入' : '只读'}工作者，${ended ? '已结束' : '运行中'}`, noBranch: '只读取和检查，没有分支',

  // 1.0 交互操作：权限与问答
  allowOnce: '允许本次',
  allowSession: '本会话允许',
  deny: '拒绝',
  fallbackLocal: '交回本地处理',
  reply: '回复',
  answerInSession: '去答复',
  customAnswerPlaceholder: '或直接输入其他答复…',
  approveDelegation: (id) => `批准 ${id}`,
  delegationBounds: '范围',
  permissionApproved: '已批准权限，会话继续运行。',
  permissionDenied: '已拒绝该权限请求。',
  questionAnswered: '已将答复发送到会话。',
  delegationApproved: (id) => `已批准授权 ${id}。`,

  // 1.0 交互操作：拉取请求与差异抽屉
  inspectDiff: '查看差异',
  mergePull: (number) => `合并 #${number}`,
  squashMerge: '压缩合并',
  mergeAtCommit: (sha) => `在 ${sha} 压缩合并`,
  openOnGitHub: 'GitHub',
  prFiles: '改动文件',
  prChecks: '必需检查',
  prDiff: '代码差异',
  prComments: '评论',
  addComment: '发表评论',
  commentPlaceholder: '给这条拉取请求写一条评论…',
  postComment: '发送评论',
  closePull: '关闭拉取请求',
  prMerged: (number) => `拉取请求 #${number} 已合并。`,
  prClosed: (number) => `拉取请求 #${number} 已关闭。`,
  prCommented: '评论已发布。',
  prBody: '摘要',
  confirmMergeTitle: (number) => `确认合并 #${number}`,
  confirmHardLimit: '该拉取请求触及硬性界限保留路径（团队规则或留出数据）。合并前请核对精确提交与改动文件。',
  confirmReservedNote: '该拉取请求触及保留路径，合并将严格锁定在所审查的提交上。',
  headCommit: '锁定提交',
  reservedClasses: '保留类别',
  cancel: '取消',
  confirmMergeButton: '确认压缩合并',
  reservedClassName: {
    R1: '团队规则与守卫',
    R2: '计划与主张',
    R3: '已冻结事项',
    R4: '留出数据',
    R5: '外部数据与依赖',
    R6: '论文稿件',
  },
  hardLimitLocked: '始终等待作者',
  prWaitingReviewGate: '等待审查通过',

  // 1.0 统一原生对话流与输入区
  conversationTab: '对话',
  overviewTab: '概览',
  loadEarlier: '加载更早消息',
  thinkingLabel: (seconds) => seconds ? `已思考 ${seconds} 秒` : '思考过程',
  showFullOutput: '展开完整输出',
  collapseOutput: '收起',
  authorLabel: '你',
  streamingReply: '正在生成回复…',
  interrupt: '中断',
  interruptedNote: '已中断本轮输出。',
  externalBusyNote: 'Claude 应用正在本轮运行中——新消息将进入队列，待本轮结束后自动发送。',
  queuedCount: (count) => `${count} 条排队中`,
  queuedHeader: (count) => `排队中（${count}）· 空闲后自动发送`,
  edit: '编辑',
  save: '保存',
  send: '发送',
  queueMessage: '加入队列',
  composerPlaceholder: '给该会话发送消息…',
  composerBusyPlaceholder: '输入消息，待当前轮次结束后发送…',
  composerHint: '按组合键加回车发送',
  messageQueued: '消息已加入发送队列。',
  messageSent: '消息已发送。',
  queueUpdated: '已更新排队消息。',
  queueCancelled: '已移除排队消息。',

  // 1.0 项目模式、常驻保留类、工作者上限、新建会话
  manualMode: '手动',
  autopilotMode: '自动驾驶',
  modeControlsTitle: '项目模式与上限',
  modeControlsDesc: '切换手动与自动驾驶，管理手动模式常驻保留合并类别，并调整并行写入工作者上限。',
  modeSwitchLabel: '运行模式',
  stopPhraseLabel: '截止条件（可选）',
  stopPhrasePlaceholder: '例如：工作到 1:00、阶段 3、2 小时',
  switchToAutopilot: '开启自动驾驶',
  switchToManual: '切回手动',
  standingReservedLabel: '手动模式常驻合并权限',
  standingReservedHint: '手动模式下，协调者可自动合并已通过检查且仅属于所选类别的拉取请求（记录分支上对研究计划的改动除外）。',
  workerLimitLabel: '并行写入工作者上限',
  workerLimitHint: '该项目同时运行的写入型工作者最大数量。',
  workerCount: (count) => `并行上限 ${count}`,
  allowedReservedCount: (classes) => `常驻：${classes.join('、')}`,
  lastAutopilotReport: '上次自动驾驶汇总',
  reportMerged: '已合并',
  reportDecided: '已决定',
  reportWaiting: '等待你',
  modeSwitchedManual: '已切回手动模式。',
  modeSwitchedAutopilot: '已开启自动驾驶模式。',
  newSession: '新建会话',
  newSessionTitle: '启动新的原生角色会话',
  newSessionDesc: '在该项目的独立工作树中启动一个新的 Claude 会话。',
  chooseRole: '角色',
  chooseTask: '关联任务（可选）',
  noTaskOption: '不绑定特定任务（记录或通用）',
  worktreePreview: '独立工作树',
  initialPromptLabel: '首条指令',
  initialPromptPlaceholder: '说明这个角色会话应从哪项工作开始…',
  startSessionButton: '启动会话',
  sessionStarted: (role) => `已启动${named(ZH_ROLE, role)}会话。`,

  // 0.18 手机扫码配对与设备管理
  devicesButton: '设备',
  pairMenuAction: '连接手机与设备管理',
  pairDialogTitle: '连接手机与设备管理',
  pairDialogDesc: '用手机扫码或输入 6 位一次性配对码。每台设备独立授权，可随时移除。',
  pairRouteLabel: '手机访问入口',
  pairRouteKind: { local: '本机', https: '公网加密', tailscale: '私网通道', lan: '局域网' },
  pairRecommended: '推荐',
  pairCodeHint: '用手机相机直接扫码，或打开下方地址输入 6 位配对码（适合添加到手机主屏幕）：',
  copyAddress: '复制',
  refreshCode: '换一个',
  codeValidFor: (time) => `有效期 ${time} · 仅限一次`,
  codeExpiringSoon: (time) => `即将过期 ${time} · 仅限一次`,
  codeExpired: '配对码已过期',
  regenerateCode: '重新生成',
  authorizedDevices: (count) => `已授权设备 · ${count}`,
  deviceSlidingNote: '90 天滑动续期',
  thisDevice: '当前设备',
  revokeDevice: '移除',
  confirmRevokeAsk: '确认移除？',
  noPairedPhones: '暂无已绑定的手机设备，扫码绑定后会显示在这里。',
  devicePairedBanner: (name) => `已绑定 ${name}，已自动生成新配对码。`,
  devicePairedToast: '已绑定本设备。',
  deviceRevokedToast: (name) => `已移除 ${name}。`,
  simulateScanDemo: '模拟手机扫码',
  fastForwardExpiryDemo: '快进到过期',
  gateBadge: '设备绑定',
  gateDesc: '在电脑端看板右上角点击“设备”，输入屏幕上显示的 6 位配对码即可绑定本机。',
  gateOtpLabel: '6 位配对码',
  gateFillSample: (code) => `填入示例码（${code}）`,
  gateSubmit: '验证并绑定本设备',
  gateFooter: '绑定凭证安全保存在当前浏览器中（90 天有效），无需传输主密钥，可随时在电脑端移除。',
  gateInvalidCode: (left) => `配对码无效或已过期（剩余 ${left} 次尝试）。`,
  gateExpiredQr: '该配对链接已过期或已被使用，请在电脑端刷新配对码，或在下方输入新的 6 位配对码。',
  gateTestExpiredDemo: '预览过期提示',
  exitUnpairedSample: '返回收件箱示例',
}

export const WORDS: Record<Language, Words> = { en, zh }

/** How long, in short: "now", "5m", "2h". */
export function span(words: Words, minutes: number): string {
  return minutes < 1 ? words.now : words.short(minutes)
}
/** How long ago: "just now", "5m ago". */
export function since(words: Words, minutes: number): string {
  return minutes < 1 ? words.justNow : words.before(words.short(minutes))
}

/** A line of the activity: what the recorder saw in the page's language, or the words that came with it. */
export function happened(words: Words, event: Pick<Happening, 'code' | 'detail' | 'text'>): string {
  const found = event.code ? words.happened[event.code] : undefined
  return typeof found === 'function' ? found(event.detail ?? null) : found ?? event.text
}
export function waitingTitle(words: Words, item: Pick<Waiting, 'title' | 'asks' | 'role'>): string {
  return item.asks && item.role ? words.asksTitle(item.role, item.asks) : item.title
}
export function waitingWhere(words: Words, item: Pick<Waiting, 'where' | 'session' | 'pr' | 'occasion'>): string {
  if (item.session) return words.inSession(item.session)
  return item.pr && item.occasion === null ? words.reservedPath : item.where
}

/** The language to begin with: the one chosen here before, or else the browser's. */
export function firstLanguage(stored: string | null | undefined, browser: string | undefined): Language {
  if (stored === 'en' || stored === 'zh') return stored
  return browser?.toLowerCase().startsWith('zh') ? 'zh' : 'en'
}
