"""The example records of the skill `team-protocol`, so that the tools are tested on the forms the roles are given."""
import re

import spec

FOLDER = spec.ROOT / "skills" / "team-protocol" / "reference"

RECORDS = []
for _file in ("handover.md", "records.md", "plan-change.md"):
    for _block in spec.fences((FOLDER / _file).read_text(encoding="utf-8")):
        if _block.startswith("---\n"):
            _kind = re.search(r"^type: (\w+)$", _block, re.M).group(1)
            RECORDS.append(("%s in %s" % (_kind, _file), _block + "\n"))


def record(kind):
    return next(text for name, text in RECORDS if name.startswith(kind + " in "))


LESSON = next(block for block in spec.fences((FOLDER / "records.md").read_text(encoding="utf-8"))
              if block.startswith("### L-reviewer-3"))
