# DESIGN.md

Team status: the page of the status tool. Second design round, 1 Dec 2026. A redesign: the first round's visual world and layout are replaced; the product's content stays.

## 1. Surface & Mode
- **Scenario**: 2. Product app, read-only
- **Mode**: Operate
- **Delivery Stack**: Mode B: React + Vite + Tailwind + shadcn/ui, with invented data. Built into one file so it can be opened anywhere
- **Visual Direction**: the visual language of Linear. Dark first, neutral greys with a slight cool cast, small precise type, hairline borders, colour only where it carries a state. One accent, an indigo, for the selected item and focus. What needs the author is the first thing on the first screen, and is told by position and an amber mark, not by a filled block.

## 2. Color Tokens (Semantic First)
Dark, then light.
- `--bg-canvas`: #0E0F11 / #FBFBFC (page, sidebar)
- `--bg-surface`: #16171A / #FFFFFF (lists, panels)
- `--bg-subtle`: #1E2024 / #F1F2F4 (hover, selected row)
- `--border-default`: #26282D / #E4E5E9 (1px hairlines)
- `--ink-primary`: #EDEEF0 / #17181B
- `--ink-secondary`: #9A9CA5 / #5F616A
- `--accent-primary`: #7C8CF8 / #4F5BD5 (selection, focus ring, the working state)
- `--status-warning`: #E5A645 / #9A5B00 (needs the author)
- `--status-positive` / `--status-danger`: #4CC38A / #1F8A5B and #F0736A / #C4372F
- A state is always an icon or dot and a word, never a colour alone.

## 3. Typography & Rhythm
- **UI Sans**: `"Inter Variable", "Inter", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", system-ui, sans-serif`, with Inter's features `cv11`, `ss01`
- **Data / Mono**: `"JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace`, for task ids, branches and pull-request numbers only
- **Scale**: 11px meta / 13px body / 14px row title / 16px panel title / 20px page title
- **Numeric Rule**: `tabular-nums` on counts and times
- **Spacing Base**: 4 / 8 / 12 / 16 / 24 / 32; rows 36 to 44px high
- **Radius & Depth**: 6px controls, 8px panels; 1px borders; one soft shadow, on the side panel only

## 4. Interaction
- **Shell**: a sidebar with the inbox, the projects and their counts; on a phone, a bottom bar.
- **Inbox** (the first screen): what needs the author across all projects, grouped by project, each row with its one action.
- **A project**: one lane per role, with its live state, its current task and pull request, and the end of its last message. Tasks that no session holds are listed below.
- **Side panel**: a role or a task opens beside the list, not on a new page. It holds the whole last message, the task's path through its states, and recent activity. Escape closes it.
- **Activity**: what happened in a project, newest first.
- **Keys**: the command menu (Cmd or Ctrl and K) jumps to any project, role or task.
- **Language**: one quiet button names the other language by its own name, beside the theme button. No word stands in a screen file; all are in `src/words.ts`.
- The page changes nothing; every action is a link out.

## 5. Hard Bans for This Project
- No emoji or unicode symbols as icons; Lucide only.
- No cards inside cards, no gradients, no filled colour blocks for states.
- No monospace on prose labels.
- No hand-made dialogs, menus or panels: shadcn/ui parts only.
