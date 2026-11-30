"""Write the release notes of a tag, and print its release title.

Usage: release_notes.py <tag> <owner/repository> <out.md>

Refuses a tag that is not a date version, or whose version doesn't match
manifest.json or has no "## <version>" section in CHANGELOG.md. The notes
start with how to install, then the changelog section, with relative links
made absolute to the public (GitHub) repository at the tag. Prints
"title=V<version>" for $GITHUB_OUTPUT.

Standard library only; used by the Gitea and GitHub release workflows.
"""

from pathlib import Path
import re
import sys

from project import DOMAIN, PACKAGE, changelog_section, manifest_version, version_of

# A Markdown link or image whose target is a path in this repository, not a
# full URL or an anchor.
RELATIVE_LINK = re.compile(r"(\]\()(?!https?://|#|mailto:)([^)\s]+)(\))")
REPOSITORY_PATTERN = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")


def build_notes(tag: str, repository: str) -> tuple[str, str]:
    """Return (title, notes) for a release tag, after checking it against the repository."""
    version = version_of(tag)
    if REPOSITORY_PATTERN.fullmatch(repository) is None:
        raise ValueError(f"{repository!r} is not owner/repository")
    if version != manifest_version():
        raise ValueError(f"Tag {tag} doesn't match manifest.json version {manifest_version()}")
    section = changelog_section(version)
    if section is None:
        raise ValueError(f"CHANGELOG.md has no '## {version}' section")

    public = f"https://github.com/{repository}"
    section = RELATIVE_LINK.sub(lambda m: f"{m[1]}{public}/blob/{tag}/{m[2].removeprefix('./')}{m[3]}", section)
    notes = (
        "## Install\n\n"
        "Install or update from the Home Assistant Marketplace, or download "
        f"[{PACKAGE.name}]({public}/releases/download/{tag}/{PACKAGE.name}) and unpack it into "
        f"`/config/custom_components/` (it holds the `{DOMAIN}` folder), then restart Home Assistant. "
        f"[Installation]({public}/blob/{tag}/docs/Installation.md) has the details.\n\n"
        "## What's changed\n\n"
        f"{section}\n"
    )
    return f"V{version}", notes


def main(argv: list[str]) -> int:
    """Write the notes file and print the title line."""
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    tag, repository, out = argv
    try:
        title, notes = build_notes(tag, repository)
    except ValueError as err:
        print(f"::error::{err}", file=sys.stderr)
        return 1
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(notes, encoding="utf-8")
    print(f"title={title}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
