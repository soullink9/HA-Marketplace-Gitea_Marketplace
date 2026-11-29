"""Print the version, or its release notes.

The version is written in one place only: "version" in
custom_components/gitea_marketplace/manifest.json. This checks it looks
like MAJOR.MINOR.PATCH and prints it.

With --notes it prints the CHANGELOG.md section of that version instead,
and fails when there is none: a version is only released with its notes.

Standard library only; used by the Gitea and GitHub workflows.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "custom_components" / "gitea_marketplace" / "manifest.json"
CHANGELOG = ROOT / "CHANGELOG.md"
VERSION_PATTERN = re.compile(r"^\d+\.\d+\.\d+$")


def read_version() -> str:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))["version"]


def changelog_section(version: str) -> str | None:
    """Return the text under "## [version]" up to the next "## " heading."""
    lines = CHANGELOG.read_text(encoding="utf-8").splitlines()
    heading = re.compile(rf"^## \[{re.escape(version)}\]")
    collected: list[str] = []
    inside = False
    for line in lines:
        if heading.match(line):
            inside = True
            continue
        if inside and line.startswith("## "):
            break
        if inside:
            collected.append(line)
    if not inside:
        return None
    return "\n".join(collected).strip()


def main() -> int:
    version = read_version()
    if not VERSION_PATTERN.match(version):
        print(f"manifest.json version must look like 1.2.3, found {version!r}", file=sys.stderr)
        return 1
    if "--notes" not in sys.argv[1:]:
        print(version)
        return 0
    notes = changelog_section(version)
    if notes is None:
        print(f"CHANGELOG.md has no section '## [{version}]'", file=sys.stderr)
        return 1
    print(notes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
