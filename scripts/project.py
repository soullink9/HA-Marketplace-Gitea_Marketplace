"""Facts about this repository that every release script shares.

The version lives in one place, "version" in the integration's
manifest.json; the tag is v<version> (or V<version>) and CHANGELOG.md has a
"## <version>" section for it. Versions are dates: YYYY.M.D, with a fourth
number for a second release on the same day (2026.11.29.2).

Standard library only; imported by the other scripts in this folder.
"""

import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent.parent
DOMAIN = "gitea_marketplace"
INTEGRATION = ROOT / "custom_components" / DOMAIN
MANIFEST = INTEGRATION / "manifest.json"
CHANGELOG = ROOT / "CHANGELOG.md"
DIST = ROOT / "dist"
PACKAGE = DIST / f"{DOMAIN}.zip"

# A release tag: v or V, then the date without leading zeros, then an
# optional fourth number from 2 up. Checked with fullmatch, so nothing else
# can ride along into file names, outputs or API calls.
TAG_PATTERN = re.compile(r"[vV][0-9]{4}\.(1[0-2]|[1-9])\.(3[01]|[12][0-9]|[1-9])(\.([2-9]|[1-9][0-9]+))?")


def is_release_tag(tag: str) -> bool:
    """Whether a tag is a release tag in the date format."""
    return TAG_PATTERN.fullmatch(tag) is not None


def version_of(tag: str) -> str:
    """Return the version a release tag names (the tag without its v)."""
    if not is_release_tag(tag):
        raise ValueError(f"{tag!r} is not a release tag like v2026.11.29 or v2026.11.29.2")
    return tag[1:]


def version_key(version: str) -> tuple[int, ...]:
    """Sort key for versions: numerically, part by part (2026.11.29.10 after 2026.11.29.2)."""
    return tuple(int(part) for part in version.split("."))


def manifest_version() -> str:
    """Return the version in manifest.json."""
    return json.loads(MANIFEST.read_text(encoding="utf-8"))["version"]


def changelog_section(version: str) -> str | None:
    """Return the text under "## <version>" in CHANGELOG.md, or None when there is no such heading."""
    heading = f"## {version}"
    collected: list[str] = []
    inside = False
    for line in CHANGELOG.read_text(encoding="utf-8").splitlines():
        if line.strip() == heading:
            inside = True
            continue
        if inside and line.startswith("## "):
            break
        if inside:
            collected.append(line)
    if not inside:
        return None
    return "\n".join(collected).strip()
