"""Behaviour of the "What's new" reader (changelog.py)."""

from mdictate import changelog

SAMPLE = """# CHANGELOG

<!-- version list -->

## v0.2.0 (2026-12-21)

### Bug Fixes

- **audio**: Load the sound library only when recording or beeping
  ([`3d144d3`](https://github.com/kkweon/mdictate/commit/3d144d3abc))

### Features

- **overlay**: Show recording and transcribing status next to the cursor ([`608c361`](https://github.com/kkweon/mdictate/commit/608c361def))

- Make press-to-toggle the default trigger

## v0.1.0 (2026-12-20)
"""


def test_given_semantic_release_changelog_when_read_then_versions_sections_and_changes_are_listed_in_order():
    # Given: a changelog as python-semantic-release writes it
    # When: it is turned into display lines
    lines = changelog.entries(SAMPLE)

    # Then: newest version first, its sections, one line per change
    assert lines == [
        ("version", "v0.2.0 (2026-12-21)"),
        ("section", "Bug Fixes"),
        ("change", "audio: Load the sound library only when recording or beeping"),
        ("section", "Features"),
        ("change", "overlay: Show recording and transcribing status next to the cursor"),
        ("change", "Make press-to-toggle the default trigger"),
        ("version", "v0.1.0 (2026-12-20)"),
    ]


def test_given_change_with_commit_link_when_read_then_the_link_is_removed():
    # Given: a change line ending in a commit link
    markdown = "- **ui**: Show the version ([`b4e4a5f`](https://github.com/x/y/commit/b4e4a5f))"

    # When: it is read
    (_, text), = changelog.entries(markdown)

    # Then: only the readable part is left
    assert text == "ui: Show the version"


def test_given_no_changelog_next_to_the_program_when_looked_up_then_none_is_returned(monkeypatch, tmp_path):
    # Given: an installed copy whose folder has no CHANGELOG.md
    monkeypatch.setattr(changelog.sys, "frozen", True, raising=False)
    monkeypatch.setattr(changelog.sys, "_MEIPASS", str(tmp_path), raising=False)

    # When: the file is looked up
    found = changelog.find_file()

    # Then: nothing, so the window hides the "What's new" link
    assert found is None
