"""Version handling: tag names, comparison and choosing the latest release.

AwesomeVersion is the library Home Assistant and the Marketplace use to
compare versions, so results here match what people see elsewhere.
"""

from awesomeversion import AwesomeVersion, AwesomeVersionException, AwesomeVersionStrategy

from .models import Release


def version_from_tag(tag: str) -> str:
    """Return the version a tag stands for: "v1.2.0" and "1.2.0" are both "1.2.0".

    Only a single leading "v" or "V" followed by a digit is dropped, so a
    tag like "very-old" is left alone.
    """
    if len(tag) > 1 and tag[0] in "vV" and tag[1].isdigit():
        return tag[1:]
    return tag


def _parse(version: str) -> AwesomeVersion | None:
    try:
        parsed = AwesomeVersion(version)
    except AwesomeVersionException:
        return None
    if parsed.strategy == AwesomeVersionStrategy.UNKNOWN:
        return None
    return parsed


def is_version(value: str) -> bool:
    """Return True if value can be compared as a version (a commit or a word can't)."""
    return _parse(version_from_tag(value)) is not None


def is_newer(candidate: str, current: str) -> bool:
    """Return True if candidate is a newer version than current.

    When either side can't be compared as a version, the answer is False:
    nothing is offered as an update unless it is certainly newer, so there
    are never automatic downgrades. Branch installs compare commits instead
    (see pending_update in repository.py).
    """
    left = _parse(version_from_tag(candidate))
    right = _parse(version_from_tag(current))
    if left is not None and right is not None:
        try:
            return left > right
        except AwesomeVersionException:
            return False
    return False


def is_at_least(current: str, minimum: str) -> bool:
    """Return True if current is the same as or newer than minimum.

    Used for the hacs.json "homeassistant" minimum. A minimum that can't be
    parsed doesn't block installation.
    """
    have = _parse(current)
    need = _parse(minimum)
    if have is None or need is None:
        return True
    try:
        return have >= need
    except AwesomeVersionException:
        return True


def sort_newest_first(releases: list[Release]) -> list[Release]:
    """Sort releases by version, newest first.

    Releases whose version can't be parsed keep Gitea's order (newest
    first by date) after the parsed ones.
    """
    parsed = [(release, _parse(release.version)) for release in releases]
    comparable = [item for item in parsed if item[1] is not None]
    others = [release for release, version in parsed if version is None]

    def key(item: tuple[Release, AwesomeVersion | None]) -> AwesomeVersion:
        return item[1]  # type: ignore[return-value]

    try:
        comparable.sort(key=key, reverse=True)
    except AwesomeVersionException:
        # Mixed schemes that can't be ordered: keep Gitea's order.
        return releases
    return [release for release, _ in comparable] + others


def pick_latest(releases: list[Release], include_prereleases: bool) -> Release | None:
    """Return the release to offer: the newest stable one by default.

    Only real releases count (not plain tags). With include_prereleases, a
    pre-release newer than the newest stable release is offered instead.
    """
    candidates = [
        release for release in releases if release.is_release and (include_prereleases or not release.prerelease)
    ]
    if not candidates:
        return None
    return sort_newest_first(candidates)[0]
