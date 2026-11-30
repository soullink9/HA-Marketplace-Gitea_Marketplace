"""List the version tags that have no published GitHub release yet.

Usage: plan_github_releases.py <releases.json> <$GITHUB_OUTPUT>

releases.json is the output of `gh release list --json tagName,isDraft`.
The tags come from the checkout (`git tag`). A draft counts as missing, so
it is published again. Writes to $GITHUB_OUTPUT:

  tags=["v2026.11.28", "v2026.11.29"]   missing releases, oldest first
  latest=v2026.11.29                    the newest version tag of all
  count=2

Tags from before the date versions (v0.1.0 ... v0.5.1) are skipped with a
warning: they were released by the earlier workflow.

Why every missing tag and not only the pushed one: the push mirror can bring
several tags at once, and GitHub starts no tag workflow when more than three
tags arrive in one push.

Standard library only; used by the GitHub release workflow.
"""

import json
from pathlib import Path
import subprocess
import sys

from project import ROOT, is_release_tag, version_key


def plan(tags: list[str], releases: list[dict]) -> tuple[list[str], str | None, list[str]]:
    """Return (missing tags oldest first, latest tag, skipped tags)."""
    version_tags = [tag for tag in tags if is_release_tag(tag)]
    skipped = sorted(tag for tag in tags if not is_release_tag(tag))
    published = {release["tagName"] for release in releases if not release.get("isDraft")}
    by_version = sorted(version_tags, key=lambda tag: version_key(tag[1:]))
    missing = [tag for tag in by_version if tag not in published]
    latest = by_version[-1] if by_version else None
    return missing, latest, skipped


def git_tags() -> list[str]:
    """Return every tag in the checkout."""
    result = subprocess.run(["git", "tag", "--list"], cwd=ROOT, check=True, capture_output=True, text=True)
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def main(argv: list[str]) -> int:
    """Write the plan to $GITHUB_OUTPUT."""
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    releases = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    missing, latest, skipped = plan(git_tags(), releases)
    for tag in skipped:
        print(f"::warning::Skipping {tag}: not a date version tag")
    with Path(argv[1]).open("a", encoding="utf-8") as output:
        output.write(f"tags={json.dumps(missing)}\n")
        output.write(f"latest={latest or ''}\n")
        output.write(f"count={len(missing)}\n")
    print(f"To publish: {', '.join(missing) or 'nothing'}; latest: {latest or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
