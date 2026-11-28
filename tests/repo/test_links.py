"""Every link between the documents resolves (maintenance design, Section 5)."""
import pytest

import _docs

FILES = [_docs.ROOT / "README.md", _docs.ROOT / "CHANGELOG.md", *sorted(_docs.DOCS.glob("*.md"))]


@pytest.mark.parametrize("path", FILES, ids=[path.name for path in FILES])
def test_links_resolve(path):
    assert _docs.broken_links(path) == []


def test_a_broken_link_and_a_broken_reference_are_found(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "there.md").write_text("x")
    page = tmp_path / "docs" / "page.md"
    page.write_text(
        "[fine](there.md) and `docs/there.md`\n"
        "[web](https://example.com) and [anchor](#part)\n"
        "[gone](missing.md)\n"
        "see `docs/missing.md`\n"
        "```\n[inside a fence](nowhere.md)\n```\n"
    )
    problems = _docs.broken_links(page, root=tmp_path)
    assert len(problems) == 2
    assert "missing.md" in problems[0] and "page.md:3" in problems[0]
    assert "docs/missing.md" in problems[1] and "page.md:4" in problems[1]
