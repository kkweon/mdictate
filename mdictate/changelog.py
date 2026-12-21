"""What changed in each version, for the settings window's "What's new" view.

CHANGELOG.md is written by python-semantic-release on every release and bundled into the
installer. This module finds it and turns its Markdown into plain lines for display:
versions, sections (Features, Bug Fixes) and one line per change, without commit links.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

_LINK = re.compile(r"\s*\(\[`[0-9a-f]{7,40}`\]\([^)]*\)\)")  # " ([`3d144d3`](https://...))"
_SCOPE = re.compile(r"^\*\*([^*]+)\*\*:\s*")  # "**overlay**: " -> "overlay: "


def find_file() -> Path | None:
    """CHANGELOG.md next to the installed program, or at the repository root from source."""
    if getattr(sys, "frozen", False):
        path = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "CHANGELOG.md"
    else:
        path = Path(__file__).resolve().parents[1] / "CHANGELOG.md"
    return path if path.is_file() else None


def entries(markdown: str) -> list[tuple[str, str]]:
    """(kind, text) lines to show: kind is "version", "section" or "change"."""
    lines: list[tuple[str, str]] = []
    for raw in markdown.splitlines():
        line = raw.rstrip()
        if line.startswith("## "):
            lines.append(("version", line[3:].strip()))
        elif line.startswith("### "):
            lines.append(("section", line[4:].strip()))
        elif line.startswith("- "):
            text = _SCOPE.sub(r"\1: ", _LINK.sub("", line[2:])).strip()
            if text:
                lines.append(("change", text))
    return lines
