# Decision log

Written only by the Coordinator. An entry is written at the moment of a choice, before anything is done about it, and says what is to be done; that it was done is said only after its result was read. Entries are added at the end; nothing is rewritten, and a correction is a new entry.

| Class | The choice changes | Who decides |
|---|---|---|
| 1 | how the work is done, and no result | The role. No entry is needed |
| 2 | a number in a result, while the plan stays as it is | The role. The entry is written first, and the author reviews it at the close of the stage |
| 3 | the plan: claims, experiments, compared methods, acceptance rules, frozen items | The author, unless a delegation in force covers the choice |

The form of an entry:

```
### D-1 · 2026-12-01 · what it concerns · class 2 · decided
Trigger:    what raised the choice
Decision:   what was chosen, and by whom
Not taken:  each other option, with one line on why
Evidence:   a file, a test or a run that a reader can open
Delegation: G-1, when the choice was delegated
Author:     the author's words, for a class 3 choice the author decided
Marks:      D-3 confirmed; D-5 overridden
Event:      defect after pass, S1-T3
```

`Delegation`, `Author`, `Marks` and `Event` are given only where they apply. A class 3 entry carries `Delegation` or `Author`. At the close of a stage the author marks every class 2 entry and every delegated choice of the stage as confirmed or overridden; the marks are recorded in a new entry, with the field `Marks`, because an entry is never rewritten. An entry that records a defect found after a pass, a blocked task, or a raise by rule E3 says so in the field `Event`, as `defect after pass, S1-T3`, `blocked, S1-T3` or `escalation E3, S1-T3`: the learning report counts these lines.

## Entries
